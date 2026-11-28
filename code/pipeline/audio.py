# -*- coding: utf-8 -*-
"""Small WAV helpers shared by QC stages."""
from __future__ import annotations

import array
import math
import sys
import wave
from pathlib import Path


def wav_rms_db(path: str | Path) -> float:
    """Return RMS level in dBFS for a 16-bit PCM WAV."""
    with wave.open(str(path), "rb") as source:
        if source.getsampwidth() != 2:
            raise ValueError("only 16-bit PCM WAV is supported")
        channels = source.getnchannels()
        frames = source.readframes(source.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return -100.0
    total = 0.0
    for sample in samples:
        value = sample / 32768.0
        total += value * value
    rms = math.sqrt(total / len(samples))
    if rms <= 0:
        return -100.0
    return 20.0 * math.log10(rms)
