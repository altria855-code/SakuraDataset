# -*- coding: utf-8 -*-
"""Project-level clustering shared by all participating episodes."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans

from ..project import Project


def _episode_embeddings(project: Project, episode_id: str):
    episode = project.episode_dir(episode_id)
    matrix_path = episode / "embeddings.npy"
    ids_path = episode / "embedding_ids.json"
    if not matrix_path.is_file() or not ids_path.is_file():
        raise FileNotFoundError(f"missing embeddings for {episode_id}")
    matrix = np.load(matrix_path)
    ids = json.loads(ids_path.read_text(encoding="utf-8"))
    if len(ids) != len(matrix):
        raise ValueError(f"embedding ids mismatch for {episode_id}")
    return matrix, [int(value) for value in ids]


def run_global_cluster(
    project: Project,
    episode_ids: list[str],
    *,
    k: int = 6,
    seed: int = 42,
) -> dict:
    matrices = []
    labels = {}
    episodes = []
    row = 0
    for episode_id in episode_ids:
        try:
            matrix, ids = _episode_embeddings(project, episode_id)
        except FileNotFoundError:
            continue
        episodes.append(episode_id)
        matrices.append(matrix)
        labels[episode_id] = {"start": row, "ids": ids}
        row += len(ids)
    if not matrices:
        raise ValueError("no embeddings found for global clustering")
    combined = np.vstack(matrices)
    model = KMeans(n_clusters=min(k, len(combined)), n_init=10, random_state=seed).fit(combined)
    label_map: dict[str, dict[str, int]] = {}
    sizes: dict[str, int] = {}
    cursor = 0
    for episode_id in episodes:
        ids = labels[episode_id]["ids"]
        episode_labels = {}
        for line_id in ids:
            cluster = int(model.labels_[cursor])
            episode_labels[str(line_id)] = cluster
            sizes[str(cluster)] = sizes.get(str(cluster), 0) + 1
            cursor += 1
        label_map[episode_id] = episode_labels
    output = {
        "k": int(model.n_clusters),
        "seed": seed,
        "episodes": episodes,
        "labels": label_map,
        "sizes": sizes,
    }
    (project.path / "global_clusters.json").write_bytes(
        (json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return {
        "k": output["k"],
        "episodes": episodes,
        "sizes": sizes,
    }


def apply_global_target(
    project: Project,
    cluster_id: int,
    speaker_id: str,
    episode_ids: list[str],
) -> dict:
    path = project.path / "global_clusters.json"
    if not path.is_file():
        raise FileNotFoundError("global_clusters.json not found")
    payload = json.loads(path.read_text(encoding="utf-8"))
    labels = payload.get("labels", {})
    written = {}
    for episode_id in episode_ids:
        episode_labels = labels.get(episode_id)
        if not episode_labels:
            continue
        members = sorted(int(line_id) for line_id, label in episode_labels.items() if int(label) == cluster_id)
        if not members:
            continue
        episode = project.episode_dir(episode_id)
        target = {
            "episode": episode_id,
            "speaker_id": speaker_id,
            "reference_line_id": members[0],
            "cluster": int(cluster_id),
            "cluster_size": len(members),
            "members": members,
            "scores": [],
            "global_cluster": True,
        }
        (episode / "target.json").write_bytes(
            (json.dumps(target, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        )
        written[episode_id] = members
    if not written:
        raise ValueError("target global cluster has no members")
    project.config["target"] = {
        "speaker_id": speaker_id,
        "display_name": speaker_id,
        "global_cluster": int(cluster_id),
    }
    project.config.setdefault("target_episodes", {})
    for episode_id in written:
        project.config["target_episodes"][episode_id] = True
    (project.path / "project.json").write_bytes(
        (json.dumps(project.config, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return {"cluster": int(cluster_id), "speaker_id": speaker_id, "episodes": written}
