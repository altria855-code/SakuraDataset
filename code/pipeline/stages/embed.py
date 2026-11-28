# -*- coding: utf-8 -*-
"""Compute one embedding per subtitle line."""
from __future__ import annotations

import json
import time

import numpy as np

from ..project import Project


def _line_rows(episode):
    asr_path = episode / "lines_asr.json"
    lines_path = episode / "lines.json"
    if asr_path.is_file():
        payload = json.loads(asr_path.read_text(encoding="utf-8"))
        # Target-only ASR has only the target speaker; embedding needs all lines.
        if not payload.get("target_only"):
            return payload.get("rows", [])
    payload = json.loads(lines_path.read_text(encoding="utf-8"))
    return payload.get("lines", [])


def run_embed(project: Project, episode_id: str, provider: object) -> dict:
    episode = project.episode_dir(episode_id)
    rows = _line_rows(episode)
    if not rows:
        raise ValueError(f"no lines found in {episode}")
    clip_dir = episode / "audio" / "clips"

    vectors = []
    ids = []
    started = time.time()
    for row in rows:
        path = clip_dir / row["file"]
        vector = np.asarray(provider.embed(str(path)), dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if norm > 0:
            vector = vector / norm
        vectors.append(vector)
        ids.append(row["id"])

    matrix = np.stack(vectors)
    np.save(episode / "embeddings.npy", matrix)
    (episode / "embedding_ids.json").write_bytes(
        (json.dumps(ids, ensure_ascii=False) + "\n").encode("utf-8")
    )
    output = {
        "episode": episode_id,
        "provider": getattr(provider, "name", type(provider).__name__),
        "count": len(ids),
        "dim": int(matrix.shape[1]),
        "elapsed_seconds": round(time.time() - started, 2),
    }
    (episode / "embedding_meta.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("embed", "done", output)
    project.save_state(state)
    return output
