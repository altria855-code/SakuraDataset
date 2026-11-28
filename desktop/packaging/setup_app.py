# -*- coding: utf-8 -*-
"""Small SakuraDataset Setup.exe that contains the minimal app payload."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

APP_NAME = "SakuraDataset"


def payload_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "payload.zip"
    return Path(__file__).resolve().parents[1] / "dist" / "SakuraDatasetMin.payload.zip"


def default_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / APP_NAME


def extract_payload(target: Path) -> None:
    source = payload_path()
    if not source.is_file():
        raise FileNotFoundError(f"安装包损坏，找不到 payload：{source}")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        archive.extractall(target)


def make_shortcuts(target: Path) -> None:
    exe = target / "SakuraDataset.exe"
    if not exe.is_file():
        return
    shell_script = f'''
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$start = Join-Path $env:APPDATA "Microsoft\\Windows\\Start Menu\\Programs"
foreach ($dir in @($desktop, $start)) {{
  $link = $ws.CreateShortcut((Join-Path $dir "Sakura Dataset.lnk"))
  $link.TargetPath = "{exe}"
  $link.WorkingDirectory = "{target}"
  $link.Save()
}}
$uninstall = $ws.CreateShortcut((Join-Path $start "卸载 Sakura Dataset.lnk"))
$uninstall.TargetPath = "powershell.exe"
$uninstall.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"{target / 'uninstall.ps1'}`""
$uninstall.WorkingDirectory = "{target}"
$uninstall.Save()
'''
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", shell_script],
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.title("Sakura Dataset 安装程序")
    root.geometry("520x230")
    root.resizable(False, False)
    tk.Label(root, text="Sakura Dataset", font=("Microsoft YaHei", 18, "bold")).pack(pady=(18, 4))
    tk.Label(root, text="安装程序会复制程序本体；项目数据不会删除。", fg="#8a6073").pack()
    frame = tk.Frame(root)
    frame.pack(fill="x", padx=24, pady=16)
    path_var = tk.StringVar(value=str(default_dir()))
    tk.Entry(frame, textvariable=path_var).pack(side="left", fill="x", expand=True)

    def choose():
        selected = filedialog.askdirectory(initialdir=path_var.get(), title="选择安装目录")
        if selected:
            path_var.set(selected)

    tk.Button(frame, text="浏览", command=choose).pack(side="left", padx=(6, 0))

    def install():
        target = Path(path_var.get()).expanduser()
        try:
            if target.exists() and any(target.iterdir()):
                if not messagebox.askyesno("目录非空", "目标目录已有文件，继续覆盖程序文件？项目数据不会删除。"):
                    return
            extract_payload(target)
            make_shortcuts(target)
            messagebox.showinfo("安装完成", f"已安装到：\n{target}\n\n项目数据保留在 %LOCALAPPDATA%\\SakuraDataset")
            root.destroy()
        except Exception as error:
            messagebox.showerror("安装失败", str(error))

    tk.Button(root, text="安装", bg="#e86a9a", fg="white", font=("Microsoft YaHei", 11, "bold"), command=install).pack(ipadx=28, pady=10)
    root.mainloop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--silent", action="store_true")
    parser.add_argument("--no-shortcuts", action="store_true")
    parser.add_argument("--dir", default=str(default_dir()))
    args = parser.parse_args()
    if args.silent:
        target = Path(args.dir).expanduser().resolve()
        extract_payload(target)
        if not args.no_shortcuts:
            make_shortcuts(target)
        print(f"installed {target}")
        return 0
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
