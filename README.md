# Sakura VoicePrep

**Anime TTS dataset preparation for GPT-SoVITS / Style-Bert-VITS2.**  
Cut target-character voice from anime/video subtitles, cluster the same character across episodes, run target-only ASR and QC, then export training manifests.

本地优先的 **GPT TTS 预处理流程**工具。  
从用户自己的视频片源出发，完成导入、抽音、人声分离、字幕切句、跨集声纹聚类、目标角色 ASR、QC 和 GPT-SoVITS / Style-Bert-VITS2 导出。

关键词：`GPT-SoVITS` · `Style-Bert-VITS2` · `anime TTS` · `voice dataset` · `speaker embedding` · `subtitle cutting` · `faster-whisper` · `cross-episode speaker clustering`

## 路线优先级

**第一优先：GPT-SoVITS。**  
默认导出以 GPT-SoVITS 的 `dataset.list` 为主，训练文档和默认参数优先按 GPT-SoVITS 考虑。

**第二优先：Style-Bert-VITS2。**  
继续保留 `esd.list` 兼容输出，但不是主要优化目标。

## 项目目的

本项目聚焦于动漫角色在 TTS 前期流程中的**素材抽取环节**：

把动画视频中目标角色的语音定位、人声分离、字幕对齐、切句、声纹筛选和文本整理，串成一条本地化、可检查的处理路径，减少手工剪辑和反复整理，让素材更快、更稳定地用于 GPT-SoVITS / Style-Bert-VITS2 等 TTS 训练。

> 一句话：把“从动漫视频中抽取目标角色语音并整理成 TTS 训练数据”这条路径做得更短、更清晰、更可复用。

它不是 TTS 训练器；它负责把原始视频整理成 GPT TTS 可直接使用的训练数据。

> 工具不附带动漫片源、模型权重或角色资产，也不提供下载器/DRM 绕过。

![主界面](docs/screenshots/main.png)

## 这个工具是做什么的

适合这样的人：

- 有自己合法持有的动画、视频或录音素材
- 想为 GPT-SoVITS、Style-Bert-VITS2 等 TTS 项目准备训练数据
- 需要从长视频里按字幕切出目标角色的干净语音，并配上日文文本
- 希望全程本地处理，不想把片源上传到在线服务

它把过程拆成 8 个可检查的步骤：

```text
项目 → 导入 → 抽音/分离 → 字幕切句
→ 声纹/目标角色 → 目标 ASR → QC → 导出
```

最终输出的是**训练数据**，不是模型本身：

- 切好的 wav
- `dataset.list`（GPT-SoVITS）
- `esd.list`（SBV2）
- `dataset.jsonl`
- review / rejected 清单

## 这个工具不是什么

- **不训练模型**：不包含 GPT-SoVITS/SBV2 训练器
- **不提供动漫下载**：没有爬虫、录屏、BT、网盘解析
- **不绕过 DRM**：不处理加密流
- **不附带人物模型或声音模型**：模型由用户自行下载/选择
- **不是在线服务**：片源和中间数据默认只在本机
- **不授予片源版权**：用户必须自己拥有素材的使用权

## GPT TTS 预处理流程

本项目覆盖从视频到 GPT TTS 训练数据的完整预处理链路：

```text
视频 + 字幕
  ↓
抽音 / 人声分离
  ↓
按字幕切句
  ↓
声纹聚类 / 目标角色
  ↓
目标角色 ASR
  ↓
QC
  ↓
GPT-SoVITS / SBV2 数据集
```

训练本身不在这里做；训练器和最终模型由用户自行选择。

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

