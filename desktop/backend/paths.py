# -*- coding: utf-8 -*-
"""Application data paths; kept outside the install directory."""
from __future__ import annotations

import os
from pathlib import Path


def data_root() -> Path:
    override = os.environ.get("SAKURA_DATA_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "SakuraDataset"
    return Path.home() / "AppData" / "Local" / "SakuraDataset"


def config_path(root: Path | None = None) -> Path:
    base = Path(root) if root else data_root()
    base.mkdir(parents=True, exist_ok=True)
    return base / "config.json"


def projects_root(root: Path | None = None) -> Path:
    base = Path(root) if root else data_root()
    path = base / "projects"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_root(root: Path | None = None) -> Path:
    base = Path(root) if root else data_root()
    path = base / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_root(root: Path | None = None) -> Path:
    base = Path(root) if root else data_root()
    path = base / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path
