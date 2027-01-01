# 映湾 · 本地视频工作台

映湾（video_space）是一个面向 Apple 芯片 Mac 的本地视频工作台：在浏览器中完成「绘制首帧 → 图生视频 / 文生视频」，由本机 ComfyUI（LTX-Video）、MLX-Video（Wan 2.2）与 MFLUX（Z-Image Turbo）引擎生成短片，并在「任务与作品」中预览和下载。所有计算与数据均在本地完成。

## 怎么启动

1. **准备环境**：macOS（Apple 芯片）、Node.js、Python 3.12、FFmpeg，以及本机可用的 ComfyUI。
2. **安装引擎**：首次使用双击「安装引擎.command」（或运行 `./安装引擎.command`）。脚本会创建 `.venv` 与 `.wan` 两个 Python 虚拟环境并安装 MFLUX 与 MLX-Video 依赖；网络中断后重跑可复用缓存。
3. **准备模型权重**：双击「准备Wan.command」（或运行 `./bin/download-models.sh`）。脚本从 ModelScope 下载 Wan 与 Z-Image 官方原始权重并在本机量化为 4 bit，产物写入 `models/`。中途退出时重跑同一命令即可续传、续转。
4. **启动工作台**：双击「启动工作台.command」，脚本会启动后台服务并用默认浏览器打开工作台页面；也可以先运行 `./bin/start.sh`，再手动打开页面提示的本地地址。

常用管理命令（在项目根目录执行）：

```bash
./bin/start.sh   # 启动工作台及由其启动的 ComfyUI，已运行时不会重复创建进程
./bin/stop.sh    # 停止工作台和由它启动的 ComfyUI
./bin/reset.sh   # 重启，保留模型、配置与历史作品
```

使用提示：

- 首次启动或切换引擎后，请等待页面加载完成、引擎就绪再提交任务；停止或重启会中断正在执行的生成任务。
- 生成结果与任务记录保存在项目目录下的 `data/` 中。
- 服务仅限本机访问，请勿将工作台开放到局域网或公网。
