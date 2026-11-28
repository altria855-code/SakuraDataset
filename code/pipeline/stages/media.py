# -*- coding: utf-8 -*-
"""Import/probe, audio extraction and voice separation stages."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from ..project import Project

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FFMPEG = ROOT / "bin" / "ffmpeg.exe"
DEFAULT_FFPROBE = ROOT / "bin" / "ffprobe.exe"


def probe_media(path: str | Path, ffprobe_path: str | Path | None = None) -> dict:
    executable = Path(ffprobe_path) if ffprobe_path else DEFAULT_FFPROBE
    output = subprocess.check_output([
        str(executable), "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ])
    data = json.loads(output.decode("utf-8"))
    audio_streams = [
        stream for stream in data.get("streams", [])
        if stream.get("codec_type") == "audio"
    ]
    return {
        "path": str(path),
        "format": data.get("format", {}),
        "streams": data.get("streams", []),
        "audio_streams": audio_streams,
    }


def extract_audio(
    source: str | Path,
    output: str | Path,
    *,
    ffmpeg_path: str | Path | None = None,
    sample_rate: int = 44100,
    channels: int = 2,
) -> None:
    executable = Path(ffmpeg_path) if ffmpeg_path else DEFAULT_FFMPEG
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        str(executable), "-hide_banner", "-loglevel", "error",
        "-i", str(source), "-vn", "-ac", str(channels), "-ar", str(sample_rate),
        "-c:a", "pcm_s16le", "-y", str(target),
    ], check=True)


def make_thumbnail(
    source: str | Path,
    output: str | Path,
    *,
    ffmpeg_path: str | Path | None = None,
    at_seconds: float = 5.0,
) -> Path:
    """Extract one JPEG frame from a source video; retries at 0s for short clips."""
    executable = Path(ffmpeg_path) if ffmpeg_path else DEFAULT_FFMPEG
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    attempts = [max(0.0, float(at_seconds)), 0.0]
    last_error: Exception | None = None
    for at in attempts:
        command = [
            str(executable), "-hide_banner", "-loglevel", "error",
            "-ss", str(at), "-i", str(source),
            "-frames:v", "1", "-vf", "scale=320:-2",
            "-q:v", "3", "-y", str(target),
        ]
        try:
            subprocess.run(command, check=True, timeout=30)
            if target.is_file() and target.stat().st_size > 0:
                return target
        except Exception as error:
            last_error = error
    if last_error:
        raise last_error
    raise RuntimeError(f"thumbnail not produced: {target}")


def run_import(
    project: Project,
    episode_id: str,
    source: str | Path,
    *,
    ffprobe_path: str | Path | None = None,
) -> dict:
    media = probe_media(source, ffprobe_path)
    episode = project.episode_dir(episode_id)
    (episode / "media.json").write_bytes(
        (json.dumps(media, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    state = project.load_state()
    state.mark("import", "done", {
        "source": str(source),
        "audio_streams": len(media["audio_streams"]),
    })
    project.save_state(state)
    return {"audio_streams": len(media["audio_streams"]), "media": media}


def run_extract(
    project: Project,
    episode_id: str,
    source: str | Path,
    *,
    ffmpeg_path: str | Path | None = None,
    sample_rate: int = 44100,
    channels: int = 2,
) -> dict:
    episode = project.episode_dir(episode_id)
    output = episode / "audio" / "source.wav"
    started = time.time()
    extract_audio(
        source, output,
        ffmpeg_path=ffmpeg_path,
        sample_rate=sample_rate,
        channels=channels,
    )
    state = project.load_state()
    state.mark("extract", "done", {
        "output": str(output),
        "elapsed_seconds": round(time.time() - started, 2),
    })
    project.save_state(state)
    return {"output": str(output)}


def run_import_extract(
    project: Project,
    episode_id: str,
    source: str | Path,
    *,
    ffmpeg_path: str | Path | None = None,
    ffprobe_path: str | Path | None = None,
    sample_rate: int = 44100,
    channels: int = 2,
) -> dict:
    imported = run_import(project, episode_id, source, ffprobe_path=ffprobe_path)
    extracted = run_extract(
        project, episode_id, source,
        ffmpeg_path=ffmpeg_path,
        sample_rate=sample_rate,
        channels=channels,
    )
    return {
        "audio_streams": imported["audio_streams"],
        "source_wav": extracted["output"],
    }


def run_separate(project: Project, episode_id: str, provider: object) -> dict:
    episode = project.episode_dir(episode_id)
    source = episode / "audio" / "source.wav"
    vocals = episode / "audio" / "vocals.wav"
    other = episode / "audio" / "other.wav"
    if not source.is_file():
        raise FileNotFoundError(f"source audio not found: {source}")
    started = time.time()
    provider.separate(str(source), str(vocals), str(other))
    for output in (vocals, other):
        if not output.is_file() or output.stat().st_size <= 0:
            raise RuntimeError(f"separator output invalid: {output}")
    state = project.load_state()
    state.mark("separate", "done", {
        "provider": getattr(provider, "name", type(provider).__name__),
        "vocals": str(vocals),
        "other": str(other),
        "elapsed_seconds": round(time.time() - started, 2),
    })
    project.save_state(state)
    return {
        "provider": getattr(provider, "name", type(provider).__name__),
        "vocals": str(vocals),
        "other": str(other),
    }
