# Sakura Dataset Desktop

正式桌面程序：① 项目 → ② 导入 → ③ 抽音/分离 → ④ 字幕/切句 → ⑤ 声纹/目标 → ⑥ 目标 ASR → ⑦ QC → ⑧ 复核/导出。

技术栈：

- pywebview + WebView2
- FastAPI + uvicorn（仅监听 127.0.0.1）
- React + TypeScript + Vite
- 业务逻辑复用 `../code/pipeline`

## 开发

后端（隔离 venv）：

```bash
cd D:/work/biggest/desktop/backend
.venv/Scripts/python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765
```

前端：

```bash
cd D:/work/biggest/desktop/frontend
npm run dev
```

然后打开 `http://127.0.0.1:5173/`。开发时 Vite 代理 `/api` 到 8765。

## 构建桌面版

```bash
cd D:/work/biggest/desktop/frontend
npm run build
cd ../backend
.venv/Scripts/python.exe server.py
```

`server.py` 会启动本地 API、加载 `frontend/dist`，打开 pywebview 原生窗口。

## 数据目录

默认：

```text
%LOCALAPPDATA%\SakuraDataset\
├─ projects\
├─ models\
├─ logs\
└─ config.json
```

可用 `SAKURA_DATA_ROOT` 覆盖。

## 测试

```bash
cd D:/work/biggest/desktop
.venv/Scripts/python.exe -m unittest discover -s backend/tests -p "test_*.py" -v
```

现有测试：后端 API/任务 + 原有 pipeline 29 个。

## GitHub 最小安装器

```text
desktop\dist\SakuraDatasetSetup.exe
```

- 约 47MB，安装后约 110MB
- 自带精简 Python 核心 + 程序本体 + pip
- 带 Sakura 图标（Setup/EXE/窗口/favicon）
- **不含** ffmpeg、torch/ML 依赖、模型权重
- 设置页有“运行组件”：下载 FFmpeg、安装 PyTorch/ML 依赖
- 最小版 ①-④ 需要先下载 FFmpeg；⑤-⑧ 需要安装 ML 依赖

构建：

```bash
cd D:/work/biggest/desktop
python packaging/build_minimal.py
cp dist/SakuraDatasetMin.payload.zip dist/payload.zip
python -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name SakuraDatasetSetup \
  --add-data "D:/work/biggest/desktop/dist/payload.zip;." \
  packaging/setup_app.py
```

## 完整便携版 / 安装

已生成：

```text
D:\work\biggest\desktop\dist\SakuraDataset\
```

- 双击 `SakuraDataset.exe`：便携运行
- 运行 `install.bat`：安装到 `%LOCALAPPDATA%\Programs\SakuraDataset`
  - 创建桌面/开始菜单快捷方式
  - 带卸载入口
  - 不删除项目数据
- 运行 `uninstall.bat`：删除程序目录和快捷方式，项目数据保留

体积约 7.9GB，自带 Python 3.9 + torch/CUDA + ffmpeg + 前端；模型权重不打包。

默认数据目录：

```text
%LOCALAPPDATA%\SakuraDataset
```

要测试已有第 06 集项目，可用环境变量：

```text
SAKURA_DATA_ROOT=D:\work\biggest
```

## 当前边界

- ①-⑧ 已接；⑤-⑧ 目前按单集操作，项目级跨集聚合、ASR 删除后的 ⑤ 列表同步、QC 阈值 UI 仍在补。
- ⑧ 已支持按集导出与合并到角色文件夹导出。
- ⑤ 支持单条样本从簇/目标列表排除，不物理删音频。
- 模型权重不打包；分离/声纹/ASR 模型缺失时在设置里选择本地路径。
- 自动下载管理器、独立 worker、安装器下一版再做。
