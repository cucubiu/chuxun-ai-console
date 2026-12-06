# 变更记录

本文件按 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 组织，版本号遵循语义化版本。

## [0.5.0] - 2026-12-06

> 主题：**把显存账算清楚**，并且让发布版在别人的机器上也跑得起来。

### 新增

- **自定义服务卡**：`settings.json` 里写 `services: [{name, url}]`，或点界面上的「＋ 添加服务」，
  任意本地 / 局域网服务都能变成一张卡片（自己写的 agent、LM Studio、另一台机器的 ComfyUI）。
  增删即时生效，不用重启。
- **主机可配**：除端口外，`<服务>_host` 也能在 settings.json 里覆盖（如 `ollama_host`），
  服务跑在另一台机器上时探活、界面地址、聊天、生图全都跟着走；远程服务只做"发现 + 打开 + 读取"，
  不替它拉起进程。
- **卡片按能力点**：不能"加载"的卡片（打包档的 ComfyUI/AstrBot、远程服务、自定义服务）点一下就
  直接打开界面，不再弹一个注定失败的「先卸载哪些服务」对话框。
- **显存账**：每个已加载模型显示「有多少在 GPU 上」（`100%` 全在显存 / 中间值 = 部分层被挤到 CPU / `0%` 全在内存），三色区分。
  数据来自 Ollama `/api/ps` 的 `size` 与 `size_vram` 比值，而不是猜。
- **游戏模式**（`POST /api/game-mode`）：一次卸载所有本地模型 + 关闭 ComfyUI + 卸工作台模型，实测显存 14.82 → 1.70 GiB。
- **孤立 runner 清理**：`/api/ps` 已空但 `llama-server.exe` 还活着时（实测白占 4.7 GB）自动结束。
- **验证当前模型**（`POST /api/bot/verify`）：用 AstrBot 完全相同的 provider 链路发一条极短请求，回显实际应答的模型名——配置里写的 ≠ 实际在答的，这个按钮专门用来消掉这个不确定性。
- **机器人模型多选**：点方框 = 启动、再点 = 停用（都要二次确认），支持一键启用/卸载。
- **链路第二行**：显示"显存里实际在跑的是谁"，与配置不一致时红字告警。
- **平台适配器列表**：列出 AstrBot 里配置的 QQ / Telegram / Discord 等机器人，并注明它们共用同一条 provider。
- `POST /api/ollama/warm`、`POST /api/ollama/unload`、`POST /api/services/custom`、`/api/services/custom/delete`。
- `tests/`：19 个 `unittest` 用例，覆盖探活、打包档规则、显存归因、画廊分页、自定义服务、远程能力位。

### 变更

- 画廊上限从 60 提到 2000，并支持 `offset` 分页（前端一次取 300 张）。
- Z-Image 工作流改用 `VAEDecodeTiled`（512/64），规避 ROCm 上长卷积触发的 TDR；设 `COMFY_TILED_VAE=0` 可退回整图解码。
- 默认模型预热支持 `num_ctx`，并且失败会重试一次。
- Ollama `keep_alive` 30 分钟 → 10 分钟。

### 修复

- **打包档不再写死模型名**：点 Ollama 卡片原会预热 `gemma4:long`，别人的机器上没有这个模型，必然失败。现在按 `settings.json > default_model > /api/tags 里第一个非 embedding 模型` 选择，一个都没有时给可读提示。
  聊天默认模型、反推提示词的视觉模型（原来写死 `qwen3.5:9b`，那个模型早就删了，反推一直是坏的）也一并改为动态选择。
- **settings.json 的端口真的生效了**：原来只改了卡片显示，聊天和生图仍写死 11434 / 8188。
- **首页探活 1.57 秒 → 0.18 秒**：原来每个服务都"连一下端口"判断是否在监听，Windows 上连一个关闭的端口要等 357 ms，3 个离线服务就是 1 秒多。改成一次取本机监听表（0.2 ms），端口表里没有才退回短超时连接。
- **打包档环境检测不再把自用组件算进总数**：原来 5 项里有 2 项是本项目另外两套程序，陌生人装好 Ollama 也只显示 2/5。
- `envcheck` 不再假设服务表里一定有 `comfyui`/`astrbot` 这些 key（`CONSOLE_SERVICES_JSON` 整表替换时会 KeyError）。
- 打包脚本按进程名强杀会误杀别的输出目录里正在运行的实例，改为只处理 `$OutDir` 下的进程。
- 打包脚本的 Python 解释器改为三级回落（`CONSOLE_PYTHON` → 本机固定路径 → PATH），GitHub Actions 上不再 11 秒失败。
- wheel 依赖安装按当前解释器生成标签，并在清华镜像失败时回落官方 PyPI。
- `loadable` 判定要查 `config.SERVICE_BY_KEY` 里的 `start` 定义，探活结果里没有这个字段。

## [0.4.0] - 2026-11-19

首个公开版本：五服务面板、显存/内存归因、生图、流式聊天、QQ 机器人管理、云端模型接入、绿色包与安装包。
