# -*- coding: utf-8 -*-
"""Small ASS parser shared by the preprocessing tests."""
import re
from pathlib import Path


def read_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-16", "gbk"):
        try:
            return raw.decode(enc)
        except Exception:
            pass
    return raw.decode("utf-8", "replace")


def parse_time(text):
    m = re.match(r"^\s*(\d+):(\d+):(\d+)[.:](\d+)\s*$", text or "")
    if not m:
        return None
    h, mi, se, cs = map(int, m.groups())
    return h * 3600 + mi * 60 + se + cs / 100.0


def parse_ass(text, style=None):
    events = []
    styles = []
    fmt = None
    section = ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            continue
        if section == "[V4+ Styles]" and s.startswith("Style:"):
            styles.append(s.split(":", 1)[1].split(",", 1)[0].strip())
        if section != "[Events]":
            continue
        if s.startswith("Format:"):
            fmt = [x.strip() for x in s.split(":", 1)[1].split(",")]
            continue
        if not s.startswith("Dialogue:"):
            continue
        body = s.split(":", 1)[1]
        parts = body.split(",", len(fmt) - 1) if fmt else body.split(",", 9)
        data = dict(zip(fmt, [x.strip() for x in parts])) if fmt else {
            "Start": parts[1], "End": parts[2], "Style": parts[3],
            "Name": parts[4], "Text": parts[9] if len(parts) > 9 else "",
        }
        if style and data.get("Style") != style:
            continue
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
