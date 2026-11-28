# -*- coding: utf-8 -*-
"""Start the local FastAPI server and the pywebview desktop window."""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
import webview
from fastapi.staticfiles import StaticFiles

BACKEND_DIR = Path(__file__).resolve().parent
APP_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
if (APP_DIR / "code" / "pipeline").is_dir():
    ROOT = APP_DIR
elif (APP_DIR.parent / "code" / "pipeline").is_dir():
    ROOT = APP_DIR.parent
else:
    ROOT = APP_DIR
sys.path.insert(0, str(ROOT / "code"))

from app import app  # noqa: E402
from native import NativeApi  # noqa: E402

DIST = APP_DIR / "frontend" / "dist"
if not DIST.is_dir():
    DIST = ROOT / "desktop" / "frontend" / "dist"
ICON = APP_DIR / "assets" / "icon.ico"
if not ICON.is_file():
    ICON = ROOT / "desktop" / "assets" / "icon.ico"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_server(port: int, timeout: float = 12.0) -> None:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/health"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.15)
    raise RuntimeError("本地后端启动超时")


def main() -> None:
    dev_url = os.environ.get("SAKURA_FRONTEND_URL")
    if DIST.is_dir() and not dev_url:
        app.mount("/", StaticFiles(directory=str(DIST), html=True), name="frontend")
    elif not dev_url:
        raise SystemExit("前端尚未构建，请先运行 npm run build，或设置 SAKURA_FRONTEND_URL 指向 Vite dev server。")

    if os.environ.get("SAKURA_HEADLESS") == "1":
        port = int(os.environ.get("SAKURA_PORT", "8766"))
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        return

    port = free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="sakura-api", daemon=True)
    thread.start()
    wait_for_server(port)

    url = dev_url or f"http://127.0.0.1:{port}/"
    webview.create_window(
        "Sakura Dataset",
        url,
        js_api=NativeApi(),
        width=1440,
        height=900,
        min_size=(1100, 700),
    )
    webview.start(
        debug=bool(os.environ.get("SAKURA_DEBUG")),
        private_mode=False,
        icon=str(ICON) if ICON.is_file() else None,
    )
    server.should_exit = True
    thread.join(timeout=5)


if __name__ == "__main__":
    main()
