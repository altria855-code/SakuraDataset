# -*- coding: utf-8 -*-
"""faster-whisper provider (lazy import so pipeline tests need no ML deps)."""
from __future__ import annotations

from pathlib import Path


class FasterWhisperProvider:
    name = "faster-whisper"

    def __init__(
        self,
        model_path: str | Path,
        *,
        device: str = "cuda",
        compute_type: str = "float16",
        language: str = "ja",
        beam_size: int = 5,
    ) -> None:
        self.model_path = str(model_path)
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self.beam_size = beam_size
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_path,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(self, path: str, hotwords: list[str] | None = None) -> dict:
        model = self._ensure_model()
        words = " ".join(hotwords) if hotwords else None
        segments, info = model.transcribe(
            path,
            language=self.language,
            task="transcribe",
            beam_size=self.beam_size,
            vad_filter=False,
            word_timestamps=False,
            condition_on_previous_text=False,
            hotwords=words,
        )
        pieces = list(segments)
        text = "".join(piece.text for piece in pieces).strip()
        if pieces:
            avg_logprob = sum(float(piece.avg_logprob) for piece in pieces) / len(pieces)
            no_speech = max(float(piece.no_speech_prob) for piece in pieces)
        else:
            avg_logprob = None
            no_speech = None
        return {
            "text": text,
            "avg_logprob": avg_logprob,
            "no_speech_prob": no_speech,
            "language": info.language,
        }
