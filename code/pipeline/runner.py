# -*- coding: utf-8 -*-
"""Tiny stage runner with done-skip and failure handling."""
from __future__ import annotations

from collections.abc import Callable

from .project import Project


def run_stages(
    project: Project,
    episode_id: str,
    functions: dict[str, Callable[[Project, str], object]],
    *,
    order: list[str],
    force: bool = False,
) -> list[dict]:
    results = []
    for name in order:
        state = project.load_state()
        if state.is_done(name) and not force:
            results.append({"stage": name, "status": "skipped"})
            continue
        if name not in functions:
            raise KeyError(f"no stage function for {name}")
        state.mark(name, "running")
        project.save_state(state)
        try:
            value = functions[name](project, episode_id)
        except Exception as error:
            state = project.load_state()
            state.mark(name, "failed", {"error": str(error)})
            project.save_state(state)
            results.append({"stage": name, "status": "failed", "error": str(error)})
            break
        state = project.load_state()
        if not state.is_done(name):
            meta = value if isinstance(value, dict) else {}
            state.mark(name, "done", meta)
            project.save_state(state)
        results.append({"stage": name, "status": "done", "result": value})
    return results
