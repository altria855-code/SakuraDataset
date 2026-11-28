# -*- coding: utf-8 -*-
"""Small resumable-free model downloader with a curated catalog.

Models are never bundled with the app. HuggingFace is the upstream source;
hf-mirror is used by default because the direct endpoint is often unreachable
on the target network. Users can point at local files instead.
"""
from __future__ import annotations

import os
import shutil
import urllib.request
from pathlib import Path

OFFICIAL = "https://huggingface.co"
MIRROR = os.environ.get("SAKURA_MODEL_MIRROR", "https://hf-mirror.com").rstrip("/")

CATALOG = {
    "separator": {
        "name": "人声分离模型",
        "description": "BS-RoFormer ViperX-1297，用于 ③ 分离人声与 BGM。",
        "repo": "licyk/rvc-model",
        "source": "https://huggingface.co/licyk/rvc-model/tree/main/separation",
        "license": "见模型仓库说明",
        "kind": "file",
        "setting_key": "separator_model",
        "local_dir": "models/separator",
        "files": {
            "separation/model_bs_roformer_ep_317_sdr_12.9755.ckpt": "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
            "separation/model_bs_roformer_ep_317_sdr_12.9755.yaml": "model_bs_roformer_ep_317_sdr_12.9755.yaml",
        },
        "setting_file": "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        "size": "约 300-640 MB",
    },
    "embedding": {
        "name": "动漫声纹模型",
        "description": "anime_speaker_embedding ECAPA-TDNN GroupNorm，用于 ⑤ 聚类。",
        "repo": "litagin/anime_speaker_embedding_ecapa_tdnn_groupnorm",
        "source": "https://huggingface.co/litagin/anime_speaker_embedding_ecapa_tdnn_groupnorm",
        "license": "MIT",
        "kind": "file",
        "setting_key": "embedding_model",
        "local_dir": "models/anime_speaker_embedding_char",
        "files": {"embedding_model.pth": "embedding_model.pth"},
        "setting_file": "embedding_model.pth",
        "size": "约 83 MB",
    },
    "asr": {
        "name": "ASR 模型",
        "description": "faster-whisper large-v3（CTranslate2），用于 ⑥ 目标角色转写。",
        "repo": "Systran/faster-whisper-large-v3",
        "source": "https://huggingface.co/Systran/faster-whisper-large-v3",
        "license": "MIT",
        "kind": "directory",
        "setting_key": "asr_model",
        "local_dir": "models/faster-whisper",
        "files": {
            "config.json": "config.json",
            "model.bin": "model.bin",
            "preprocessor_config.json": "preprocessor_config.json",
            "tokenizer.json": "tokenizer.json",
            "vocabulary.json": "vocabulary.json",
        },
        "setting_file": None,
        "size": "约 3 GB",
    },
}


def _model_dir(data_root: Path, model_id: str) -> Path:
    entry = CATALOG[model_id]
    return Path(data_root) / entry["local_dir"]


def _download_file(url: str, target: Path, update) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "SakuraDataset/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response, temp.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        received = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            received += len(chunk)
            if total:
                update(min(0.99, received / total), f"{target.name} {received // (1024 * 1024)} MB")
            else:
                update(0.5, f"{target.name} {received // (1024 * 1024)} MB")
    temp.replace(target)


def catalog_status(data_root: Path, settings: dict) -> list[dict]:
    items = []
    for model_id, entry in CATALOG.items():
        directory = _model_dir(data_root, model_id)
        paths = [directory / local for local in entry["files"].values()]
        installed = bool(paths) and all(path.is_file() and path.stat().st_size > 0 for path in paths)
        setting_value = settings.get(entry["setting_key"])
        items.append({
            "id": model_id,
            "name": entry["name"],
            "description": entry["description"],
            "source": entry["source"],
            "official_source": entry["source"],
            "mirror_source": f"{MIRROR}/{entry['repo']}/tree/main",
            "license": entry["license"],
            "kind": entry["kind"],
            "size": entry["size"],
            "installed": installed,
            "directory": str(directory),
            "setting_value": setting_value,
            "files": [str(path) for path in paths],
        })
    return items


def download_model(
    model_id: str,
    data_root: Path,
    settings: dict,
    update,
    *,
    source: str = "official",
) -> dict:
    if model_id not in CATALOG:
        raise ValueError(f"unknown model: {model_id}")
    if source not in {"official", "mirror"}:
        raise ValueError(f"unknown source: {source}")
    entry = CATALOG[model_id]
    base_url = OFFICIAL if source == "official" else MIRROR
    directory = _model_dir(data_root, model_id)
    directory.mkdir(parents=True, exist_ok=True)
    files = list(entry["files"].items())
    for index, (remote, local) in enumerate(files):
        target = directory / local

        def file_update(value: float, message: str, index=index) -> None:
            base = index / len(files)
            update(min(0.99, base + value / len(files)), message)

        url = f"{base_url}/{entry['repo']}/resolve/main/{remote}"
        try:
            _download_file(url, target, file_update)
        except Exception as error:
            if source == "official":
                raise RuntimeError(
                    f"官方源下载失败：{error}。可以改用镜像源重试。"
                ) from error
            raise
    setting_value = None
    if entry["setting_file"]:
        setting_value = str(directory / entry["setting_file"])
    else:
        setting_value = str(directory)
    settings[entry["setting_key"]] = setting_value
    update(1.0, "模型下载完成")
    return {
        "id": model_id,
        "setting_key": entry["setting_key"],
        "setting_value": setting_value,
        "directory": str(directory),
    }
