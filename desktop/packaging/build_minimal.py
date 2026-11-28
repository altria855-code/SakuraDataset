# -*- coding: utf-8 -*-
"""Build a GitHub-friendly minimal package.

Includes a clean Python core and app code/frontend, but not torch, CUDA,
ffmpeg, or model weights. Those components are downloaded from the app.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
ROOT = DESKTOP.parent
DEST = DESKTOP / "dist" / "SakuraDatasetMin"
PYTHON_HOME = Path(os.environ.get("SAKURA_PYTHON_HOME", sys.base_prefix))
REQUIREMENTS = [
    "fastapi==0.162.5",
    "uvicorn==0.54.0",
    "pywebview==6.2.1",
    "pip",
]


def run(command: list[str], *, check: bool = True) -> None:
    print("+", " ".join(command))
    subprocess.run(command, check=check)


def copy_tree(source: Path, target: Path, *, ignore=("__pycache__", "tests", ".venv", "*.pyc")) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*ignore))


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    runtime = DEST / "runtime"
    site_packages = runtime / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)
    (DEST / "bin").mkdir(exist_ok=True)
    (DEST / "models").mkdir(exist_ok=True)
    (DEST / "logs").mkdir(exist_ok=True)
    (DEST / "components").mkdir(exist_ok=True)
    wheel = ROOT / "tmp" / "anime_speaker_embedding-0.2.1-py3-none-any.whl"
    if wheel.is_file():
        shutil.copy2(wheel, DEST / "components" / wheel.name)

    print(f"copying clean Python core from {PYTHON_HOME}")
    excludes = [
        str(PYTHON_HOME / "Doc"),
        str(PYTHON_HOME / "Tools"),
        str(PYTHON_HOME / "include"),
        str(PYTHON_HOME / "libs"),
        str(PYTHON_HOME / "Lib" / "site-packages"),
        str(PYTHON_HOME / "Scripts"),
    ]
    result = subprocess.run([
        "robocopy", str(PYTHON_HOME), str(runtime), "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS",
        "/XD", *excludes, "__pycache__",
    ])
    if result.returncode >= 8:
        raise SystemExit(f"robocopy failed: {result.returncode}")

    copy_tree(ROOT / "code", DEST / "code")
    copy_tree(DESKTOP / "backend", DEST / "backend")
    copy_tree(DESKTOP / "frontend" / "dist", DEST / "frontend" / "dist")
    copy_tree(DESKTOP / "assets", DEST / "assets")
    for name in ("launcher.py",):
        shutil.copy2(DESKTOP / name, DEST / name)
    for name in ("install.ps1", "uninstall.ps1", "install.bat", "uninstall.bat", "start.bat"):
        source = DESKTOP / "packaging" / name
        if source.is_file():
            shutil.copy2(source, DEST / name)

    print("installing app dependencies into minimal runtime")
    run([
        sys.executable, "-m", "pip", "install", "--target", str(site_packages),
        *REQUIREMENTS, "--disable-pip-version-check",
    ])

    print("building SakuraDataset.exe launcher")
    run([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--noconsole",
        "--name", "SakuraDataset",
        "--icon", str(DESKTOP / "assets" / "icon.ico"),
        "--distpath", str(DEST),
        "--workpath", str(DESKTOP / "packaging" / "build_minimal_launcher"),
        "--specpath", str(DESKTOP / "packaging" / "build_minimal_launcher"),
        str(DESKTOP / "launcher.py"),
    ])

    # Make a small portable package for testing; Setup.exe is built separately.
    payload = DESKTOP / "dist" / "SakuraDatasetMin.payload.zip"
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in DEST.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(DEST))
    print("built", DEST)
    print("payload", payload, f"{payload.stat().st_size / 1024**2:.1f} MB")


if __name__ == "__main__":
    main()
