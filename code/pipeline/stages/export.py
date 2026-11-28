# -*- coding: utf-8 -*-
"""Export accepted target lines to GPT-SoVITS / SBV2 / JSONL."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from ..project import Project

ROOT = Path(__file__).resolve().parents[2]


def _slug(value: object) -> str:
    text = re.sub(r"[^\w一-鿿.-]+", "_", str(value or "").strip())
    text = text.strip("._-")
    return text or "unnamed"


def _target_members(episode: Path) -> set[int] | None:
    target_path = episode / "target.json"
    if not target_path.is_file():
        return None
    payload = json.loads(target_path.read_text(encoding="utf-8"))
    return {int(value) for value in payload.get("members", [])}


def run_export_merged(
    project: Project,
    episode_ids: list[str],
    *,
    export_root: str | Path | None = None,
) -> dict:
    qcs = []
    for episode_id in episode_ids:
        episode = project.episode_dir(episode_id)
        qc_path = episode / "qc.json"
        if qc_path.is_file():
            qc = json.loads(qc_path.read_text(encoding="utf-8"))
            target = episode / "target.json"
            members = _target_members(episode)
            if members is not None:
                qc["rows"] = [row for row in qc.get("rows", []) if int(row["id"]) in members]
            if target.is_file():
                target_data = json.loads(target.read_text(encoding="utf-8"))
                if target_data.get("speaker_id"):
                    qc["speaker_id"] = target_data["speaker_id"]
            qcs.append((episode, qc))
    if not qcs:
        raise ValueError("no QC results to export")

    speaker_id = qcs[0][1].get("speaker_id", "target")
    if export_root is None:
        export_root = project.config.get("exports_dir") or (project.path.parents[1] / "exports")
    export_dir = Path(export_root) / _slug(project.name) / _slug(speaker_id) / "merged"
    wavs_dir = export_dir / "wavs"
    wavs_dir.mkdir(parents=True, exist_ok=True)

    accepted_lines = []
    review_lines = []
    rejected_lines = []
    jsonl_rows = []
    for episode, qc in qcs:
        clips_dir = episode / "audio" / "clips"
        for row in qc.get("rows", []):
            text = str(row.get("text_ja", "")).replace("|", "｜").replace("\n", " ").strip()
            src = clips_dir / row["file"]
            dst_name = f"{_slug(episode.name)}_{row['file']}"
            dst = wavs_dir / dst_name
            if row["status"] == "accept":
                shutil.copyfile(src, dst)
                accepted_lines.append(f"{dst.as_posix()}|{speaker_id}|ja|{text}")
                jsonl_rows.append({
                    "audio": dst.as_posix(),
                    "speaker": speaker_id,
                    "language": "ja",
                    "text": text,
                    "id": row["id"],
                    "episode": episode.name,
                    "start": row.get("start"),
                    "end": row.get("end"),
                    "duration": row.get("duration"),
                })
            elif row["status"] == "uncertain":
                review_lines.append(f"{src.as_posix()}|{speaker_id}|ja|{text}|{','.join(row.get('reasons', []))}")
            else:
                rejected_lines.append(f"{src.as_posix()}|{speaker_id}|ja|{text}|{','.join(row.get('reasons', []))}")

    (export_dir / "dataset.list").write_bytes(("\n".join(accepted_lines) + "\n").encode("utf-8") if accepted_lines else b"")
    (export_dir / "esd.list").write_bytes(
        ("\n".join(line.replace("|ja|", "|JP|") for line in accepted_lines) + "\n").encode("utf-8")
        if accepted_lines else b""
    )
    (export_dir / "dataset.jsonl").write_bytes(
        ("\n".join(json.dumps(row, ensure_ascii=False) for row in jsonl_rows) + "\n").encode("utf-8")
        if jsonl_rows else b""
    )
    (export_dir / "review.list").write_bytes(("\n".join(review_lines) + "\n").encode("utf-8") if review_lines else b"")
    (export_dir / "rejected.list").write_bytes(("\n".join(rejected_lines) + "\n").encode("utf-8") if rejected_lines else b"")

    manifest = {
        "project": project.name,
        "project_id": project.name,
        "speaker_id": speaker_id,
        "speaker_display_name": project.config.get("target", {}).get("display_name", speaker_id),
        "episodes": [episode.name for episode, _ in qcs],
        "mode": "merged",
        "export_dir": str(export_dir),
        "accepted": len(accepted_lines),
        "review": len(review_lines),
        "rejected": len(rejected_lines),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "formats": ["gpt-sovits", "sbv2", "jsonl"],
    }
    (export_dir / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("export", "done", manifest)
    project.save_state(state)
    return {
        "accepted": len(accepted_lines),
        "review": len(review_lines),
        "rejected": len(rejected_lines),
        "export_dir": str(export_dir),
    }


def run_export(project: Project, episode_id: str, *, export_root: str | Path | None = None) -> dict:
    episode = project.episode_dir(episode_id)
    qc = json.loads((episode / "qc.json").read_text(encoding="utf-8"))
    members = _target_members(episode)
    if members is not None:
        qc["rows"] = [row for row in qc.get("rows", []) if int(row["id"]) in members]
    target_path = episode / "target.json"
    if target_path.is_file():
        target = json.loads(target_path.read_text(encoding="utf-8"))
        if target.get("speaker_id"):
            qc["speaker_id"] = target["speaker_id"]
    speaker_id = qc.get("speaker_id", "target")
    clips_dir = episode / "audio" / "clips"
    if export_root is None:
        export_root = project.config.get("exports_dir") or (project.path.parents[1] / "exports")
    export_dir = Path(export_root) / _slug(project.name) / _slug(speaker_id) / _slug(episode_id)
    wavs_dir = export_dir / "wavs"
    wavs_dir.mkdir(parents=True, exist_ok=True)

    accepted_lines = []
    review_lines = []
    rejected_lines = []
    jsonl_rows = []
    for row in qc.get("rows", []):
        text = str(row.get("text_ja", "")).replace("|", "｜").replace("\n", " ").strip()
        src = clips_dir / row["file"]
        if row["status"] == "accept":
            dst = wavs_dir / row["file"]
            shutil.copyfile(src, dst)
            accepted_lines.append(f"{dst.as_posix()}|{speaker_id}|ja|{text}")
            jsonl_rows.append({
                "audio": dst.as_posix(),
                "speaker": speaker_id,
                "language": "ja",
                "text": text,
                "id": row["id"],
                "start": row.get("start"),
                "end": row.get("end"),
                "duration": row.get("duration"),
            })
        elif row["status"] == "uncertain":
            reasons = ",".join(row.get("reasons", []))
            review_lines.append(f"{src.as_posix()}|{speaker_id}|ja|{text}|{reasons}")
        else:
            reasons = ",".join(row.get("reasons", []))
            rejected_lines.append(f"{src.as_posix()}|{speaker_id}|ja|{text}|{reasons}")

    (export_dir / "dataset.list").write_bytes(
        ("\n".join(accepted_lines) + "\n").encode("utf-8") if accepted_lines else b""
    )
    (export_dir / "esd.list").write_bytes(
        ("\n".join(line.replace("|ja|", "|JP|") for line in accepted_lines) + "\n").encode("utf-8")
        if accepted_lines else b""
    )
    (export_dir / "dataset.jsonl").write_bytes(
        ("\n".join(json.dumps(row, ensure_ascii=False) for row in jsonl_rows) + "\n").encode("utf-8")
        if jsonl_rows else b""
    )
    (export_dir / "review.list").write_bytes(
        ("\n".join(review_lines) + "\n").encode("utf-8") if review_lines else b""
    )
    (export_dir / "rejected.list").write_bytes(
        ("\n".join(rejected_lines) + "\n").encode("utf-8") if rejected_lines else b""
    )

    manifest = {
        "project": project.name,
        "project_id": project.name,
        "speaker_id": speaker_id,
        "speaker_display_name": project.config.get("target", {}).get("display_name", speaker_id),
        "episode": episode_id,
        "export_dir": str(export_dir),
        "accepted": len(accepted_lines),
        "review": len(review_lines),
        "rejected": len(rejected_lines),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "formats": ["gpt-sovits", "sbv2", "jsonl"],
    }
    (export_dir / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("export", "done", manifest)
    project.save_state(state)
    return {
        "accepted": len(accepted_lines),
        "review": len(review_lines),
        "rejected": len(rejected_lines),
        "export_dir": str(export_dir),
    }