从 [Releases](https://github.com/altria855-code/sakura-voiceprep/releases/latest) 下载：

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

如果不想分组件下载，可使用完整自带环境版：

- 运行时 + Python/torch/CUDA/FFmpeg/ML 依赖：约 **7.9 GB**
- 模型仍需单独选择或下载

本地另有一个完整文件夹版本（运行时 + 模型 + 示例项目）约 **13 GB**，不通过 GitHub 分发，避免超过 Release 单文件限制。

## 运行要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10/11 64-bit |
| UI 渲染 | WebView2 Runtime（Win11 通常自带） |
| GPU | 推荐 NVIDIA CUDA GPU；CPU 可运行但很慢 |
| 最小安装 | 约 110 MB |
| 完整环境（不含模型） | 约 7.9 GB |
| 本地完整文件夹（含模型/示例项目） | 约 13 GB |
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

## 导出后哪些东西用于 TTS 训练

以单集导出为例：

```text
exports/<project>/<speaker>/<episode>/
├─ wavs/
├─ dataset.list
├─ esd.list
├─ dataset.jsonl
├─ review.list
├─ rejected.list
└─ manifest.json
```

| 文件/目录 | 是否用于训练 | 用途 |
|---|---|---|
| `wavs/` | **需要** | 实际音频片段 |
| `dataset.list` | **GPT-SoVITS 需要** | `路径|角色|ja|文本` |
| `esd.list` | **Style-Bert-VITS2 需要** | `路径|角色|JP|文本` |
| `dataset.jsonl` | 可选 | 给自定义脚本、审计或二次处理 |
| `review.list` | **不直接用于训练** | uncertain 片段，供人工复核 |
| `rejected.list` | **不直接用于训练** | 被 QC 拒绝的片段 |
| `manifest.json` | 不用于训练 | 导出元数据 |

### GPT-SoVITS

训练只需：

- `wavs/`
- `dataset.list`

把 `dataset.list` 作为训练标注列表，交给 GPT-SoVITS 的预处理/训练流程。  
本项目不包含 GPT-SoVITS 训练器，训练本身需要在 GPT-SoVITS 项目里完成。

### Style-Bert-VITS2

训练只需：

- `wavs/`
- `esd.list`

`esd.list` 已使用 SBV2 的 `JP` 语言标记。

### 音频格式注意

- 当前导出的 wav 保持抽音时的格式，通常是 **44.1kHz / 立体声**
- 训练器预处理通常会重采样；如果你的训练器要求 mono/32kHz，请先统一转换
- `dataset.list` / `esd.list` 当前保存的是**绝对路径**
- 如果移动了导出文件夹，需要同步更新 list 里的路径，或在训练器里重新生成

### 不要直接混入训练集

`review.list` 和 `rejected.list` 不是训练数据。  
先把 `review.list` 里的 uncertain 片段人工听审、修改文本或删除，再重新运行 QC/导出。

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

## 相关推荐：Sakura 桌宠

推荐另一个独立的 Sakura 项目：

**[Sakura Desktop Pet / Sakura 桌宠](https://github.com/Rvosy/Sakura)**

它是一个开源的 AI 桌面宠物 / 桌宠 Agent 框架，不是 TTS 工具。

### 功能

- 将自定义角色做成桌面宠物
- 支持 `.char` 角色包
- 角色工坊：人设、形态、立绘、表情标签、语音资源、配色
- 屏幕感知：定期截屏，交给支持图片的模型判断，根据当前场景主动搭话
- 可选插件：语音、长期记忆、浏览器操作等
- 可以制作、导入和分享角色包

### 平台与版本

- 支持 Windows / macOS / Linux
- 使用 Python
- 最新版：**v1.4.0**
- Windows 安装包：
  - `Sakura-1.4.0-windows-x64-setup.exe` 约 62.6 MB
  - 便携版约 96.4 MB

### 使用要求

- 一个角色包
- 支持图片的模型服务
- API 地址、API Key、模型名称
- 模型服务可能收费，请查看服务商计费说明

### 隐私注意

开启屏幕感知后，程序会定期截屏，并把截图发送给你配置的模型服务。  
使用前请确认模型服务商的隐私政策，并注意系统截图权限。

### 许可与关系

- Sakura 桌宠使用 **MIT License**
- 本项目（Sakura VoicePrep）与 Sakura 桌宠是**两个独立软件**，代码和用途不同
- 本项目负责 GPT TTS 数据预处理；Sakura 桌宠负责角色呈现、屏幕感知和 AI 交互

- 仓库：https://github.com/Rvosy/Sakura
- 安装教程：https://github.com/Rvosy/Sakura/blob/main/docs/guide/setup.md
- 最新版：https://github.com/Rvosy/Sakura/releases/tag/v1.4.0

## 许可证

### 本项目原创代码

本项目原创代码使用 **MIT License**，见 [`LICENSE`](LICENSE)。

MIT 允许：

- 使用
- 复制
- 修改
- 合并
- 发布
- 再许可
- 销售

条件：

- 保留版权声明和 MIT 许可证文本
- 软件按“原样”提供，不附带担保

MIT **不覆盖**：

- 第三方代码和运行时
- FFmpeg 构建物
- 模型权重
- 动漫片源、角色立绘、角色语音
- 用户导出的数据集内容

### 第三方组件

仓库和运行时使用/依赖的第三方组件遵循各自许可证，主要包括：

| 组件 | 许可证/说明 |
|---|---|
| Python | PSF License |
| FastAPI / Starlette / Uvicorn | MIT / BSD |
| pywebview | BSD |
| PyTorch / torchaudio | BSD-3-Clause；CUDA 运行时另受 NVIDIA 条款约束 |
| faster-whisper / CTranslate2 | MIT / Apache 等，以上游为准 |
| SpeechBrain | Apache-2.0 |
| librosa / soundfile / scikit-learn / NumPy | ISC / BSD 系列 |
| FFmpeg | LGPL 或 GPL，取决于具体构建；再分发时必须遵守对应构建的许可证和源码提供义务 |
| UVR5 / BS-RoFormer 代码 | 遵循上游仓库许可证，不能简单按本项目 MIT 重新许可 |
| anime_speaker_embedding | MIT（以包元数据/上游仓库为准） |

详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。  
如果要把本项目用于商业分发，请先逐项核对第三方许可证，尤其是 FFmpeg 和 CUDA。

### 模型权重

模型不随仓库/安装包分发。下载或使用前，请查看对应模型卡和许可证：

- BS-RoFormer：`licyk/rvc-model`
- 动漫声纹：`litagin/anime_speaker_embedding_ecapa_tdnn_groupnorm`
- ASR：`Systran/faster-whisper-large-v3`

模型许可证可能与本项目 MIT 不同；MIT 不会自动适用于模型权重。

### 片源和用户数据

本项目不授予任何动漫、影视、角色或声音的权利。  
用户需要自行确认片源、字幕、角色声音和导出数据集的合法使用范围。
