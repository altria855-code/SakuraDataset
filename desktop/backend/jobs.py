# -*- coding: utf-8 -*-
"""Single-worker job queue with polling/SSE-friendly state."""
from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Job:
    id: str
    kind: str
    project_id: str
    episode_id: str | None = None
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def public(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "project_id": self.project_id,
            "episode_id": self.episode_id,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sakura-job")

    def submit(
        self,
        kind: str,
        project_id: str,
        function: Callable[[Callable[[float, str], None]], Any],
        *,
        episode_id: str | None = None,
    ) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], kind=kind, project_id=project_id, episode_id=episode_id)
        with self._lock:
            self._jobs[job.id] = job

        def update(progress: float, message: str = "") -> None:
            with self._lock:
                job.progress = max(0.0, min(1.0, float(progress)))
                if message:
                    job.message = message
                job.updated_at = time.time()

        def run() -> None:
            with self._lock:
                job.status = "running"
                job.updated_at = time.time()
            try:
                result = function(update)
            except Exception as error:  # job boundary: surface to UI, keep worker alive
                with self._lock:
                    job.status = "failed"
                    job.error = str(error)
                    job.message = "失败"
                    job.updated_at = time.time()
            else:
                with self._lock:
                    job.status = "done"
                    job.progress = 1.0
                    job.result = result
                    job.message = "完成"
                    job.updated_at = time.time()

        self._executor.submit(run)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def snapshot(self, job_id: str) -> dict | None:
        job = self.get(job_id)
        return job.public() if job else None

    def events(self, job_id: str):
        last = None
        while True:
            job = self.get(job_id)
            if job is None:
                yield "event: error\ndata: " + json.dumps({"error": "job not found"}, ensure_ascii=False) + "\n\n"
                return
            payload = json.dumps(job.public(), ensure_ascii=False)
            if payload != last:
                yield f"event: job\ndata: {payload}\n\n"
                last = payload
            if job.status in {"done", "failed", "cancelled"}:
                return
            time.sleep(0.4)

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if not job or job.status not in {"queued", "running"}:
            return False
        with self._lock:
            job.status = "cancelled"
            job.message = "已取消"
            job.updated_at = time.time()
        return True
