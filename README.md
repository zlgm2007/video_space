# 映湾 · 本地视频工作台

针对这台 MacBook Pro 配置，Apple M4 Pro，24 GB 统一内存，macOS 26.2。双击「启动工作台.command」，浏览器打开 http://127.0.0.1:9077 。服务在后台运行，关闭终端窗口后仍可使用。

## 服务管理

在项目根目录执行以下命令。

```bash
./bin/start.sh   # 启动，已运行时不会重复创建进程
./bin/stop.sh    # 停止工作台和由它启动的 ComfyUI
./bin/reset.sh   # 重启，保留模型、配置与历史作品
```

停止或重启会中断正在执行的生成任务，建议先等队列完成。服务日志为 server.log 和 comfy.log，进程记录保存在 .runtime/。默认端口为 9077 和 8017。若需使用已有的 ComfyUI Desktop，先停止工作台，再运行 `COMFY_URL=http://127.0.0.1:8000 ./bin/start.sh`。重启时需传入同样的环境变量。外部 ComfyUI 由你单独管理。

## 第一条视频

1. 选择「图生视频」和 LTX-Video 2B。可先用灯塔示例，也可以从 ComfyUI 的 output 目录导入 PNG、JPEG 或 WebP。首帧会按目标尺寸居中裁剪，人物竖图应选竖向尺寸。
2. 写一个动作和一个镜头，例如“固定机位，人物缓慢转头，发丝轻轻飘动”。中文按原文传给模型，动作不理想时可试英文描述。
3. 先选 512×288 或 288×512，25 帧，生成后点「复用参数」，固定种子只改一个条件。满意后再试 49 帧。97 帧和高分辨率占用更多内存，尚未做压力测试。
4. 在「任务与作品」点预览，在播放器下方下载。data/ 保存 MP4、首帧、任务记录和 LTXV API 工作流。任务记录含提示词。原始 WebM 在 .runtime/output/video/，上传副本在 .runtime/input/。两处均为本地明文文件。

## 本机验证

| 路径 | 参数 | ComfyUI 单次执行时间 | 结果 |
| --- | --- | --- | --- |
| LTXV 图生视频 | 灯塔插画，512×288，25 帧，种子 42 | 26.73 秒 | [1.04 秒样片](data/24c527d2-8a69-4780-9433-1983bded42e8.mp4) |
| LTXV 文生视频 | 日落海浪，512×288，49 帧，种子 128 | 23.94 秒 | [2.04 秒样片](data/f0239f2c-4c2f-45a8-ab83-1dbe3d9d644b.mp4) |

两次均为 8 步、CFG 1、Euler、24 fps、单批，使用 FFmpeg 转为 H.264 MP4。时间来自 ComfyUI 执行日志，不包含页面排队和转码。只验证了以上两种组合，未实测内存峰值、人物一致性和口型。

## 引擎设计

