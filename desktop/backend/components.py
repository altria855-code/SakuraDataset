# -*- coding: utf-8 -*-
"""Optional runtime components downloaded by the user.

Only small bootstrap components live here. Large ML dependencies are handled
separately so a GitHub-friendly installer can stay small.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

FFMPEG_OFFICIAL = os.environ.get(
    "SAKURA_FFMPEG_URL",
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
)
ML_MODULES = ("torch", "faster_whisper", "anime_speaker_embedding", "sklearn", "soundfile", "librosa", "speechbrain", "hyperpyyaml")
TORCH_INDEX = os.environ.get("SAKURA_TORCH_INDEX", "https://download.pytorch.org/whl/cu128")


def ffmpeg_paths(root: Path, settings: dict) -> tuple[Path, Path]:
    ffmpeg = Path(settings.get("ffmpeg_path") or (root / "bin" / "ffmpeg.exe"))
    ffprobe = Path(settings.get("ffprobe_path") or (root / "bin" / "ffprobe.exe"))
    if not (ffmpeg.is_file() and ffprobe.is_file()):
        bundled = Path(__file__).resolve().parents[1] / "bin"
        bundled_ffmpeg = bundled / "ffmpeg.exe"
        bundled_ffprobe = bundled / "ffprobe.exe"
        if bundled_ffmpeg.is_file() and bundled_ffprobe.is_file():
            return bundled_ffmpeg, bundled_ffprobe
    return ffmpeg, ffprobe


def ml_status(root: Path, settings: dict) -> dict:
    modules = {module: importlib.util.find_spec(module) is not None for module in ML_MODULES}
    return {
        "id": "ml",
        "name": "PyTorch / ML 依赖",
        "description": "分离、声纹、ASR 所需；安装体积较大，失败时会显示 pip 错误。",
        "size": "约 3-6 GB（取决于 CUDA）",
        "source": TORCH_INDEX,
        "installed": all(modules.values()),
        "modules": modules,
    }


def runtime_python() -> Path:
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        exe = executable.with_name("python.exe")
        if exe.is_file():
            return exe
    return executable


def _run_pip(args: list[str], update, start: float = 0.05, end: float = 0.9) -> None:
    command = [str(runtime_python()), "-m", "pip", *args, "--disable-pip-version-check"]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert process.stdout is not None
    for line in process.stdout:
        message = line.strip()
        if message:
            update(start, message[:180])
    if process.wait() != 0:
        raise RuntimeError("pip 安装失败，请检查网络或代理；可在设置里查看日志")


def install_ml(root: Path, settings: dict, update) -> dict:
    try:
        _run_pip(["--version"], update, 0.01, 0.02)
    except Exception as error:
        raise RuntimeError("最小运行环境缺少 pip，无法安装 ML 依赖") from error

    if importlib.util.find_spec("torch") is None:
        _run_pip(
            ["install", "torch==2.7.0+cu128", "--index-url", TORCH_INDEX],
            update, 0.05, 0.7,
        )
    _run_pip(
        [
            "install", "faster-whisper", "scikit-learn", "soundfile", "librosa",
            "speechbrain", "hyperpyyaml", "ruamel.yaml", "einops",
            "rotary-embedding-torch", "tqdm", "pyyaml", "sentencepiece",
        ],
        update, 0.7, 0.93,
    )
    wheel = Path(__file__).resolve().parents[1] / "components" / "anime_speaker_embedding-0.2.1-py3-none-any.whl"
    if not wheel.is_file():
        wheel = Path(__file__).resolve().parents[2] / "tmp" / "anime_speaker_embedding-0.2.1-py3-none-any.whl"
    if wheel.is_file():
        _run_pip(["install", str(wheel), "--no-deps"], update, 0.93, 1.0)
    update(1.0, "ML 依赖安装完成；重启程序后生效")
    return {"installed": True, "modules": ml_status(root, settings)["modules"]}


def ffmpeg_status(root: Path, settings: dict) -> dict:
    ffmpeg, ffprobe = ffmpeg_paths(root, settings)
    return {
        "id": "ffmpeg",
        "name": "FFmpeg",
        "description": "抽音、探测、缩略图所需；用户可以自己下载后选择。",
        "size": "约 200-400 MB",
        "source": FFMPEG_OFFICIAL,
        "installed": ffmpeg.is_file() and ffprobe.is_file(),
        "ffmpeg_path": str(ffmpeg),
        "ffprobe_path": str(ffprobe),
    }


def download_ffmpeg(root: Path, settings: dict, update) -> dict:
    root = Path(root)
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(root)) as temp:
        archive_path = Path(temp) / "ffmpeg.zip"
        request = urllib.request.Request(FFMPEG_OFFICIAL, headers={"User-Agent": "SakuraDataset/0.1"})
        with urllib.request.urlopen(request, timeout=60) as response, archive_path.open("wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                received += len(chunk)
                update(min(0.9, received / total) if total else 0.4, f"下载 FFmpeg {received // 1024 // 1024} MB")
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
            for binary in ("ffmpeg.exe", "ffprobe.exe"):
                matches = [name for name in names if name.replace("\\", "/").endswith(f"/bin/{binary}") or name == binary]
                if not matches:
                    raise RuntimeError(f"压缩包里找不到 {binary}")
                with archive.open(matches[0]) as source, (bin_dir / binary).open("wb") as target:
                    shutil.copyfileobj(source, target)
    settings["ffmpeg_path"] = str(bin_dir / "ffmpeg.exe")
    settings["ffprobe_path"] = str(bin_dir / "ffprobe.exe")
    update(1.0, "FFmpeg 安装完成")
    return {"ffmpeg_path": settings["ffmpeg_path"], "ffprobe_path": settings["ffprobe_path"]}
