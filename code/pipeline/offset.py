# -*- coding: utf-8 -*-
"""Estimate a global subtitle offset against speech intervals."""
from __future__ import annotations


def estimate_offset(
    subtitles: list[tuple[float, float]],
    speech: list[tuple[float, float]],
    max_offset: float = 2.0,
    step: float = 0.05,
) -> float:
    if not subtitles or not speech or step <= 0:
        return 0.0

    def overlap_score(offset: float) -> float:
        total = 0.0
        for start, end in subtitles:
            shifted_start = start + offset
            shifted_end = end + offset
            for speech_start, speech_end in speech:
                overlap = min(shifted_end, speech_end) - max(shifted_start, speech_start)
                if overlap > 0:
                    total += overlap
        return total

    steps = int(round(max_offset / step))
    best_offset = 0.0
    best_score = -1.0
    for index in range(-steps, steps + 1):
        offset = round(index * step, 4)
        score = overlap_score(offset)
        if score > best_score + 1e-9 or (
            abs(score - best_score) <= 1e-9 and abs(offset) < abs(best_offset)
        ):
            best_offset = offset
            best_score = score
    return best_offset
