# -*- coding: utf-8 -*-
"""Project and episode workspace."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .state import StageState


class Project:
    def __init__(self, path: str | Path, config: dict | None = None) -> None:
        self.path = Path(path)
        self.config = config or {}
        self.name = self.config.get("name") or self.path.name

    @classmethod
    def create(cls, root: str | Path, name: str) -> "Project":
        project_dir = Path(root) / "projects" / name
        project_dir.mkdir(parents=True, exist_ok=True)
        (project_dir / "episodes").mkdir(exist_ok=True)
        config = {
            "name": name,
            "version": 1,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        (project_dir / "project.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return cls(project_dir, config)

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        project_dir = Path(path)
        manifest = project_dir / "project.json"
        if not manifest.is_file():
            raise FileNotFoundError(f"project manifest not found: {manifest}")
        config = json.loads(manifest.read_text(encoding="utf-8"))
        return cls(project_dir, config)

    def episode_dir(self, episode_id: str) -> Path:
        path = self.path / "episodes" / episode_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def load_state(self) -> StageState:
        return StageState.load(self.path / "state.json")

    def save_state(self, state: StageState) -> None:
        state.save(self.path / "state.json")