- 轻量视频使用 ComfyUI MPS 和现有 LTXV 2B Q8、T5 XXL FP8、LTXV VAE。取自本机「LTXV_动漫图生视频_首帧驱动」的节点结构，统一了条件和编码帧率。启动器使用 ~/Documents/ComfyUI/.venv 与 ~/ComfyUI-Installs/ComfyUI/ComfyUI/main.py，单独监听 8017，只启用 GGUF 扩展。模型与插件为符号链接，勿进入链接删除原文件。也可在已有 Desktop 运行时直接用 node server.mjs 连接 8000。
- [MFLUX](https://github.com/mflux-community/mflux) 是面向 Apple 芯片的开源生成框架。工作台用它在本机绘制首帧。选择「绘制首帧」，输入静态构图，Z-Image Turbo 用 4 bit、9 步生成 PNG。预览后点「用作首帧」，再写动作。权重使用本地量化产物 `models/z-image-turbo-mflux-q4/`，由「准备Wan.command」/ `bin/download-models.sh` 从 `models/zimage-source/` 的官方原始权重生成，页面不再触发联网下载（上游参考 [mflux-community/z-image-turbo-mflux-q4](https://huggingface.co/mflux-community/z-image-turbo-mflux-q4)）。如需使用现有权重，在「绘制首帧」中选「ComfyUI · Z-Image Turbo 本地版」，调用本机 FP8、Qwen 3 4B 和 ae.safetensors。已实测生成 512×288 的灯塔首帧。
- [MLX-Video](https://github.com/Blaizzy/mlx-video) 通过 Wan 2.2 TI2V-5B 接收文字或图片。切换到 Wan 后默认 512×288、25 帧、24 步。工作台通过 bin/wan_generate.py 按原精度加载 UMT5，避免全部权重升为 FP32。4 bit 仅用于 Transformer。权重不再直接取预量化的 safetensors 文件，而是由 ModelScope 官方原始权重（`models/source/`）在本机转为 4 bit（`models/Wan2.2-TI2V-5B-MLX/`），运行前需完成下载与转换（见「交接要点」）。交接时该路径尚未经本机推理验证；截至 2027-01-01 23:02，`data/jobs.json` 已有 1 条 Wan 图生视频完成记录（512×288、49 帧、24 fps、H.264，由并行验证任务产生），正式的内存占用与可运行范围结论以该验证任务交付为准。
- Node 24 服务将任务按提交顺序串行执行，切到 MLX 前会请求独立 ComfyUI 释放缓存。其他程序仍可能占用统一内存。重启后中断任务不会自动重发，请先核对已有结果。历史索引为 data/jobs.json，适合本机单人运行。不要将端口开放到公网。

## 网络与 MFLUX 修复

项目的 bin/network.sh 检测本机 Shadowsocks 的 1086 和 1087 端口。两者可用时使用 1087 HTTP 转接访问官方 PyPI、GitHub 及 Hugging Face，本机 API 绕过代理。不会改动系统或用户的全局镜像。更改代理后执行 bin/reset.sh 让后台进程继承新设置。模型原始权重由 bin/fetch_cn.py 直连魔搭（ModelScope）并显式绕过代理，不依赖此转接；Shadowsocks 仅用于引擎安装（uv/pip/git）。

若只需要修复 MFLUX，运行 `./bin/install-mflux.sh`，无需重装 Wan。脚本检查 Python 包依赖及首帧命令，模型权重由「准备Wan.command」/ `bin/download-models.sh` 统一准备（见下节）。

## 交接要点

- 交接文档为 `save/2027-01-01-映湾工作台交接.md` 与状态快照 `save/2027-01-01-status.json`；完整只读梳理（文件职责、三条生成链路、接口、历史任务、风险）见 `save/2027-01-01-项目梳理.md`。交接时不要求重新安装已就绪的环境。
- **下载源与脚本**：当前统一由 `bin/fetch_cn.py` 从 ModelScope 直连下载两套官方原始权重，`bin/prepare_models.py` 串行调用 `bin/convert_local.py` 在本机量化转换；总入口为 `./bin/download-models.sh` 或双击「准备Wan.command」。旧版 `bin/download_models.py`（Hugging Face / HF Mirror，写入 HF 用户缓存）、`bin/wan_source.py`、`bin/zimage_source.py` 已被统一下载器取代，仍留在 `bin/` 中但不再被任何入口调用，请勿与当前流程并行运行（旧下载器与当前下载器共用 `.runtime/downloads/` 状态与锁）。
- **实际模型路径**：
  - `models/source/`：Wan 官方原始权重（`Wan2.2_VAE.pth`、`models_t5_umt5-xxl-enc-bf16.pth`、3 个 `diffusion_pytorch_model-*-of-00003.safetensors`，约 34.18 GB）
  - `models/zimage-source/`：Z-Image-Turbo 官方原始仓库（约 32.85 GB）
  - `models/Wan2.2-TI2V-5B-MLX/`：Wan 4 bit 成品，含 `config.json`、`model.safetensors`、`vae.safetensors`、`t5_encoder.safetensors`、`tokenizer.json`
  - `models/z-image-turbo-mflux-q4/`：MFLUX 4 bit 成品，含 `tokenizer/`、`text_encoder/`、`transformer/`、`vae/`
  - 不再使用 Hugging Face 用户缓存；校验清单在 `bin/manifests/{wan,zimage}-original.json`，原始分段与断点记录在 `.runtime/downloads/`。
- **状态与日志**：下载/转换进度在 `.runtime/downloads/progress.json`（约每 3 秒刷新）与 `.runtime/downloads/{wan,mflux}.ready` 标记；日志为 `.runtime/cn.log`、`.runtime/convert.log`、`.runtime/convert-{vae,t5_encoder,model,mflux}.log`。工作台 `/state` 会按 `.ready` 与实际模型文件覆盖 `verified` 字段；下载结束后 `progress.json` 不再刷新，其 `stale` 不能单独作为失败依据。
- **进程关系**：下载器与转换器是独立后台进程，关闭浏览器、`bin/stop.sh` 或重启工作台都不会停止它们；重启电脑后需复查。工作台（9077）与独立 ComfyUI（8017）由 `bin/start.sh` / `bin/stop.sh` / `bin/reset.sh` 管理，原 ComfyUI 目录 `~/Documents/ComfyUI` 中的模型与插件通过 `.runtime/models`、`.runtime/custom_nodes` 符号链接引用，不要清理链接指向的原文件。
- **已实测记录**：LTXV 图生/文生两条路径与 ComfyUI Z-Image 本地首帧见上文「本机验证」与交接手册；截至 2027-01-01 23:02，`data/jobs.json` 另有 LTXV 97 帧、MFLUX 512×288 首帧与 Wan 512×288/49 帧图生视频各 1 条完成记录（其中 MFLUX 与 Wan 两条由并行验证任务产生，原始产物在 `data/`）。
- **使用注意**：24 GB 统一内存在 Wan 路径上的峰值与交换空间增量尚待正式实测，先以 512×288、25 帧、单任务串行试跑，不要与其他模型或转换并发；LTXV 两种模式不依赖 MLX，可独立使用。服务仅限本机访问，不要把 9077/8017 暴露到局域网或公网。

## 可选安装与排障

- LTXV 两种模式不依赖 MLX。初次启动若显示连接中，请等服务加载，异常查看 comfy.log。更换 Mac 或移动目录后需核对启动脚本中的 Node、ComfyUI 路径和 FFmpeg。
- 若「运行环境」显示 MLX 引擎未安装，等现有安装进程结束后双击「安装引擎.command」。脚本使用 uv 和 Python 3.12，分别写入 .venv 与 .wan。网络中断后重跑可复用缓存。安装脚本不改 ComfyUI Python 环境。
- 运行 `./bin/download-models.sh` 或双击「准备Wan.command」会从 ModelScope 直连续传两套官方原始权重（96 MiB 分段，校验值见 `bin/manifests/{wan,zimage}-original.json`），随后由 `bin/prepare_models.py` 分进程串行调用 `bin/convert_local.py` 完成 4 bit 转换，产物放入 `models/Wan2.2-TI2V-5B-MLX/` 与 `models/z-image-turbo-mflux-q4/`。分段与校验后的源文件保存在 `models/source/`、`models/zimage-source/` 与 `.runtime/downloads/`（断点记录 `.ranges` 与 `.part` 配对，勿手工删除或伪造 `.ready` 标记）。进度写入 `.runtime/downloads/progress.json`，在工作台页面实时显示，下载与转换都就绪后进度条隐藏。若机器重启或进程退出，再次运行同一命令即可续传/续转；下载器与转换器独立于工作台，`bin/stop.sh` 不会停止它们。
- 模型体积与来源：`models/source/` + `models/zimage-source/` 原始权重合计约 67 GB（Wan 约 34.18 GB、Z-Image 约 32.85 GB）；转换后的 `models/Wan2.2-TI2V-5B-MLX/` 约 16 GB（4 bit 仅用于视频 Transformer，group size 64，T5 保留 BF16，含 `tokenizer.json`），`models/z-image-turbo-mflux-q4/` 约 5.5 GB（tokenizer、text_encoder、transformer、vae）。参考上游：[Wan 2.2 TI2V-5B 官方源](https://modelscope.cn/models/Wan-AI/Wan2.2-TI2V-5B)、[Z-Image-Turbo 官方源](https://modelscope.cn/models/Tongyi-MAI/Z-Image-Turbo)、[UMT5 分词器](https://huggingface.co/google/umt5-xxl)。当前不必再按旧流程准备 Hugging Face 缓存或预量化下载文件。
- 若要验证 Wan，先用 25 帧、小尺寸、固定种子跑一条，再上调到 49 帧。在活动监视器观察内存压力和交换空间。若压力持续变高，停止新增任务并降低尺寸。
- 当前生成无声短片。语音驱动、口型同步、分段续写、超分和补帧留待独立验证。扩展次序建议先用同一人物、同一首帧比较 Wan 与 LTXV，再决定是否接入更大模型。
