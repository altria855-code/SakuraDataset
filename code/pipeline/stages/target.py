# -*- coding: utf-8 -*-
"""Select the target speaker's cluster and score every line."""
from __future__ import annotations

import json

import numpy as np

from ..project import Project


def run_target(
    project: Project,
    episode_id: str,
    *,
    reference_line_id: int,
    speaker_id: str = "target",
) -> dict:
    episode = project.episode_dir(episode_id)
    matrix = np.load(episode / "embeddings.npy")
    ids = json.loads((episode / "embedding_ids.json").read_text(encoding="utf-8"))
    clusters = json.loads((episode / "clusters.json").read_text(encoding="utf-8"))
    labels = clusters["labels"]
    key = str(reference_line_id)
    if key not in labels:
        raise ValueError(f"reference line {reference_line_id} not found in clusters")
    target_cluster = int(labels[key])

    member_indices = [index for index, line_id in enumerate(ids) if labels[str(line_id)] == target_cluster]
    if not member_indices:
        raise ValueError("target cluster is empty")
    centroid = matrix[member_indices].mean(axis=0)
    norm = float(np.linalg.norm(centroid))
    if norm > 0:
        centroid = centroid / norm

    scores = []
    for index, line_id in enumerate(ids):
        scores.append({
            "id": line_id,
            "cluster": int(labels[str(line_id)]),
            "similarity": round(float(np.dot(centroid, matrix[index])), 4),
        })
    scores.sort(key=lambda item: item["similarity"], reverse=True)
    members = sorted(int(ids[index]) for index in member_indices)

    output = {
        "episode": episode_id,
        "speaker_id": speaker_id,
        "reference_line_id": reference_line_id,
        "cluster": target_cluster,
        "cluster_size": len(member_indices),
        "members": members,
        "centroid": [round(float(value), 6) for value in centroid.tolist()],
        "scores": scores,
    }
    (episode / "target.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("target", "done", {
        "speaker_id": speaker_id,
        "cluster": target_cluster,
        "members": len(members),
    })
    project.save_state(state)
    return {
        "speaker_id": speaker_id,
        "cluster": target_cluster,
        "cluster_size": len(members),
        "members": members,
    }
