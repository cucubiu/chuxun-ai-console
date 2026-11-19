# 初寻AI控制

把本机的 Ollama、ComfyUI、AstrBot 收进一个面板：看谁在线、谁在吃显存、点一下就能加载/卸载，聊天、生图、机器人也都在同一个网页里。

> 个人独立开发的小工具，**只做「壳」**：不打包模型、不打包 ComfyUI，也不替你安装任何服务——只负责发现它们、连接它们、管理它们。所以 A 卡 / N 卡、有没有独立显卡都能用，各跑各的环境。

![总览](docs/screenshots/01-overview-light.png)

---

## 能做什么

- **服务面板**：并发探活 5 个本地服务（以端口为准），显存/内存按进程归因
- **生图**：ComfyUI 通用 SDXL 工作流，checkpoint 下拉现问现选，画廊、下载、删除（走回收站）
- **聊天**：本地模型流式对话，支持附件、拖拽、Markdown
- **QQ 机器人**：AstrBot 的模型切换 / 预热 / 清记忆 / 日志 / 离线
- **云端模型**：接任意 OpenAI 兼容接口（DeepSeek / 通义 / OpenAI / 本地 llama.cpp），聊天和机器人都能用
- **绿色包**：不需要安装 Python，解压即用；也可以装成带窗口的桌面程序

## 两种装法

| 方式 | 适合 | 说明 |
|---|---|---|
| 绿色版 zip | 想解压就用、随时删 | 解压 → 双击 `打开面板.vbs` → 浏览器打开 |
| 安装包（NSIS） | 想要"像个软件" | 双击安装 → 开始菜单/桌面图标 → 独立窗口 |

两者都是同一个后端，配置互通（存在 `%APPDATA%\初寻AI控制\`）。

### 首次运行须知（重要）

- 本项目**没有购买商业代码签名证书**，Windows SmartScreen 可能提示"未知发布者"：
  点 **更多信息 → 仍要运行** 即可。
- 杀毒软件（Defender / 360）可能对未签名的 exe 误报，请**加入白名单**。
- 程序不联网上传任何东西；所有接口都只监听 `127.0.0.1`。

## 快速开始

1. 先装你需要的服务（都装好后再打开本程序）：
   - **Ollama**（跑本地模型）：<https://ollama.com/download/windows>，装完拉一个对话模型，例如 `ollama pull qwen2.5:7b`
   - **ComfyUI**（要生图才需要）：<https://www.comfy.org/download>
   - **AstrBot**（要 QQ 机器人才需要）：<https://github.com/AstrBotDevs/AstrBot>
2. 打开程序，首次会弹**环境检测/引导**：缺什么、去哪下、填哪个路径，都写在里面
3. 只想用云端模型？在引导页的「云端模型」里填 Base URL / API Key / 模型名，点「测试连接」→「保存」，**不装 Ollama 也能用**

![生图](docs/screenshots/04-stage-comfy.png)

## 云端模型能用在哪儿

| 卡片 | 支持云端 |
|---|---|
| 聊天 | ✅ 右上角「☁ 云端」 |
| QQ 机器人（AstrBot） | ✅ 一键切到云端，切过去后不占本机显存 |
| 生图 / 变声 | ❌ 需要本地算力 |

> API Key 以明文保存在 `%APPDATA%\初寻AI控制\cloud.json`（接口返回时会打码，文件本身不加密），请自行注意。

## 配置在哪

- 配置文件：`%APPDATA%\初寻AI控制\settings.json`（第一次保存后生成）
- 云端 provider：同目录下 `cloud.json`
- 也支持便携用法：把 `settings.json` 放在程序旁边就会优先用它

## 已知限制

- 生图只内置两套节点图（Z-Image Turbo / SDXL）；想用自己搭的工作流，请在面板里切「原生界面」到 ComfyUI
- ComfyUI 若按日期分子目录输出（`output/2026-01-01/`），画廊需要把路径指到具体子目录
- 无数字签名；不做自动更新
- 显存读数基于 DXGI + PDH，核显/无独显机器可能显示 0

## 开发者

| 文档 | 内容 |
|---|---|
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | 架构、接口、实现细节、踩坑记录 |
| [PACKAGING-BRIEF.md](PACKAGING-BRIEF.md) | 打包成绿色包/安装包的步骤 |
| [tauri/README.md](tauri/README.md) | Tauri 外壳怎么构建，以及三个必须知道的坑 |

重打包：

```powershell
# 绿色版（不需要 Python 运行时）
powershell -ExecutionPolicy Bypass -File .\build-package.ps1 -Profile portable -OutDir D:\AI\console-dist-public -Zip
# 自用版（带 9B/4B 预设）
powershell -ExecutionPolicy Bypass -File .\build-package.ps1 -Profile self
```

## 许可

**个人非商业使用许可**，详见 [LICENSE](LICENSE)。

简单说：个人学习/研究随便用、可以改；**禁止商业使用、禁止打包转售、禁止去掉署名**。
这个项目不是开源项目（不满足 OSI 定义），如果你要商用请先联系作者。

## 出处

本项目由 **初寻（chuxun）** 独立开发，AI 协作实现。
如果你在别处看到它，来源应该是这个仓库；未经授权去掉署名或换名发布都不允许。
