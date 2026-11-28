# -*- coding: utf-8 -*-
"""Cut a WAV master into one clip per subtitle line."""
from __future__ import annotations

import array
import math
import sys
import wave
from pathlib import Path

from .subtitles import clean_text


def _speech_span(data: bytes, params, *, threshold_db: float = -55.0, hop_seconds: float = 0.01) -> tuple[float, float] | None:
    if params.sampwidth != 2 or params.nchannels < 1:
        return None
    samples = array.array("h")
    samples.frombytes(data)
    if sys.byteorder != "little":
        samples.byteswap()
    channels = params.nchannels
    hop_samples = max(1, int(params.framerate * hop_seconds)) * channels
    frame_count = len(samples) // hop_samples
    if frame_count <= 0:
        return None
    levels = []
    for index in range(frame_count):
        chunk = samples[index * hop_samples:(index + 1) * hop_samples]
        total = 0.0
        for sample in chunk:
            value = sample / 32768.0
            total += value * value
        levels.append(20.0 * math.log10(max(math.sqrt(total / len(chunk)), 1e-9)))
    peak = max(levels)
    threshold = max(threshold_db, peak - 35.0)
    active = [index for index, level in enumerate(levels) if level > threshold]
    if not active:
        return None
    return active[0] * hop_seconds, (active[-1] + 1) * hop_seconds


def cut_events(
    audio_path: str | Path,
    events: list[dict],
    out_dir: str | Path,
    offset: float = 0.0,
    min_duration: float = 0.3,
    max_duration: float = 15.0,
    end_padding: float = 0.4,
) -> list[dict]:
    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    with wave.open(str(audio_path), "rb") as source:
        params = source.getparams()
        sample_rate = params.framerate
        total_seconds = params.nframes / sample_rate
        for index, event in enumerate(events, 1):
            base_duration = float(event["end"]) - float(event["start"])
            if base_duration < min_duration:
                continue
            start = max(0.0, float(event["start"]) + offset)
            origin_start = start
            end_base = min(total_seconds, float(event["end"]) + offset)
            next_start = (
                float(events[index]["start"]) + offset
                if index < len(events)
                else total_seconds
            )
            end_limit = min(total_seconds, next_start - 0.03) if next_start > start else total_seconds
            search_end = min(end_limit, end_base + max(0.0, end_padding))
            if end_base - start < min_duration or start >= total_seconds:
                continue
            start_frame = int(round(start * sample_rate))
            search_end_frame = int(round(search_end * sample_rate))
            search_count = search_end_frame - start_frame
            if search_count <= 0:
                continue
            source.setpos(start_frame)
            data = source.readframes(search_count)
            span = _speech_span(data, params)
            end = end_base
            if span is not None:
                first, last = span
                if first > 0.04:
                    start = origin_start + max(0.0, first - 0.05)
                if end_padding > 0:
                    end = min(search_end, max(end_base, origin_start + last + 0.08))
            duration = end - start
            if duration < min_duration:
                start = origin_start
                end = end_base
                duration = end - start
            if duration < min_duration or duration > max_duration:
                continue
            start_frame = int(round(start * sample_rate))
            end_frame = int(round(end * sample_rate))
            frame_count = end_frame - start_frame
            if frame_count <= 0:
                continue
            source.setpos(start_frame)
            data = source.readframes(frame_count)
            name = f"{index:04d}.wav"
            with wave.open(str(output / name), "wb") as target:
                target.setnchannels(params.nchannels)
                target.setsampwidth(params.sampwidth)
                target.setframerate(params.framerate)
                target.writeframes(data)
            rows.append({
                "id": index,
                "file": name,
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(duration, 3),
                "text_zh": clean_text(event.get("text", "")),
                "source_start": float(event["start"]),
                "source_end": float(event["end"]),
            })
    return rows
