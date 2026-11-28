# Sakura Dataset

本地优先的动漫 TTS 数据集制作工具。  
从用户自己的视频片源出发，完成导入、抽音、人声分离、字幕切句、跨集声纹聚类、目标角色 ASR、QC 和 GPT-SoVITS / Style-Bert-VITS2 导出。

> 工具不附带动漫片源、模型权重或角色资产，也不提供下载器/DRM 绕过。

![主界面](docs/screenshots/main.png)

## 功能

- ① 项目管理：多项目、多集、缩略图、本集媒体信息
- ② 导入片源：FFmpeg 探测、音轨/内挂字幕信息
- ③ 抽音 / 人声分离：BS-RoFormer
- ④ 字幕切句：ASS/SRT、自动 offset、片头片尾过滤
- ⑤ 跨集声纹聚类：同一角色跨集共享 `global_cluster`
- ⑥ 目标角色 ASR：只转写目标角色，可编辑/删除
- ⑦ 自动 QC：时长/能量/幻觉文本等阈值
- ⑧ 导出：
  - 按剧集单独导出
  - 多集合并到角色文件夹
  - GPT-SoVITS `dataset.list` / SBV2 `esd.list` / JSONL

## 截图

### 项目与剧集

![项目总览](docs/screenshots/main.png)

### 跨集声纹簇

同一角色在 ep06 / ep07 中进入同一个 `global_cluster`，取消勾选某集后该集音频不会进入簇。

![跨集声纹簇](docs/screenshots/stage5.png)

### 导出

只能选择 ⑤ 中勾选参与且有 QC 结果的集，导出内容严格使用 ⑤ 的目标成员。

![导出](docs/screenshots/stage8.png)

### 设置与模型下载

模型、FFmpeg 和 PyTorch/ML 依赖不随主安装包分发，在设置页按需下载；支持官方源与镜像源。

![设置](docs/screenshots/settings.png)

## 安装

### GitHub 最小安装器（推荐）

从 [Releases](https://github.com/altria855-code/SakuraDataset/releases/latest) 下载：

```text
SakuraDatasetSetup.exe
```

SHA-256：

```text
0b9653a70e51188b6ee3473e02dc19f7d437d4b55798fd5b04112d76b243b4e2
```

- 安装器大小：约 **48 MB**
- 安装后大小：约 **110 MB**
- 自带精简 Python 3.10 + pip + 程序本体
- **不含** FFmpeg、PyTorch/ML 依赖和模型权重

安装完成后启动 `SakuraDataset.exe`，会弹出首次启动提示：

1. FFmpeg
2. PyTorch / ML 依赖
3. 人声分离模型
4. 动漫声纹模型
5. ASR 模型

点“去设置页安装”，按需下载。

### 完整自带环境版

如果不想分组件下载，可使用完整便携版（约 7.9 GB，自带 Python/torch/CUDA/FFmpeg/ML 依赖，模型仍需单独选择或下载）。

## 运行要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10/11 64-bit |
| UI 渲染 | WebView2 Runtime（Win11 通常自带） |
| GPU | 推荐 NVIDIA CUDA GPU；CPU 可运行但很慢 |
| 最小安装 | 约 110 MB |
| 完整环境 | 约 7.9 GB |
| 建议可用空间 | 至少 20 GB（含模型和导出） |
| 网络 | 下载组件和模型时需要 |

### 组件体积参考

| 组件 | 约大小 |
|---|---:|
| FFmpeg | 200–400 MB |
| PyTorch / ML 依赖 | 3–6 GB |
| BS-RoFormer 分离模型 | 300–640 MB |
| 动漫声纹模型 | 83 MB |
| faster-whisper large-v3 | 3 GB |

## 使用流程

1. 新建项目
2. ② 导入第 01 集片源
3. ③ 抽音 / 分离
4. ④ 导入字幕并切句（可选填片头/片尾过滤秒数）
5. ⑤ 跑每集声纹，再点“跨集全局聚类”，把目标角色设为目标
6. ⑥ 跑项目目标 ASR，编辑/删除不需要的行
7. ⑦ 检查 QC 结果
8. ⑧ 选择剧集导出，或合并导出到角色文件夹

## 模型来源

- 人声分离：`licyk/rvc-model` 中的 BS-RoFormer ViperX-1297
- 动漫声纹：`litagin/anime_speaker_embedding_ecapa_tdnn_groupnorm`
- ASR：`Systran/faster-whisper-large-v3`

默认镜像：`https://hf-mirror.com`  
官方源不可用时，设置页提供镜像下载入口；下载是否成功取决于你的网络/代理。

模型权重不随仓库分发。请自行确认各模型的许可证和允许用途。

## 项目数据

默认：

```text
%LOCALAPPDATA%\SakuraDataset\
├─ projects\
├─ models\
├─ logs\
└─ config.json
```

删除项目时：

- 删除项目目录内的片源副本、抽音、切段、ASR、声纹、QC、项目内导出
- 外部引用的源视频不会删除
- 项目外的导出文件夹不会删除

## 从源码构建

需要 Windows、Python 3.10、Node.js、FFmpeg、NVIDIA CUDA（完整功能）。

```bash
# 前端
cd desktop/frontend
npm install
npm run build

# 后端开发
cd desktop/backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe server.py
```

构建最小安装器：

```bash
cd desktop
python packaging/build_minimal.py
```

详细的开发者说明见 [`desktop/README.md`](desktop/README.md)。

## 状态与限制

- 已在 Windows 11 + RTX 5070 Laptop 上测试
- 已用 Lucky Star ep06 + ep07 真实双集流程验证
- 最小安装器的 FFmpeg / PyTorch 数 GB 下载仍需按实际网络验证
- 仅支持 Windows
- 模型权重、网络和代理由用户自行准备

## License

本项目代码使用 MIT License；第三方组件、模型和 FFmpeg 构建物遵循各自许可证，详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
