# -*- coding: utf-8 -*-
"""Per-line and target-only ASR stages."""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..project import Project


def _transcribe_lines(
    project: Project,
    episode_id: str,
    provider: object,
    lines: list[dict],
    *,
    hotwords: list[str] | None = None,
    target_only: bool = False,
) -> dict:
    episode = project.episode_dir(episode_id)
    clip_dir = episode / "audio" / "clips"
    rows = []
    started = time.time()
    for line in lines:
        path = clip_dir / line["file"]
        try:
            result = provider.transcribe(str(path), hotwords=hotwords)
        except TypeError:
            result = provider.transcribe(str(path))
        rows.append({
            **line,
            "text_ja": str(result.get("text", "")).strip(),
            "avg_logprob": result.get("avg_logprob"),
            "no_speech_prob": result.get("no_speech_prob"),
            "asr_provider": getattr(provider, "name", type(provider).__name__),
        })

    elapsed = time.time() - started
    output = {
        "episode": episode_id,
        "provider": getattr(provider, "name", type(provider).__name__),
        "hotwords": hotwords or [],
        "elapsed_seconds": round(elapsed, 2),
        "target_only": target_only,
        "lines": len(rows),
        "rows": rows,
    }
    (episode / "lines_asr.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )

    state = project.load_state()
    state.mark("asr", "done", {
        "lines": len(rows),
        "provider": output["provider"],
        "target_only": target_only,
        "elapsed_seconds": output["elapsed_seconds"],
    })
    project.save_state(state)
    return {"lines": len(rows), "elapsed_seconds": output["elapsed_seconds"]}


def _load_lines(episode: Path) -> list[dict]:
    lines_path = episode / "lines.json"
    if not lines_path.is_file():
        raise FileNotFoundError(f"lines.json not found: {lines_path}")
    return json.loads(lines_path.read_text(encoding="utf-8")).get("lines", [])


def run_asr_lines(
    project: Project,
    episode_id: str,
    provider: object,
    *,
    hotwords: list[str] | None = None,
) -> dict:
    episode = project.episode_dir(episode_id)
    return _transcribe_lines(project, episode_id, provider, _load_lines(episode), hotwords=hotwords)


def run_asr_target(
    project: Project,
    episode_id: str,
    provider: object,
    *,
    hotwords: list[str] | None = None,
) -> dict:
    episode = project.episode_dir(episode_id)
    target_path = episode / "target.json"
    if not target_path.is_file():
        raise FileNotFoundError(f"target.json not found: {target_path}")
    target = json.loads(target_path.read_text(encoding="utf-8"))
    members = {int(value) for value in target.get("members", [])}
    lines = [line for line in _load_lines(episode) if int(line["id"]) in members]
    if not lines:
        raise ValueError("target cluster has no lines")
    return _transcribe_lines(
        project, episode_id, provider, lines, hotwords=hotwords, target_only=True,
    )
