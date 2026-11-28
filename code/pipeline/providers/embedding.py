# -*- coding: utf-8 -*-
"""Anime-domain speaker embedding provider (lazy import)."""
from __future__ import annotations

from pathlib import Path


class AnimeSpeakerEmbeddingProvider:
    def __init__(
        self,
        ckpt_path: str | Path,
        *,
        variant: str = "char",
        device: str = "cuda",
    ) -> None:
        self.ckpt_path = str(ckpt_path)
        self.variant = variant
        self.device = device
        self._model = None
        self.name = f"anime-{variant}"

    def _ensure_model(self):
        if self._model is None:
            from anime_speaker_embedding import AnimeSpeakerEmbedding
            self._model = AnimeSpeakerEmbedding(
                variant=self.variant,
                ckpt_path=self.ckpt_path,
                device=self.device,
            )
        return self._model

    def embed(self, path: str):
        import numpy as np
        vector = self._ensure_model().get_embedding(str(path))
        return np.asarray(vector, dtype=np.float32)
