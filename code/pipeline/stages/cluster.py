# -*- coding: utf-8 -*-
"""Cluster line embeddings into anonymous speakers."""
from __future__ import annotations

import json

import numpy as np
from sklearn.cluster import KMeans

from ..project import Project


def run_cluster(
    project: Project,
    episode_id: str,
    *,
    k: int = 6,
    reference_line_id: int | None = None,
    seed: int = 42,
) -> dict:
    episode = project.episode_dir(episode_id)
    matrix = np.load(episode / "embeddings.npy")
    ids = json.loads((episode / "embedding_ids.json").read_text(encoding="utf-8"))
    if len(ids) != len(matrix):
        raise ValueError("embedding ids and matrix length mismatch")

    model = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(matrix)
    labels = {str(line_id): int(label) for line_id, label in zip(ids, model.labels_)}
    sizes: dict[str, int] = {}
    for label in labels.values():
        sizes[str(label)] = sizes.get(str(label), 0) + 1
    reference_cluster = labels.get(str(reference_line_id)) if reference_line_id is not None else None

    output = {
        "episode": episode_id,
        "k": k,
        "seed": seed,
        "reference_line_id": reference_line_id,
        "reference_cluster": reference_cluster,
        "labels": labels,
        "sizes": sizes,
    }
    (episode / "clusters.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("cluster", "done", {
        "k": k,
        "reference_cluster": reference_cluster,
        "sizes": sizes,
    })
    project.save_state(state)
    return output
