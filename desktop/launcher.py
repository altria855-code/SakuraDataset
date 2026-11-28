# -*- coding: utf-8 -*-
"""Small native launcher for the portable Sakura Dataset package."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        # onefile: sys.executable points into the temp extraction dir on some builds
        return Path(sys.argv[0]).resolve().parent
    return Path(__file__).resolve().parent


def show_error(message: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, "Sakura Dataset", 0x10)
    except Exception:
        print(message, file=sys.stderr)


def main() -> int:
    base = app_dir()
    runtime = base / "runtime" / "pythonw.exe"
    server = base / "backend" / "server.py"
    if not runtime.is_file() or not server.is_file():
        show_error(f"程序文件不完整：\n{runtime}\n{server}")
        return 1

    data_root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SakuraDataset"
    data_root.mkdir(parents=True, exist_ok=True)
    log_dir = data_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("SAKURA_DATA_ROOT", str(data_root))
    log = open(log_dir / "launcher.log", "a", encoding="utf-8")
    subprocess.Popen(
        [str(runtime), str(server)],
        cwd=str(base),
        env=env,
        stdout=log,
        stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
