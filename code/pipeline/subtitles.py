# -*- coding: utf-8 -*-
"""ASS parsing and dialogue-style selection."""
from __future__ import annotations

import re
from pathlib import Path

_NON_DIALOGUE_STYLE = re.compile(
    r"^(op|ed|staff|credit|zhushi|note|comment|sign|title|karaoke|lyric|song)",
    re.IGNORECASE,
)


def read_text(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "gbk"):
        try:
            return raw.decode(encoding)
        except Exception:
            pass
    return raw.decode("utf-8", "replace")


def parse_time(text: str | None) -> float | None:
    match = re.match(r"^\s*(\d+):(\d+):(\d+)[.:](\d+)\s*$", text or "")
    if not match:
        return None
    hours, minutes, seconds, centiseconds = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + centiseconds / 100.0


def clean_text(text: str | None) -> str:
    text = re.sub(r"\{[^}]*\}", "", text or "")
    text = text.replace(r"\N", " ").replace(r"\n", " ")
    return re.sub(r"\s+", " ", text).strip()


def parse_ass_file(path: str | Path) -> tuple[list[dict], list[str]]:
    """Parse an ASS file, returning Dialogue events and style names."""
    events: list[dict] = []
    styles: list[str] = []
    fmt: list[str] | None = None
    section = ""
    for line in read_text(path).splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            continue
        if section == "[V4+ Styles]" and stripped.startswith("Style:"):
            styles.append(stripped.split(":", 1)[1].split(",", 1)[0].strip())
            continue
        if section != "[Events]":
            continue
        if stripped.startswith("Format:"):
            fmt = [item.strip() for item in stripped.split(":", 1)[1].split(",")]
            continue
        if not stripped.startswith("Dialogue:"):
            continue
        body = stripped.split(":", 1)[1]
        parts = body.split(",", len(fmt) - 1) if fmt else body.split(",", 9)
        data = dict(zip(fmt, [item.strip() for item in parts])) if fmt else {
            "Start": parts[1],
            "End": parts[2],
            "Style": parts[3],
            "Name": parts[4],
            "Text": parts[9] if len(parts) > 9 else "",
        }
        start = parse_time(data.get("Start"))
        end = parse_time(data.get("End"))
        if start is None or end is None or end <= start:
            continue
        events.append({
            "start": start,
            "end": end,
            "style": data.get("Style") or "",
            "name": data.get("Name") or "",
            "text": data.get("Text") or "",
        })
    return events, styles


def select_dialogue(events: list[dict], styles: tuple[str, ...] | list[str]) -> list[dict]:
    wanted = set(styles)
    return [event for event in events if event.get("style") in wanted]


def guess_dialogue_styles(events: list[dict], styles: list[str]) -> list[str]:
    """Heuristically pick dialogue styles, excluding OP/ED/staff/notes."""
    totals: dict[str, float] = {}
    for event in events:
        style = event.get("style") or ""
        if not style or _NON_DIALOGUE_STYLE.search(style):
            continue
        totals[style] = totals.get(style, 0.0) + (event["end"] - event["start"])
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    return [style for style, _ in ranked]
