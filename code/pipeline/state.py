# -*- coding: utf-8 -*-
"""Stage state with resumable statuses."""
from __future__ import annotations

import json
import time
from pathlib import Path

DEFAULT_STAGES = (
    "import",
    "extract",
    "separate",
    "subtitles",
    "cut",
    "asr",
    "text_qc",
    "embed",
    "cluster",
    "target",
    "qc",
    "export",
)


class StageState:
    def __init__(self, data: dict | None = None) -> None:
        self.data = data or {"version": 1, "stages": {}}
        self.data.setdefault("version", 1)
        self.data.setdefault("stages", {})
        for name in DEFAULT_STAGES:
            self.data["stages"].setdefault(name, {"status": "pending"})

    @classmethod
    def load(cls, path: str | Path) -> "StageState":
        file_path = Path(path)
        if not file_path.is_file():
            return cls()
        return cls(json.loads(file_path.read_text(encoding="utf-8")))

    def save(self, path: str | Path) -> None:
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, ensure_ascii=False, indent=2) + "\n"
        file_path.write_bytes(payload.encode("utf-8"))

    def stage(self, name: str) -> dict:
        return self.data["stages"].setdefault(name, {"status": "pending"})

    def mark(self, name: str, status: str, meta: dict | None = None) -> None:
        entry = self.stage(name)
        entry["status"] = status
        entry["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        if meta is not None:
            entry["meta"] = meta

    def is_done(self, name: str) -> bool:
        return self.stage(name).get("status") == "done"
