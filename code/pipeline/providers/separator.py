# -*- coding: utf-8 -*-
"""Local BS-RoFormer separator provider (lazy import)."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class RoformerSeparator:
    name = "bs-roformer"

    def __init__(self, model_path: str | Path, *, device: str = "cuda") -> None:
        self.model_path = str(model_path)
        self.device = device
        self._loader = None

    def _ensure_loader(self):
        if self._loader is None:
            sys.path.insert(0, str(ROOT / "uvr5"))
            from bsroformer import Roformer_Loader
            self._loader = Roformer_Loader(
                self.model_path,
                str(Path(self.model_path).with_suffix(".yaml")),
                self.device,
                self.device == "cuda",
            )
        return self._loader

    def separate(self, input_path: str, vocals_path: str, other_path: str) -> None:
        loader = self._ensure_loader()
        vocals = Path(vocals_path)
        other = Path(other_path)
        vocals.parent.mkdir(parents=True, exist_ok=True)
        other.parent.mkdir(parents=True, exist_ok=True)
        stem = Path(input_path).stem
        with tempfile.TemporaryDirectory(dir=str(vocals.parent)) as temp_dir:
            vocal_root = Path(temp_dir) / "vocals"
            other_root = Path(temp_dir) / "other"
            loader._path_audio_(str(input_path), str(other_root), str(vocal_root), "wav")
            source_vocals = vocal_root / f"{stem}_vocals.wav"
            source_other = other_root / f"{stem}_other.wav"
            if not source_vocals.is_file() or not source_other.is_file():
                raise RuntimeError("separator did not produce expected output files")
            shutil.move(str(source_vocals), str(vocals))
            shutil.move(str(source_other), str(other))
