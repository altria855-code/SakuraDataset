# -*- coding: utf-8 -*-
"""Final QC: intersect target cluster with text/audio QC."""
from __future__ import annotations

import json

from ..project import Project


def run_final_qc(project: Project, episode_id: str) -> dict:
    episode = project.episode_dir(episode_id)
    target = json.loads((episode / "target.json").read_text(encoding="utf-8"))
    text_qc = json.loads((episode / "text_qc.json").read_text(encoding="utf-8"))
    lines = json.loads((episode / "lines_asr.json").read_text(encoding="utf-8"))

    text_by_id = {int(row["id"]): row for row in text_qc.get("rows", [])}
    line_by_id = {int(row["id"]): row for row in lines.get("rows", [])}
    members = sorted(int(value) for value in target.get("members", []))

    rows = []
    counts = {"accept": 0, "uncertain": 0, "reject": 0}
    for line_id in members:
        line = line_by_id.get(line_id, {})
        qc = text_by_id.get(line_id)
        if qc is None:
            status = "uncertain"
            reasons = ["missing_text_qc"]
            rms_db = None
        else:
            status = qc.get("status", "uncertain")
            reasons = list(qc.get("reasons", []))
            rms_db = qc.get("rms_db")
        counts[status] = counts.get(status, 0) + 1
        rows.append({
            "id": line_id,
            "file": line.get("file"),
            "start": line.get("start"),
            "end": line.get("end"),
            "duration": line.get("duration"),
            "text_zh": line.get("text_zh", ""),
            "text_ja": line.get("text_ja", ""),
            "rms_db": rms_db,
            "status": status,
            "reasons": reasons,
        })

    output = {
        "episode": episode_id,
        "speaker_id": target.get("speaker_id", "target"),
        "cluster": target.get("cluster"),
        "target_members": len(members),
        "counts": counts,
        "rows": rows,
    }
    (episode / "qc.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("qc", "done", counts)
    project.save_state(state)
    return {
        "target_members": len(members),
        "counts": counts,
    }
