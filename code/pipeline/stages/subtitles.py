# -*- coding: utf-8 -*-
"""Subtitle-first stage: parse, align, cut one clip per dialogue line."""
from __future__ import annotations

import json
from pathlib import Path

from ..cut import cut_events
from ..offset import estimate_offset
from ..project import Project
from ..subtitles import guess_dialogue_styles, parse_ass_file, select_dialogue


def _outside_skip(event: dict, skip_ranges: list[tuple[float, float]] | None) -> bool:
    if not skip_ranges:
        return True
    midpoint = (float(event["start"]) + float(event["end"])) / 2
    return not any(start <= midpoint < end for start, end in skip_ranges)


def run_subtitle_branch(
    project: Project,
    episode_id: str,
    *,
    ass_path: str | Path,
    audio_path: str | Path,
    speech_intervals: list[tuple[float, float]] | None = None,
    style: str | tuple[str, ...] | None = None,
    offset: str | float = "auto",
    min_duration: float = 0.3,
    max_duration: float = 15.0,
    skip_ranges: list[tuple[float, float]] | None = None,
) -> dict:
    events, styles = parse_ass_file(ass_path)
    if style:
        selected_styles = (style,) if isinstance(style, str) else tuple(style)
    else:
        selected_styles = tuple(guess_dialogue_styles(events, styles))
    selected = select_dialogue(events, selected_styles)
    before_skip = len(selected)
    selected = [event for event in selected if _outside_skip(event, skip_ranges)]
    skipped = before_skip - len(selected)

    if isinstance(offset, str) and offset == "auto":
        offset_value = estimate_offset(
            [(event["start"], event["end"]) for event in selected],
            speech_intervals or [],
        )
    else:
        offset_value = float(offset)

    episode = project.episode_dir(episode_id)
    clips_dir = episode / "audio" / "clips"
    rows = cut_events(
        audio_path,
        selected,
        clips_dir,
        offset=offset_value,
        min_duration=min_duration,
        max_duration=max_duration,
    )

    payload = {
        "episode": episode_id,
        "ass": str(ass_path),
        "audio": str(audio_path),
        "styles": styles,
        "selected_styles": list(selected_styles),
        "offset": offset_value,
        "events": len(selected),
        "skipped_by_intro_outro": skipped,
        "clips": len(rows),
        "lines": rows,
    }
    (episode / "lines.json").write_bytes(
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )

    state = project.load_state()
    state.mark("subtitles", "done", {
        "events": len(selected),
        "styles": list(selected_styles),
        "offset": offset_value,
    })
    state.mark("cut", "done", {"clips": len(rows)})
    project.save_state(state)

    return {
        "offset": offset_value,
        "events": len(selected),
        "skipped_by_intro_outro": skipped,
        "clips": len(rows),
        "lines_path": str(episode / "lines.json"),
    }
