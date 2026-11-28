# -*- coding: utf-8 -*-
"""Assemble a portable SakuraDataset folder.

This copies the known-good GPT-SoVITS Python runtime (Python 3.9 + torch/CUDA)
and adds the app, frontend dist, ffmpeg and a small launcher.
Models are intentionally not copied.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
ROOT = DESKTOP.parent
DEST = DESKTOP / "dist" / "SakuraDataset"
RUNTIME_SRC = Path(os.environ.get("SAKURA_RUNTIME", r"D:/Tool/GPT-SoVITS-v2pro-20250604-nvidia50/runtime"))
BUILD = DESKTOP / "packaging" / "build"


def ignore_junk(directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in {"__pycache__", ".pytest_cache", ".venv", "tests", "*.pyc"}}


def copy_tree(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=ignore_junk)


def run(command: list[str], *, check: bool = True) -> None:
    print("+", " ".join(command))
    subprocess.run(command, check=check)


def main() -> None:
    if not RUNTIME_SRC.is_dir():
        raise SystemExit(f"runtime not found: {RUNTIME_SRC}")
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "models").mkdir(exist_ok=True)
    (DEST / "logs").mkdir(exist_ok=True)

    runtime_target = DEST / "runtime"
    if not runtime_target.is_dir():
        print(f"copying runtime {RUNTIME_SRC} -> {runtime_target}")
        result = subprocess.run([
            "robocopy", str(RUNTIME_SRC), str(runtime_target), "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS",
        ])
        if result.returncode not in (0, 1):
            raise SystemExit(f"robocopy failed: {result.returncode}")

    copy_tree(ROOT / "code", DEST / "code")
    copy_tree(DESKTOP / "backend", DEST / "backend")
    copy_tree(DESKTOP / "frontend" / "dist", DEST / "frontend" / "dist")
    copy_tree(DESKTOP / "assets", DEST / "assets")
    copy_tree(ROOT / "bin", DEST / "bin")
    shutil.copy2(DESKTOP / "launcher.py", DEST / "launcher.py")

    print("installing pywebview into copied runtime")
    run([str(runtime_target / "python.exe"), "-m", "pip", "install", "pywebview==6.2.1", "--disable-pip-version-check"])
    embedding_wheel = ROOT / "tmp" / "anime_speaker_embedding-0.2.1-py3-none-any.whl"
    if embedding_wheel.is_file():
        print("installing anime speaker embedding into copied runtime (no deps; keep CUDA torch)")
        # Never let pip replace the runtime's CUDA torch with a CPU wheel.
        run([
            str(runtime_target / "python.exe"), "-m", "pip", "install",
            str(embedding_wheel), "speechbrain==1.1.2", "hyperpyyaml", "ruamel.yaml",
            "--no-deps", "--disable-pip-version-check",
        ])

    build = BUILD
    if build.exists():
        shutil.rmtree(build)
    build.mkdir(parents=True)
    run([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--noconsole",
        "--name", "SakuraDataset",
        "--icon", str(DESKTOP / "assets" / "icon.ico"),
        "--distpath", str(DEST),
        "--workpath", str(build / "work"),
        "--specpath", str(build),
        str(DESKTOP / "launcher.py"),
    ])

    (DEST / "start.bat").write_text(
        '@echo off\r\ncd /d "%~dp0"\r\nstart "" "runtime\\pythonw.exe" "backend\\server.py"\r\n',
        encoding="utf-8",
    )
    for name in ("install.ps1", "uninstall.ps1", "install.bat", "uninstall.bat"):
        source = DESKTOP / "packaging" / name
        if source.is_file():
            shutil.copy2(source, DEST / name)
    (DEST / "README.txt").write_text(
        "Sakura Dataset 第一版\n"
        "双击 SakuraDataset.exe 启动。\n"
        "安装到用户目录：运行 install.bat 或 install.ps1。\n"
        "项目数据默认在 %LOCALAPPDATA%\\SakuraDataset。\n"
        "模型不随包分发；请在设置里选择或下载模型。\n",
        encoding="utf-8",
    )
    print("built", DEST)


if __name__ == "__main__":
    main()
