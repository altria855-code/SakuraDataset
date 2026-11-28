# -*- coding: utf-8 -*-
"""Native Windows dialogs exposed to the React UI through pywebview."""
from __future__ import annotations

from pathlib import Path

import webview


class NativeApi:
    def _window(self):
        if not webview.windows:
            return None
        return webview.windows[0]

    def pick_file(self, kind: str = "video") -> str | None:
        window = self._window()
        if window is None:
            return None
        if kind == "subtitle":
            file_types = ("字幕 (*.ass;*.srt)", "所有文件 (*.*)")
        elif kind == "model":
            file_types = ("模型 (*.ckpt;*.pth;*.pt)", "所有文件 (*.*)")
        else:
            file_types = ("视频 (*.mp4;*.mkv;*.mov;*.avi;*.webm;*.ts;*.flv)", "所有文件 (*.*)")
        selected = window.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=False,
            file_types=file_types,
        )
        if not selected:
            return None
        return str(Path(selected[0]).resolve())

    def pick_folder(self) -> str | None:
        window = self._window()
        if window is None:
            return None
        selected = window.create_file_dialog(webview.FOLDER_DIALOG)
        if not selected:
            return None
        return str(Path(selected[0]).resolve())
