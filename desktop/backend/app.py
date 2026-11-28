# -*- coding: utf-8 -*-
"""FastAPI application for the Sakura Dataset desktop app."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Optional, Union

BACKEND_DIR = Path(__file__).resolve().parent
APP_DIR = BACKEND_DIR.parent
# dev: desktop/backend -> biggest/code; packaged: SakuraDataset/backend -> SakuraDataset/code
if (APP_DIR / "code" / "pipeline").is_dir():
    ROOT = APP_DIR
elif (APP_DIR.parent / "code" / "pipeline").is_dir():
    ROOT = APP_DIR.parent
else:
    ROOT = APP_DIR
CODE = ROOT / "code"
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, StreamingResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from pipeline.project import Project  # noqa: E402
from pipeline.stages.media import run_extract, run_import  # noqa: E402
from pipeline.stages.subtitles import run_subtitle_branch  # noqa: E402

from components import download_ffmpeg, ffmpeg_paths, ffmpeg_status, install_ml, ml_status  # noqa: E402
from jobs import JobManager  # noqa: E402
from model_manager import MIRROR, catalog_status, download_model  # noqa: E402
from paths import config_path, projects_root  # noqa: E402

INVALID_NAME_CHARS = set('<>:"/\\|?*\x00')
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    display_name: Optional[str] = None


class EpisodeImport(BaseModel):
    episode_id: str = Field(min_length=1, max_length=32)
    source: str = Field(min_length=1)


class ExtractRequest(BaseModel):
    source: Optional[str] = None


class SubtitleRequest(BaseModel):
    ass_path: str = Field(min_length=1)
    style: Optional[str] = None
    offset: Union[str, float] = "auto"
    min_duration: float = 0.3
    max_duration: float = 15.0


class SettingsUpdate(BaseModel):
    separator_model: Optional[str] = None
    embedding_model: Optional[str] = None
    asr_model: Optional[str] = None
    ffmpeg_path: Optional[str] = None
    ffprobe_path: Optional[str] = None


class ClusterRequest(BaseModel):
    k: int = Field(default=6, ge=2, le=20)
    reference_line_id: int


class TargetRequest(BaseModel):
    reference_line_id: int
    speaker_id: str = "target"
    display_name: Optional[str] = None


class AsrTextUpdate(BaseModel):
    text_ja: str


class ExportRequest(BaseModel):
    export_root: Optional[str] = None
    episodes: Optional[list] = None


class ModelDownloadRequest(BaseModel):
    source: str = "official"


class ProjectTargetUpdate(BaseModel):
    display_name: Optional[str] = None
    speaker_id: Optional[str] = None
    episodes: Optional[dict] = None


class QcRequest(BaseModel):
    min_duration: float = 0.4
    min_db: float = -60.0


class SkipRequest(BaseModel):
    skip_intro: bool = False
    intro_seconds: float = 0.0
    skip_outro: bool = False
    outro_seconds: float = 0.0


class GlobalClusterRequest(BaseModel):
    k: int = 6


class GlobalTargetRequest(BaseModel):
    cluster_id: int
    speaker_id: str = "target"
    display_name: Optional[str] = None


def validate_name(name: str) -> str:
    value = name.strip()
    if not value or value in {".", ".."} or value != name:
        raise HTTPException(status_code=400, detail="项目名不能为空，首尾不能有空格")
    if len(value) > 80 or any(char in INVALID_NAME_CHARS or ord(char) < 32 for char in value):
        raise HTTPException(status_code=400, detail="项目名包含 Windows 不允许的字符")
    if value.endswith((".", " ")):
        raise HTTPException(status_code=400, detail="项目名不能以点或空格结尾")
    if value.split(".")[0].upper() in RESERVED_NAMES:
        raise HTTPException(status_code=400, detail="项目名是 Windows 保留名称")
    return value


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def validate_episode_id(value: str) -> str:
    episode_id = value.strip()
    if not episode_id or len(episode_id) > 32 or any(char in INVALID_NAME_CHARS or ord(char) < 32 for char in episode_id):
        raise HTTPException(status_code=400, detail="集 ID 不合法")
    if episode_id in {".", ".."} or episode_id.endswith((".", " ")):
        raise HTTPException(status_code=400, detail="集 ID 不合法")
    return episode_id


def _episode_dir(project: Project, episode_id: str) -> Path:
    episode = (project.path / "episodes" / validate_episode_id(episode_id)).resolve()
    if episode.parent != (project.path / "episodes").resolve():
        raise HTTPException(status_code=400, detail="集路径越界")
    episode.mkdir(parents=True, exist_ok=True)
    return episode


def _read_episode_source(episode: Path) -> str | None:
    payload = _read_json(episode / "source.json", {})
    value = payload.get("path") if isinstance(payload, dict) else None
    return str(value) if value else None


def _write_episode_source(episode: Path, source: Path) -> None:
    (episode / "source.json").write_text(
        json.dumps({"path": str(source)}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _excluded_ids(episode: Path) -> set[int]:
    payload = _read_json(episode / "cluster_edits.json", {})
    return {int(value) for value in payload.get("excluded", [])}


def _skip_settings(episode: Path) -> dict:
    payload = _read_json(episode / "skip.json", {})
    return {
        "skip_intro": bool(payload.get("skip_intro", False)),
        "intro_seconds": float(payload.get("intro_seconds", 0.0) or 0.0),
        "skip_outro": bool(payload.get("skip_outro", False)),
        "outro_seconds": float(payload.get("outro_seconds", 0.0) or 0.0),
    }


def _skip_ranges(episode: Path) -> list[tuple[float, float]]:
    settings = _skip_settings(episode)
    media = _read_json(episode / "media.json", {})
    duration = float(media.get("format", {}).get("duration") or 0.0)
    ranges = []
    if settings["skip_intro"] and settings["intro_seconds"] > 0:
        ranges.append((0.0, settings["intro_seconds"]))
    if settings["skip_outro"] and settings["outro_seconds"] > 0 and duration > 0:
        ranges.append((max(0.0, duration - settings["outro_seconds"]), duration))
    return ranges


def _invalidate_cut_downstream(episode: Path) -> None:
    for name in ("lines.json", "lines_asr.json", "text_qc.json", "qc.json"):
        path = episode / name
        if path.is_file():
            path.unlink()
    clips = episode / "audio" / "clips"
    if clips.is_dir():
        for path in clips.glob("*.wav"):
            path.unlink()
    export_dir = episode / "export"
    if export_dir.is_dir():
        shutil.rmtree(export_dir, ignore_errors=True)


def _invalidate_episode_downstream(episode: Path) -> None:
    """A changed target invalidates ASR, text QC, final QC and export."""
    for name in ("lines_asr.json", "text_qc.json", "qc.json"):
        path = episode / name
        if path.is_file():
            path.unlink()
    export_dir = episode / "export"
    if export_dir.is_dir():
        shutil.rmtree(export_dir, ignore_errors=True)


def _episode_summary(episode: Path) -> dict:
    media = _read_json(episode / "media.json", {})
    format_info = media.get("format", {}) if isinstance(media, dict) else {}
    streams = media.get("streams", []) if isinstance(media, dict) else []
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
    subtitle_streams = [stream for stream in streams if stream.get("codec_type") == "subtitle"]
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio = episode / "audio"
    lines_path = episode / "lines.json"
    lines = _read_json(lines_path, {}) if lines_path.is_file() else {}
    video = video_streams[0] if video_streams else None

    def track(stream: dict) -> dict:
        tags = stream.get("tags", {}) or {}
        return {
            "index": stream.get("index"),
            "codec": stream.get("codec_name"),
            "profile": stream.get("profile"),
            "channels": stream.get("channels"),
            "sample_rate": stream.get("sample_rate"),
            "bit_rate": stream.get("bit_rate"),
            "language": tags.get("language"),
            "title": tags.get("title"),
        }

    return {
        "id": episode.name,
        "path": str(episode),
        "subtitle_path": (
            (lines.get("ass") if isinstance(lines, dict) else None)
            or _read_json(episode / "subtitle.json", {}).get("ass_path")
        ),
        "skip": _skip_settings(episode),
        "media": {
            "format": format_info.get("format_name"),
            "container": format_info.get("format_name"),
            "duration": format_info.get("duration"),
            "size": format_info.get("size"),
            "bit_rate": format_info.get("bit_rate"),
            "filename": Path(media.get("path", "")).name if media.get("path") else None,
            "audio_streams": len(audio_streams),
            "audio": [track(stream) for stream in audio_streams],
            "subtitles": [track(stream) for stream in subtitle_streams],
            "has_embedded_subtitles": bool(subtitle_streams),
            "video": {
                "codec": video.get("codec_name"),
                "profile": video.get("profile"),
                "width": video.get("width"),
                "height": video.get("height"),
            } if video else None,
        },
        "files": {
            "source_wav": (audio / "source.wav").is_file(),
            "vocals": (audio / "vocals.wav").is_file(),
            "other": (audio / "other.wav").is_file(),
            "clips": len(list((audio / "clips").glob("*.wav"))) if (audio / "clips").is_dir() else 0,
            "lines": len(lines.get("lines", [])) if isinstance(lines, dict) else 0,
        },
    }


def _project_summary(project: Project) -> dict:
    episodes_dir = project.path / "episodes"
    episodes = sorted([p for p in episodes_dir.iterdir() if p.is_dir()]) if episodes_dir.is_dir() else []
    return {
        "id": project.name,
        "name": project.config.get("display_name") or project.name,
        "created_at": project.config.get("created_at"),
        "path": str(project.path),
        "episode_count": len(episodes),
    }


def _project_detail(project: Project) -> dict:
    episodes_dir = project.path / "episodes"
    episodes = sorted([p for p in episodes_dir.iterdir() if p.is_dir()]) if episodes_dir.is_dir() else []
    state = project.load_state()
    return {
        **_project_summary(project),
        "config": project.config,
        "episodes": [_episode_summary(episode) for episode in episodes],
        "stages": {name: entry.get("status", "pending") for name, entry in state.data.get("stages", {}).items()},
    }


def _project_target_payload(project: Project) -> dict:
    target_cfg = project.config.get("target", {}) or {}
    included_cfg = project.config.get("target_episodes", {}) or {}
    episodes_dir = project.path / "episodes"
    items = []
    audio = []
    speaker_id = target_cfg.get("speaker_id")
    display_name = target_cfg.get("display_name") or speaker_id
    if episodes_dir.is_dir():
        for episode in sorted(path for path in episodes_dir.iterdir() if path.is_dir()):
            target_path = episode / "target.json"
            target = _read_json(target_path, {}) if target_path.is_file() else {}
            members = sorted(int(value) for value in target.get("members", []))
            lines = _read_json(episode / "lines.json", {}).get("lines", [])
            asr_rows = _read_json(episode / "lines_asr.json", {}).get("rows", [])
            asr_by_id = {int(row["id"]): row for row in asr_rows}
            by_id = {int(row["id"]): row for row in lines}
            has_target = bool(members)
            included = has_target and bool(included_cfg.get(episode.name, True))
            if not speaker_id and target.get("speaker_id"):
                speaker_id = target["speaker_id"]
                display_name = display_name or speaker_id
            item = {
                "id": episode.name,
                "included": included,
                "has_target": has_target,
                "cluster": target.get("cluster"),
                "size": len(members),
            }
            items.append(item)
            if not included:
                continue
            for line_id in members:
                row = by_id.get(line_id, {})
                if not row.get("file"):
                    continue
                audio.append({
                    "episode": episode.name,
                    "id": line_id,
                    "file": row["file"],
                    "text_zh": row.get("text_zh", ""),
                    "text_ja": asr_by_id.get(line_id, {}).get("text_ja", ""),
                    "start": row.get("start"),
                    "duration": row.get("duration"),
                    "url": f"/api/projects/{project.name}/episodes/{episode.name}/clips/{row['file']}",
                })
    return {
        "project_id": project.name,
        "speaker_id": speaker_id,
        "display_name": display_name,
        "episodes": items,
        "audio": audio,
        "total": len(audio),
    }


def _project_global_payload(project: Project) -> dict | None:
    path = project.path / "global_clusters.json"
    if not path.is_file():
        return None
    payload = _read_json(path, {})
    labels = payload.get("labels", {})
    included_cfg = project.config.get("target_episodes", {}) or {}
    target_cluster = project.config.get("target", {}).get("global_cluster")
    rows_by_cluster: dict[int, list[dict]] = {}
    episode_rows = []
    for episode_id in payload.get("episodes", []):
        episode = project.path / "episodes" / episode_id
        if not episode.is_dir():
            continue
        included = bool(included_cfg.get(episode_id, True))
        episode_rows.append({"id": episode_id, "included": included})
        if not included:
            continue
        lines = _read_json(episode / "lines.json", {}).get("lines", [])
        asr_rows = _read_json(episode / "lines_asr.json", {}).get("rows", [])
        asr_by_id = {int(row["id"]): row for row in asr_rows}
        by_id = {int(row["id"]): row for row in lines}
        for line_id, cluster in labels.get(episode_id, {}).items():
            row = by_id.get(int(line_id))
            if not row or not row.get("file"):
                continue
            rows_by_cluster.setdefault(int(cluster), []).append({
                "episode": episode_id,
                "id": int(line_id),
                "file": row["file"],
                "text_zh": row.get("text_zh", ""),
                "text_ja": asr_by_id.get(int(line_id), {}).get("text_ja", ""),
                "start": row.get("start"),
                "duration": row.get("duration"),
                "url": f"/api/projects/{project.name}/episodes/{episode_id}/clips/{row['file']}",
            })
    clusters = []
    for cluster_id, rows in sorted(rows_by_cluster.items()):
        clusters.append({
            "id": cluster_id,
            "size": len(rows),
            "samples": rows,
        })
    return {
        "k": payload.get("k"),
        "episodes": episode_rows,
        "clusters": clusters,
        "target_cluster": target_cluster,
    }


def _project_qc_payload(project: Project) -> dict:
    target = _project_target_payload(project)
    included = [item["id"] for item in target["episodes"] if item["included"]]
    counts = {"accept": 0, "uncertain": 0, "reject": 0}
    rows = []
    for episode_id in included:
        episode = project.path / "episodes" / episode_id
        qc = _read_json(episode / "qc.json", {})
        for key in counts:
            counts[key] += int(qc.get("counts", {}).get(key, 0))
        for row in qc.get("rows", []):
            rows.append({**row, "episode": episode_id})
    return {
        "project_id": project.name,
        "speaker_id": target.get("speaker_id"),
        "display_name": target.get("display_name"),
        "episodes": included,
        "target_members": len(rows),
        "counts": counts,
        "rows": rows,
    }


def _get_project(root: Path, project_id: str) -> Project:
    base = projects_root(root).resolve()
    project_dir = (base / project_id).resolve()
    if project_dir.parent != base or not (project_dir / "project.json").is_file():
        raise HTTPException(status_code=404, detail="项目不存在")
    return Project.load(project_dir)


def create_app(root: Path | None = None) -> FastAPI:
    app = FastAPI(title="Sakura Dataset", version="0.1.0")
    app.state.data_root = Path(root).resolve() if root else None
    app.state.jobs = JobManager()
    app.state.settings_path = config_path(app.state.data_root)
    app.state.settings = _read_json(app.state.settings_path, {})
    projects_root(app.state.data_root)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": "0.1.0"}

    def _settings_payload() -> dict:
        model = app.state.settings.get("separator_model")
        embedding = app.state.settings.get("embedding_model") or str(
            ROOT / "models/anime_speaker_embedding_char/embedding_model.pth"
        )
        asr = app.state.settings.get("asr_model") or str(ROOT / "models/faster-whisper")
        root = app.state.data_root or app.state.settings_path.parent
        ffmpeg, ffprobe = ffmpeg_paths(root, app.state.settings)
        return {
            "data_root": str((app.state.data_root or app.state.settings_path.parent).resolve()),
            "separator_model": model,
            "model_exists": bool(model and Path(model).is_file()),
            "embedding_model": embedding if Path(embedding).is_file() else None,
            "embedding_exists": Path(embedding).is_file(),
            "asr_model": asr if Path(asr).is_dir() else None,
            "asr_exists": Path(asr).is_dir(),
            "ffmpeg_path": str(ffmpeg),
            "ffprobe_path": str(ffprobe),
            "ffmpeg_exists": ffmpeg.is_file() and ffprobe.is_file(),
        }

    @app.get("/api/settings")
    def get_settings() -> dict:
        return _settings_payload()

    @app.put("/api/settings")
    def update_settings(payload: SettingsUpdate) -> dict:
        if payload.separator_model is not None:
            if payload.separator_model:
                model = Path(payload.separator_model).expanduser().resolve()
                if not model.is_file():
                    raise HTTPException(status_code=404, detail="分离模型文件不存在")
                app.state.settings["separator_model"] = str(model)
            else:
                app.state.settings.pop("separator_model", None)
        if payload.embedding_model is not None:
            if payload.embedding_model:
                model = Path(payload.embedding_model).expanduser().resolve()
                if not model.is_file():
                    raise HTTPException(status_code=404, detail="声纹模型文件不存在")
                app.state.settings["embedding_model"] = str(model)
            else:
                app.state.settings.pop("embedding_model", None)
        if payload.asr_model is not None:
            if payload.asr_model:
                model = Path(payload.asr_model).expanduser().resolve()
                if not model.is_dir():
                    raise HTTPException(status_code=404, detail="ASR 模型目录不存在")
                app.state.settings["asr_model"] = str(model)
            else:
                app.state.settings.pop("asr_model", None)
        for key in ("ffmpeg_path", "ffprobe_path"):
            value = getattr(payload, key)
            if value is not None:
                if value:
                    path = Path(value).expanduser().resolve()
                    if not path.is_file():
                        raise HTTPException(status_code=404, detail=f"{key} 文件不存在")
                    app.state.settings[key] = str(path)
                else:
                    app.state.settings.pop(key, None)
        app.state.settings_path.parent.mkdir(parents=True, exist_ok=True)
        app.state.settings_path.write_text(
            json.dumps(app.state.settings, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return _settings_payload()

    def _tool_paths() -> tuple[Path, Path]:
        root = app.state.data_root or app.state.settings_path.parent
        ffmpeg, ffprobe = ffmpeg_paths(root, app.state.settings)
        if not ffmpeg.is_file() or not ffprobe.is_file():
            bundled_ffmpeg = ROOT / "bin" / "ffmpeg.exe"
            bundled_ffprobe = ROOT / "bin" / "ffprobe.exe"
            if bundled_ffmpeg.is_file() and bundled_ffprobe.is_file():
                return bundled_ffmpeg, bundled_ffprobe
        return ffmpeg, ffprobe

    @app.get("/api/setup/status")
    def setup_status() -> dict:
        root = app.state.data_root or app.state.settings_path.parent
        ffmpeg = ffmpeg_status(root, app.state.settings)
        models = {item["id"]: item for item in catalog_status(root, app.state.settings)}
        ml_ready = ml_status(root, app.state.settings)["installed"]
        items = [
            {
                "id": "ffmpeg",
                "name": "FFmpeg",
                "description": "抽音、探测、缩略图",
                "installed": ffmpeg["installed"],
                "required": True,
            },
            {
                "id": "ml",
                "name": "PyTorch / ML 依赖",
                "description": "分离、声纹、ASR 运行环境",
                "installed": ml_ready,
                "required": True,
            },
        ]
        for model_id, item in models.items():
            items.append({
                "id": model_id,
                "name": item["name"],
                "description": item["description"],
                "installed": item["installed"],
                "required": True,
            })
        return {
            "ready": all(item["installed"] for item in items),
            "items": items,
        }

    @app.get("/api/components")
    def list_components() -> dict:
        root = app.state.data_root or app.state.settings_path.parent
        return {"components": [ffmpeg_status(root, app.state.settings), ml_status(root, app.state.settings)]}

    @app.post("/api/components/ml/install", status_code=202)
    def install_ml_endpoint():
        root = app.state.data_root or app.state.settings_path.parent

        def work(update):
            return install_ml(root, app.state.settings, update)

        job = app.state.jobs.submit("component:ml", "settings", work)
        return job.public()

    @app.post("/api/components/ffmpeg/download", status_code=202)
    def download_ffmpeg_endpoint():
        root = app.state.data_root or app.state.settings_path.parent

        def work(update):
            result = download_ffmpeg(root, app.state.settings, update)
            app.state.settings_path.parent.mkdir(parents=True, exist_ok=True)
            app.state.settings_path.write_text(
                json.dumps(app.state.settings, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return result

        job = app.state.jobs.submit("component:ffmpeg", "settings", work)
        return job.public()

    @app.get("/api/models")
    def list_models() -> dict:
        root = app.state.data_root or app.state.settings_path.parent
        return {"mirror": MIRROR, "models": catalog_status(root, app.state.settings)}

    @app.post("/api/models/{model_id}/download", status_code=202)
    def download_model_endpoint(model_id: str, payload: ModelDownloadRequest):
        source = payload.source
        if source not in {"official", "mirror"}:
            raise HTTPException(status_code=400, detail="下载源只能是 official 或 mirror")
        root = app.state.data_root or app.state.settings_path.parent
        current = catalog_status(root, app.state.settings)
        target = next((item for item in current if item["id"] == model_id), None)
        if target is None:
            raise HTTPException(status_code=404, detail="未知模型")

        def work(update):
            result = download_model(model_id, root, app.state.settings, update, source=source)
            app.state.settings_path.parent.mkdir(parents=True, exist_ok=True)
            app.state.settings_path.write_text(
                json.dumps(app.state.settings, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return result

        job = app.state.jobs.submit(f"model:{model_id}:{source}", "settings", work)
        return job.public()

    @app.get("/api/projects")
    def list_projects() -> list[dict]:
        base = projects_root(app.state.data_root)
        items = []
        for project_dir in sorted(base.iterdir()):
            if (project_dir / "project.json").is_file():
                try:
                    items.append(_project_summary(Project.load(project_dir)))
                except OSError:
                    continue
        return items

    @app.post("/api/projects", status_code=201)
    def create_project(payload: ProjectCreate) -> dict:
        name = validate_name(payload.name)
        base = projects_root(app.state.data_root)
        project_dir = base / name
        if project_dir.exists():
            raise HTTPException(status_code=409, detail="项目已存在")
        project = Project.create(app.state.data_root or base.parent, name)
        if payload.display_name:
            project.config["display_name"] = payload.display_name.strip()
            (project.path / "project.json").write_text(
                json.dumps(project.config, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        return _project_detail(project)

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> dict:
        return _project_detail(_get_project(app.state.data_root, project_id))

    @app.get("/api/projects/{project_id}/episodes")
    def list_episodes(project_id: str) -> list[dict]:
        project = _get_project(app.state.data_root, project_id)
        episodes_dir = project.path / "episodes"
        return [
            _episode_summary(path)
            for path in sorted(episodes_dir.iterdir())
            if path.is_dir()
        ] if episodes_dir.is_dir() else []

    @app.delete("/api/projects/{project_id}")
    def delete_project(project_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        base = projects_root(app.state.data_root).resolve()
        target = project.path.resolve()
        if target.parent != base:
            raise HTTPException(status_code=400, detail="拒绝删除项目根目录之外的路径")
        shutil.rmtree(target)
        return {"deleted": True, "id": project_id}

    @app.get("/api/projects/{project_id}/speakers")
    def project_speakers(project_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        result = _project_target_payload(project)
        result["global"] = _project_global_payload(project)
        return result

    @app.put("/api/projects/{project_id}/speakers")
    def update_project_speakers(project_id: str, payload: ProjectTargetUpdate) -> dict:
        project = _get_project(app.state.data_root, project_id)
        target_cfg = project.config.setdefault("target", {})
        if payload.speaker_id:
            target_cfg["speaker_id"] = payload.speaker_id
        if payload.display_name:
            target_cfg["display_name"] = payload.display_name
        if payload.episodes is not None:
            valid = {
                path.name for path in (project.path / "episodes").iterdir()
                if path.is_dir()
            } if (project.path / "episodes").is_dir() else set()
            project.config["target_episodes"] = {
                key: bool(value) for key, value in payload.episodes.items() if key in valid
            }
        (project.path / "project.json").write_text(
            json.dumps(project.config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return _project_target_payload(project)

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/skip")
    def get_skip(project_id: str, episode_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode_dir(project, episode_id)
        return _skip_settings(episode)

    @app.put("/api/projects/{project_id}/episodes/{episode_id}/skip")
    def update_skip(project_id: str, episode_id: str, payload: SkipRequest) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode_dir(project, episode_id)
        (episode / "skip.json").write_text(
            json.dumps(payload.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        _invalidate_cut_downstream(episode)
        return _skip_settings(episode)

    @app.post("/api/projects/{project_id}/global-cluster", status_code=202)
    def global_cluster(project_id: str, payload: Optional[GlobalClusterRequest] = None):
        project = _get_project(app.state.data_root, project_id)
        episodes = [
            path.name for path in (project.path / "episodes").iterdir()
            if path.is_dir()
            and (path / "embeddings.npy").is_file()
            and (path / "embedding_ids.json").is_file()
        ] if (project.path / "episodes").is_dir() else []
        included_cfg = project.config.get("target_episodes", {}) or {}
        episodes = [episode_id for episode_id in episodes if bool(included_cfg.get(episode_id, True))]
        if not episodes:
            raise HTTPException(status_code=409, detail="没有可跨集聚类的声纹，请先跑各集声纹")

        def work(update):
            from pipeline.stages.global_cluster import run_global_cluster
            update(0.2, "合并各集声纹")
            result = run_global_cluster(project, sorted(episodes), k=(payload.k if payload else 6))
            update(1.0, "跨集聚类完成")
            return result

        job = app.state.jobs.submit("global-cluster", project.name, work)
        return job.public()

    @app.post("/api/projects/{project_id}/global-target")
    def global_target(project_id: str, payload: GlobalTargetRequest):
        project = _get_project(app.state.data_root, project_id)
        from pipeline.stages.global_cluster import apply_global_target
        global_clusters = _read_json(project.path / "global_clusters.json", {})
        included_cfg = project.config.get("target_episodes", {}) or {}
        included = [
            episode_id for episode_id in global_clusters.get("episodes", [])
            if bool(included_cfg.get(episode_id, True))
        ]
        if not included:
            raise HTTPException(status_code=409, detail="没有勾选参与的集")
        result = apply_global_target(project, payload.cluster_id, payload.speaker_id, included)
        for episode_id in result["episodes"]:
            _invalidate_episode_downstream(project.episode_dir(episode_id))
        project.config.setdefault("target", {})["display_name"] = payload.display_name or payload.speaker_id
        (project.path / "project.json").write_text(
            json.dumps(project.config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        response = _project_target_payload(project)
        response["global"] = _project_global_payload(project)
        return response

    @app.post("/api/projects/{project_id}/episodes/import")
    def import_episode(project_id: str, payload: EpisodeImport) -> dict:
        project = _get_project(app.state.data_root, project_id)
        source = Path(payload.source).expanduser().resolve()
        if not source.is_file():
            raise HTTPException(status_code=404, detail="片源文件不存在")
        episode = _episode_dir(project, payload.episode_id)
        _, ffprobe = _tool_paths()
        if not ffprobe.is_file():
            raise HTTPException(status_code=409, detail="缺少 FFmpeg/ffprobe，请先在设置里下载或选择")
        result = run_import(
            project,
            episode.name,
            source,
            ffprobe_path=ffprobe,
        )
        if not result.get("audio_streams"):
            raise HTTPException(status_code=400, detail="片源里没有音轨")
        _write_episode_source(episode, source)
        return {"episode": _episode_summary(episode), "probe": result}

    def _start_extract(project: Project, episode_id: str, source_path: str | None):
        episode = _episode_dir(project, episode_id)
        source = Path(source_path).expanduser().resolve() if source_path else _read_episode_source(episode)
        if not source or not Path(source).is_file():
            raise HTTPException(status_code=404, detail="没有可用的片源，请先导入")
        jobs = app.state.jobs

        def work(update):
            update(0.05, "准备抽音")
            ffmpeg, _ = _tool_paths()
            if not ffmpeg.is_file():
                raise RuntimeError("缺少 FFmpeg，请先在设置里下载或选择")
            result = run_extract(
                project,
                episode_id,
                source,
                ffmpeg_path=ffmpeg,
            )
            update(1.0, "抽音完成")
            return result

        return jobs.submit("extract", project.name, work, episode_id=episode_id)

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/extract", status_code=202)
    def extract_episode(project_id: str, episode_id: str, payload: Optional[ExtractRequest] = None):
        project = _get_project(app.state.data_root, project_id)
        job = _start_extract(project, episode_id, payload.source if payload else None)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/separate", status_code=202)
    def separate_episode(project_id: str, episode_id: str):
        project = _get_project(app.state.data_root, project_id)
        episode = _episode_dir(project, episode_id)
        if not (episode / "audio" / "source.wav").is_file():
            raise HTTPException(status_code=409, detail="请先抽音")
        model = (
            app.state.settings.get("separator_model")
            or os.environ.get("SAKURA_SEPARATOR_MODEL")
            or project.config.get("separator", {}).get("model")
            or str(ROOT / "models/separator/model_bs_roformer_ep_317_sdr_12.9755.ckpt")
        )
        if not Path(model).is_file():
            raise HTTPException(status_code=409, detail="缺少人声分离模型，请在设置中选择模型文件")

        def work(update):
            from pipeline.providers.separator import RoformerSeparator
            from pipeline.stages.media import run_separate

            update(0.05, "加载分离模型")
            provider = RoformerSeparator(model, device="cuda")
            update(0.15, "分离人声")
            result = run_separate(project, episode_id, provider)
            update(1.0, "分离完成")
            return result

        job = app.state.jobs.submit("separate", project.name, work, episode_id=episode_id)
        return job.public()

    def _start_subtitle(project: Project, episode_id: str, payload: SubtitleRequest):
        episode = _episode_dir(project, episode_id)
        ass = Path(payload.ass_path).expanduser().resolve()
        if not ass.is_file():
            raise HTTPException(status_code=404, detail="字幕文件不存在")
        audio = episode / "audio" / "vocals.wav"
        if not audio.is_file():
            audio = episode / "audio" / "source.wav"
        if not audio.is_file():
            raise HTTPException(status_code=409, detail="请先抽音")
        jobs = app.state.jobs

        def work(update):
            update(0.05, "解析字幕")
            result = run_subtitle_branch(
                project,
                episode_id,
                ass_path=ass,
                audio_path=audio,
                style=payload.style,
                offset=payload.offset,
                min_duration=payload.min_duration,
                max_duration=payload.max_duration,
                skip_ranges=_skip_ranges(episode),
            )
            (episode / "subtitle.json").write_text(
                json.dumps({
                    "ass_path": str(ass),
                    "style": payload.style,
                    "offset": payload.offset,
                }, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            update(1.0, "切句完成")
            return result

        return jobs.submit("subtitles", project.name, work, episode_id=episode_id)

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/subtitles", status_code=202)
    def subtitles_episode(project_id: str, episode_id: str, payload: SubtitleRequest):
        project = _get_project(app.state.data_root, project_id)
        job = _start_subtitle(project, episode_id, payload)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/cut", status_code=202)
    def cut_episode(project_id: str, episode_id: str, payload: SubtitleRequest):
        project = _get_project(app.state.data_root, project_id)
        job = _start_subtitle(project, episode_id, payload)
        return job.public()

    @app.post("/api/projects/{project_id}/extract-all", status_code=202)
    def extract_all(project_id: str):
        project = _get_project(app.state.data_root, project_id)
        episodes = [
            path for path in (project.path / "episodes").iterdir()
            if path.is_dir() and _read_episode_source(path)
        ] if (project.path / "episodes").is_dir() else []
        if not episodes:
            raise HTTPException(status_code=409, detail="项目里没有已导入的集")

        def work(update):
            results = []
            for index, episode in enumerate(episodes):
                update(index / len(episodes), f"抽音 {episode.name}")
                ffmpeg, _ = _tool_paths()
                if not ffmpeg.is_file():
                    raise RuntimeError("缺少 FFmpeg，请先在设置里下载或选择")
                results.append({"episode": episode.name, "result": run_extract(
                    project, episode.name, _read_episode_source(episode),
                    ffmpeg_path=ffmpeg,
                )})
            update(1.0, "全部抽音完成")
            return results

        job = app.state.jobs.submit("extract-all", project.name, work)
        return job.public()

    @app.post("/api/projects/{project_id}/cut-all", status_code=202)
    def cut_all(project_id: str):
        project = _get_project(app.state.data_root, project_id)
        episodes = [
            path for path in (project.path / "episodes").iterdir()
            if path.is_dir() and (path / "subtitle.json").is_file()
        ] if (project.path / "episodes").is_dir() else []
        if not episodes:
            raise HTTPException(status_code=409, detail="项目里没有已配置字幕的集")

        def work(update):
            results = []
            for index, episode in enumerate(episodes):
                config = _read_json(episode / "subtitle.json", {})
                audio = episode / "audio" / "vocals.wav"
                if not audio.is_file():
                    audio = episode / "audio" / "source.wav"
                update(index / len(episodes), f"切句 {episode.name}")
                results.append({"episode": episode.name, "result": run_subtitle_branch(
                    project, episode.name,
                    ass_path=config["ass_path"],
                    audio_path=audio,
                    style=config.get("style"),
                    offset=config.get("offset", "auto"),
                    skip_ranges=_skip_ranges(episode),
                )})
            update(1.0, "全部切句完成")
            return results

        job = app.state.jobs.submit("cut-all", project.name, work)
        return job.public()

    def _episode(project: Project, episode_id: str) -> Path:
        episode = _episode_dir(project, episode_id)
        if not (episode / "audio" / "clips").is_dir():
            raise HTTPException(status_code=409, detail="该集还没有切句")
        return episode

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/thumbnail")
    def episode_thumbnail(project_id: str, episode_id: str):
        project = _get_project(app.state.data_root, project_id)
        episode = _episode_dir(project, episode_id)
        thumbnail = episode / "thumbnail.jpg"
        if not thumbnail.is_file() or thumbnail.stat().st_size <= 0:
            source = _read_episode_source(episode) or project.config.get("sources", {}).get("video")
            if not source or not Path(source).is_file():
                raise HTTPException(status_code=404, detail="没有可用的片源生成缩略图")
            from pipeline.stages.media import make_thumbnail
            ffmpeg, _ = _tool_paths()
            if not ffmpeg.is_file():
                raise HTTPException(status_code=409, detail="缺少 FFmpeg，请先在设置里下载或选择")
            try:
                make_thumbnail(source, thumbnail, ffmpeg_path=ffmpeg)
            except Exception as error:
                raise HTTPException(status_code=500, detail=f"缩略图生成失败: {error}") from error
        return FileResponse(str(thumbnail), media_type="image/jpeg", filename="thumbnail.jpg")

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/clips/{filename}")
    def clip_audio(project_id: str, episode_id: str, filename: str):
        project = _get_project(app.state.data_root, project_id)
        episode = _episode_dir(project, episode_id)
        if Path(filename).name != filename or not filename.lower().endswith(".wav"):
            raise HTTPException(status_code=404, detail="片段不存在")
        path = episode / "audio" / "clips" / filename
        if not path.is_file():
            raise HTTPException(status_code=404, detail="片段不存在")
        return FileResponse(str(path), media_type="audio/wav", filename=filename)

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/speakers")
    def speakers(project_id: str, episode_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        clusters_path = episode / "clusters.json"
        target_path = episode / "target.json"
        lines = _read_json(episode / "lines.json", {}).get("lines", [])
        by_id = {int(row["id"]): row for row in lines}
        if not clusters_path.is_file():
            raise HTTPException(status_code=409, detail="还没有聚类，请先运行声纹")
        clusters = _read_json(clusters_path, {})
        target = _read_json(target_path, {}) if target_path.is_file() else {}
        labels = clusters.get("labels", {})
        sizes = clusters.get("sizes", {})
        excluded = _excluded_ids(episode)
        samples = []
        for cluster_id, size in sorted(sizes.items(), key=lambda item: int(item[0])):
            members = [
                int(line_id) for line_id, label in labels.items()
                if int(label) == int(cluster_id) and int(line_id) not in excluded
            ]
            items = []
            for line_id in members[:30]:
                row = by_id.get(line_id, {})
                if not row.get("file"):
                    continue
                items.append({
                    "id": line_id,
                    "file": row["file"],
                    "text_zh": row.get("text_zh", ""),
                    "text_ja": row.get("text_ja", ""),
                    "start": row.get("start"),
                    "duration": row.get("duration"),
                    "url": f"/api/projects/{project_id}/episodes/{episode_id}/clips/{row['file']}",
                })
            samples.append({
                "id": int(cluster_id),
                "size": len(members),
                "members": members,
                "samples": items,
            })
        target_members = sorted(
            int(value) for value in target.get("members", []) if int(value) not in excluded
        )
        target_audio = []
        for line_id in target_members:
            row = by_id.get(line_id, {})
            if not row.get("file"):
                continue
            target_audio.append({
                "id": line_id,
                "file": row["file"],
                "text_zh": row.get("text_zh", ""),
                "text_ja": row.get("text_ja", ""),
                "start": row.get("start"),
                "duration": row.get("duration"),
                "url": f"/api/projects/{project_id}/episodes/{episode_id}/clips/{row['file']}",
            })
        return {
            "episode": episode_id,
            "k": clusters.get("k"),
            "clusters": samples,
            "target": {
                "cluster": target.get("cluster"),
                "speaker_id": target.get("speaker_id"),
                "reference_line_id": target.get("reference_line_id"),
                "size": len(target_members),
                "audio": target_audio,
            } if target else None,
        }

    @app.delete("/api/projects/{project_id}/episodes/{episode_id}/speakers/{line_id}")
    def exclude_speaker_sample(project_id: str, episode_id: str, line_id: int) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        edits_path = episode / "cluster_edits.json"
        edits = _read_json(edits_path, {"excluded": []})
        excluded = {int(value) for value in edits.get("excluded", [])}
        excluded.add(line_id)
        edits["excluded"] = sorted(excluded)
        edits_path.write_text(json.dumps(edits, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        target_path = episode / "target.json"
        if target_path.is_file():
            target = _read_json(target_path, {})
            target["members"] = [
                int(value) for value in target.get("members", []) if int(value) != line_id
            ]
            target_path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _invalidate_episode_downstream(episode)
        return {"excluded": True, "id": line_id}

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/embed", status_code=202)
    def embed_episode(project_id: str, episode_id: str):
        project = _get_project(app.state.data_root, project_id)
        _episode(project, episode_id)
        model = (
            app.state.settings.get("embedding_model")
            or str(ROOT / "models/anime_speaker_embedding_char/embedding_model.pth")
        )
        if not Path(model).is_file():
            raise HTTPException(status_code=409, detail="缺少动漫声纹模型，请在设置中选择")

        def work(update):
            from pipeline.providers.embedding import AnimeSpeakerEmbeddingProvider
            from pipeline.stages.embed import run_embed
            update(0.05, "加载声纹模型")
            provider = AnimeSpeakerEmbeddingProvider(model, variant="char", device="cuda")
            result = run_embed(project, episode_id, provider)
            update(1.0, "声纹完成")
            return result

        job = app.state.jobs.submit("embed", project.name, work, episode_id=episode_id)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/cluster", status_code=202)
    def cluster_episode(project_id: str, episode_id: str, payload: ClusterRequest):
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        if not (episode / "embeddings.npy").is_file():
            raise HTTPException(status_code=409, detail="还没有声纹，请先运行声纹")

        def work(update):
            from pipeline.stages.cluster import run_cluster
            update(0.2, "聚类")
            result = run_cluster(
                project, episode_id, k=payload.k, reference_line_id=payload.reference_line_id,
            )
            update(1.0, "聚类完成")
            return result

        job = app.state.jobs.submit("cluster", project.name, work, episode_id=episode_id)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/target")
    def target_episode(project_id: str, episode_id: str, payload: TargetRequest) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        from pipeline.stages.target import run_target
        result = run_target(
            project, episode_id,
            reference_line_id=payload.reference_line_id,
            speaker_id=payload.speaker_id,
        )
        excluded = _excluded_ids(episode)
        if excluded:
            target_path = episode / "target.json"
            target = _read_json(target_path, {})
            target["members"] = [
                int(value) for value in target.get("members", []) if int(value) not in excluded
            ]
            target_path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            result["members"] = target["members"]
            result["cluster_size"] = len(target["members"])
        project.config["target"] = {
            "reference_line_id": payload.reference_line_id,
            "speaker_id": payload.speaker_id,
            "display_name": payload.display_name or payload.speaker_id,
        }
        project.config.setdefault("target_episodes", {})[episode_id] = True
        (project.path / "project.json").write_text(
            json.dumps(project.config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        _invalidate_episode_downstream(episode)
        return result

    def _project_asr_rows(project: Project) -> list[dict]:
        target = _project_target_payload(project)
        included = {item["id"] for item in target["episodes"] if item["included"]}
        rows = []
        for episode_id in sorted(included):
            episode = project.path / "episodes" / episode_id
            target_data = _read_json(episode / "target.json", {})
            members = {int(value) for value in target_data.get("members", [])}
            asr_path = episode / "lines_asr.json"
            lines = _read_json(asr_path, {}).get("rows", []) if asr_path.is_file() else _read_json(episode / "lines.json", {}).get("lines", [])
            for row in lines:
                if int(row["id"]) not in members:
                    continue
                rows.append({
                    **row,
                    "episode": episode_id,
                    "text_zh": row.get("text_zh", ""),
                    "text_ja": row.get("text_ja", ""),
                    "url": f"/api/projects/{project.name}/episodes/{episode_id}/clips/{row['file']}",
                })
        return rows

    @app.get("/api/projects/{project_id}/asr")
    def project_asr(project_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        return {"project_id": project.name, "rows": _project_asr_rows(project)}

    @app.post("/api/projects/{project_id}/asr-target", status_code=202)
    def project_asr_target(project_id: str):
        project = _get_project(app.state.data_root, project_id)
        target = _project_target_payload(project)
        included = [item["id"] for item in target["episodes"] if item["included"]]
        if not included:
            raise HTTPException(status_code=409, detail="没有勾选参与的目标角色集")
        model = app.state.settings.get("asr_model") or str(ROOT / "models/faster-whisper")
        if not Path(model).is_dir():
            raise HTTPException(status_code=409, detail="缺少 ASR 模型，请在设置中选择")

        def work(update):
            from pipeline.providers.asr import FasterWhisperProvider
            from pipeline.stages.asr import run_asr_target
            provider = FasterWhisperProvider(model, device="cuda", compute_type="float16", language="ja", beam_size=5)
            results = []
            for index, episode_id in enumerate(included):
                update(index / len(included), f"ASR {episode_id}")
                results.append({"episode": episode_id, "result": run_asr_target(project, episode_id, provider, hotwords=[])})
            update(1.0, "项目目标 ASR 完成")
            return results

        job = app.state.jobs.submit("asr-target-all", project.name, work)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/asr-target", status_code=202)
    def asr_target(project_id: str, episode_id: str):
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        if not (episode / "target.json").is_file():
            raise HTTPException(status_code=409, detail="请先在 ⑤ 选目标角色")
        model = app.state.settings.get("asr_model") or str(ROOT / "models/faster-whisper")
        if not Path(model).is_dir():
            raise HTTPException(status_code=409, detail="缺少 ASR 模型，请在设置中选择")

        def work(update):
            from pipeline.providers.asr import FasterWhisperProvider
            from pipeline.stages.asr import run_asr_target
            update(0.05, "加载 ASR 模型")
            provider = FasterWhisperProvider(model, device="cuda", compute_type="float16", language="ja", beam_size=5)
            update(0.1, "目标角色逐行 ASR")
            result = run_asr_target(project, episode_id, provider, hotwords=[])
            update(1.0, "ASR 完成")
            return result

        job = app.state.jobs.submit("asr-target", project.name, work, episode_id=episode_id)
        return job.public()

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/asr")
    def get_asr(project_id: str, episode_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        target = _read_json(episode / "target.json", {})
        members = {int(value) for value in target.get("members", [])}
        asr_path = episode / "lines_asr.json"
        if asr_path.is_file():
            lines = _read_json(asr_path, {}).get("rows", [])
        else:
            lines = _read_json(episode / "lines.json", {}).get("lines", [])
        rows = []
        for row in lines:
            if int(row["id"]) not in members:
                continue
            rows.append({
                **row,
                "text_zh": row.get("text_zh", ""),
                "text_ja": row.get("text_ja", ""),
                "url": f"/api/projects/{project_id}/episodes/{episode_id}/clips/{row['file']}",
            })
        return {"episode": episode_id, "rows": rows}

    def _asr_path(episode: Path) -> Path:
        path = episode / "lines_asr.json"
        if not path.is_file():
            raise HTTPException(status_code=409, detail="还没有 ASR 结果")
        return path

    @app.put("/api/projects/{project_id}/episodes/{episode_id}/asr/{line_id}")
    def update_asr_text(project_id: str, episode_id: str, line_id: int, payload: AsrTextUpdate) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        path = _asr_path(episode)
        data = _read_json(path, {})
        for row in data.get("rows", []):
            if int(row["id"]) == line_id:
                row["text_ja"] = payload.text_ja
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                return row
        raise HTTPException(status_code=404, detail="ASR 行不存在")

    @app.delete("/api/projects/{project_id}/episodes/{episode_id}/asr/{line_id}")
    def delete_asr_row(project_id: str, episode_id: str, line_id: int) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        path = _asr_path(episode)
        data = _read_json(path, {})
        rows = [row for row in data.get("rows", []) if int(row["id"]) != line_id]
        if len(rows) == len(data.get("rows", [])):
            raise HTTPException(status_code=404, detail="ASR 行不存在")
        data["rows"] = rows
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"deleted": True, "id": line_id}

    @app.get("/api/projects/{project_id}/qc")
    def project_qc(project_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        return _project_qc_payload(project)

    @app.post("/api/projects/{project_id}/qc", status_code=202)
    def run_project_qc(project_id: str, payload: Optional[QcRequest] = None):
        project = _get_project(app.state.data_root, project_id)
        target = _project_target_payload(project)
        included = [item["id"] for item in target["episodes"] if item["included"]]
        if not included:
            raise HTTPException(status_code=409, detail="没有勾选参与的目标角色集")
        thresholds = payload or QcRequest()

        def work(update):
            from pipeline.stages.qc import run_final_qc
            from pipeline.stages.text_qc import run_text_qc
            results = []
            for index, episode_id in enumerate(included):
                update(index / len(included), f"QC {episode_id}")
                run_text_qc(project, episode_id, min_duration=thresholds.min_duration, min_db=thresholds.min_db)
                results.append({"episode": episode_id, "result": run_final_qc(project, episode_id)})
            update(1.0, "项目 QC 完成")
            return results

        job = app.state.jobs.submit("qc-project", project.name, work)
        return job.public()

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/qc", status_code=202)
    def run_qc(project_id: str, episode_id: str):
        project = _get_project(app.state.data_root, project_id)
        _episode(project, episode_id)

        def work(update):
            from pipeline.stages.qc import run_final_qc
            from pipeline.stages.text_qc import run_text_qc
            update(0.2, "文本 QC")
            run_text_qc(project, episode_id)
            update(0.7, "目标 QC")
            result = run_final_qc(project, episode_id)
            update(1.0, "QC 完成")
            return result

        job = app.state.jobs.submit("qc", project.name, work, episode_id=episode_id)
        return job.public()

    @app.get("/api/projects/{project_id}/episodes/{episode_id}/qc")
    def get_qc(project_id: str, episode_id: str) -> dict:
        project = _get_project(app.state.data_root, project_id)
        episode = _episode(project, episode_id)
        return _read_json(episode / "qc.json", {"episode": episode_id, "rows": [], "counts": {}})

    @app.post("/api/projects/{project_id}/episodes/{episode_id}/export", status_code=202)
    def export_episode(project_id: str, episode_id: str, payload: Optional[ExportRequest] = None):
        project = _get_project(app.state.data_root, project_id)
        _episode(project, episode_id)
        target = _project_target_payload(project)
        target_episode = next((item for item in target["episodes"] if item["id"] == episode_id), None)
        if target_episode is None or not target_episode["included"] or not target_episode["has_target"]:
            raise HTTPException(status_code=409, detail="该集没有参与 ⑤ 的目标角色，不能导出")

        def work(update):
            from pipeline.stages.export import run_export
            update(0.2, "写导出文件")
            result = run_export(
                project, episode_id,
                export_root=payload.export_root if payload and payload.export_root else None,
            )
            update(1.0, "导出完成")
            return result

        job = app.state.jobs.submit("export", project.name, work, episode_id=episode_id)
        return job.public()

    @app.post("/api/projects/{project_id}/export-merged", status_code=202)
    def export_merged(project_id: str, payload: Optional[ExportRequest] = None):
        project = _get_project(app.state.data_root, project_id)
        target = _project_target_payload(project)
        allowed = [
            item["id"] for item in target["episodes"]
            if item["included"] and (project.path / "episodes" / item["id"] / "qc.json").is_file()
        ]
        requested = payload.episodes if payload and payload.episodes else allowed
        episodes = [episode_id for episode_id in requested if episode_id in allowed]
        if not episodes:
            raise HTTPException(status_code=409, detail="没有可合并导出的集；请确认 ⑤ 勾选且 ⑦ 已完成")

        def work(update):
            from pipeline.stages.export import run_export_merged
            update(0.2, "合并各集 QC 结果")
            result = run_export_merged(
                project, sorted(episodes),
                export_root=payload.export_root if payload and payload.export_root else None,
            )
            update(1.0, "合并导出完成")
            return result

        job = app.state.jobs.submit("export-merged", project.name, work)
        return job.public()

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        snapshot = app.state.jobs.snapshot(job_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return snapshot

    @app.get("/api/jobs/{job_id}/events")
    def job_events(job_id: str):
        if app.state.jobs.get(job_id) is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return StreamingResponse(app.state.jobs.events(job_id), media_type="text/event-stream")

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> dict:
        if not app.state.jobs.cancel(job_id):
            raise HTTPException(status_code=409, detail="任务无法取消")
        return {"cancelled": True}

    @app.get("/api/issues")
    def list_issues() -> list[dict]:
        with app.state.jobs._lock:
            jobs = list(app.state.jobs._jobs.values())
        issues = []
        for job in jobs:
            if job.status == "failed":
                issues.append({
                    "job_id": job.id,
                    "project_id": job.project_id,
                    "episode_id": job.episode_id,
                    "kind": job.kind,
                    "message": job.error or "任务失败",
                    "severity": "error",
                    "created_at": job.created_at,
                })
        return sorted(issues, key=lambda issue: issue["created_at"], reverse=True)

    return app


app = create_app()
