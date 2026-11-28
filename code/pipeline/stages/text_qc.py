# -*- coding: utf-8 -*-
"""Text-level QC: silence, empty ASR, short clips, known hallucinations."""
from __future__ import annotations

import json
from pathlib import Path

from ..audio import wav_rms_db
from ..project import Project

DEFAULT_HALLUCINATIONS = (
    "ご視聴ありがとうございました",
    "チャンネル登録",
    "字幕",
)


def run_text_qc(
    project: Project,
    episode_id: str,
    *,
    min_duration: float = 0.4,
    min_db: float = -60.0,
    hallucinations: tuple[str, ...] = DEFAULT_HALLUCINATIONS,
) -> dict:
    episode = project.episode_dir(episode_id)
    asr_path = episode / "lines_asr.json"
    if not asr_path.is_file():
        raise FileNotFoundError(f"lines_asr.json not found: {asr_path}")
    payload = json.loads(asr_path.read_text(encoding="utf-8"))
    rows = payload.get("rows", [])
    clip_dir = episode / "audio" / "clips"

    out_rows = []
    counts = {"accept": 0, "uncertain": 0, "reject": 0}
    for row in rows:
        path = clip_dir / row["file"]
        reasons = []
        try:
            db = wav_rms_db(path)
        except Exception:
            db = -100.0
            reasons.append("missing_audio")
        duration = float(row.get("duration") or 0.0)
        text = str(row.get("text_ja", "")).strip()

        if db < min_db:
            reasons.append("silence")
        if duration < min_duration:
            reasons.append("too_short")
        if not text:
            reasons.append("empty_text")
        if any(phrase in text for phrase in hallucinations):
            reasons.append("hallucination_phrase")

        if reasons:
            status = "reject"
        else:
            soft = []
            if db < -45.0:
                soft.append("low_energy")
            if duration < 0.8:
                soft.append("very_short")
            if len(text) < 2:
                soft.append("short_text")
            status = "uncertain" if soft else "accept"
            reasons = soft
        counts[status] += 1
        out_rows.append({
            **row,
            "rms_db": round(db, 2),
            "status": status,
            "reasons": reasons,
        })

    output = {
        "episode": episode_id,
        "counts": counts,
        "rows": out_rows,
    }
    (episode / "text_qc.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("text_qc", "done", counts)
    project.save_state(state)
    return {"counts": counts, "lines": len(out_rows)}
