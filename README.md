# 本地 AI 控制台

> 把六个本地 AI 服务收进一个面板：**点卡片加载、界面就在右边展开**，中间边界可拖动；卡片右下角卸载，全屏时右上角看显存/内存圆环。

## 现在能做什么

- 五张服务卡片：`Ollama :11434`、`ComfyUI :8188`、`AI 工作台 :8642`、`AstrBot :6185`、`VCClient :18888`
- **点卡片 = 加载 + 在右侧内嵌打开**：先弹「互斥窗口」勾选要卸载的服务，确定后先卸载再加载，右侧立刻出现面板（没起来就显示「正在启动」占位）
- **右上角 ↗ = 去外部窗口**：在浏览器新窗口打开服务自己的界面，不占控制台位置
- **中间边界可拖动**：左侧控制台跟着变窄，按宽度自动切成三档（完整 / 只留百分比 / 全给服务界面 + 右上角圆环）
- **右下角「卸载」**：直接释放该服务占用的显存（不弹窗）
- **右上角圆环**：全屏时显示显存 / 内存占用（每 3 秒刷新，可拖动）
- 提示统一走**顶部** toast，不再沉在底部
- 三态：在线 / 无响应（端口在、接口没回）/ 离线
- 下面还有两块全局表盘：显存（DXGI + PDH）、内存（工作集），带进程图标和 AI 标记
- 亮/暗主题、`R` 刷新、`?theme=dark|light` 锁定主题


## 浅色皮肤（style/light-art-bg 分支）

- 背景：原创手绘稿 `web/assets/bg.jpg`，铺满控制台。页面往下滚时背景跟着走，滚到图片底边就停住，页面继续滚；往上翻同理（`app.js` 里的 `syncArtScroll`，用 `transform` 实现，不改页面结构）
- 面板：hero / 服务卡 / 显存内存卡 / 顶栏全部半透明白 + `backdrop-filter` 虚化，压住文字不糊
- 悬停：卡片上浮，四周随机冒彩色泡泡（每张卡 10 个起步，之后每 240ms 补 2 个；纯随机方向/大小/色相，每次悬停都不一样）
- 眼睛：hero 右下角一枚圆形透明按钮。点一下，所有卡片按**渲染高度**分组——从高到低编号，奇数组向左飞出、偶数组向右；标题和页脚淡出，眼睛变红并固定到右上角。再点一次全部复位
- 全屏分屏时的显存/内存圆环：半透明、可直接拖动，位置记在 localStorage

### 暗色版（同一套骨架）

- 背景：同一张手绘稿 **反相**（白底变黑底、黑线变白线），再压一层暗色蒙版，线稿在深色玻璃后面若隐若现
- 悬停：**不使用泡泡**，改成厚彩虹描边 + 多层彩色辉光（粉/紫/青三层 box-shadow）
- 标题与页脚同样垫深色玻璃片，避免线稿穿过文字
- 切换：右上角太阳图标；选择记在本机（`console-theme-v2`）


## 生图（P2）

ComfyUI 卡片默认打开的是控制台自己的生图面板，右上角可切「原生界面」。

- 表单：英文提示词、三种尺寸（1024² / 832×1216 / 1216×832，总像素上限 1MP）、引擎（自动 / Z-Image / SDXL）、高清修复开关、**固定种子**（留空随机，可复现）
- **反推提示词**：选一张图 → 本地缩到 1024 → `qwen3.5:9b` 视觉看图 → 英文提示词自动填回输入框（约 50 秒）
- **提交后自动**：先卸载 Ollama 模型 → 启动 ComfyUI（若没开）→ 提交工作流 → 轮询进度（ComfyUI `/queue` 报排队位置）→ 出图
- **刷新页面也能接上**：正在跑的任务通过 `/api/image/active` 重新挂到面板，进度条和秒数继续走
- **画廊**：面板底部 12 张缩略图（点哪张就把哪张设成"当前图"，删除/下载都以它为准）；「画廊」页签是瀑布流（4 列 masonry，最多 60 张），顶部工具条可进删除/下载多选模式，点图开灯箱可单张删除或放大
- **删除（进回收站）**：面板上「删除当前」删掉正在看的那张（带确认）；画廊顶部「删除」进多选模式后一次删多张；删完在**屏幕正中**提示「所删除内容已进Windows回收站」，文件可在系统回收站找回
- 引擎参数沿用工作台验证过的：Z-Image 8 步 / SDXL 24 步；高清修复做潜空间放大，上限 1536×1536（gfx1030 超了会原生崩）

接口：`POST /api/image/generate`、`GET /api/image/status?id=`、`GET /api/image/active`、`POST /api/image/describe`、`POST /api/image/free`、`POST /api/image/delete`、`POST /api/image/workflow`、`POST /api/image/zip`、`GET /api/gallery`、`GET /api/image/file?name=`

实测（RX 6800 XT）：
- Z-Image 1024²：**92~105 秒**（含模型加载）
- Z-Image 832×1216：**80 秒**
- SDXL 1024²：**53 秒**；开高清修复出 1536²：**54 秒**
- 反推提示词：**50 秒**
- 出图后显存回落到 3.5G（这版 ComfyUI 启动参数是 `--disable-smart-memory`，每次都要重新加载模型，所以每张 50~100 秒是正常预期）

注意：Z-Image 的高清修复会非常慢（工作台实测超时），所以默认关闭。

## 聊天（P3）

Ollama 卡片现在打开的是控制台自己的聊天面板，不再是"纯 API 没界面"的占位。

- 模型下拉（读 `/api/ollama/models`，默认优先 `qwen3.5:9b`）、对话气泡、Enter 发送 / Shift+Enter 换行
- **流式输出**：逐字显示 + 光标，状态栏显示秒数；回复按 Markdown 渲染（标题/列表/代码块/引用/链接）
- **附件**：输入框右侧 📎 选文件，或把文件/图片直接拖进聊天区；发送前在输入栏上方列出文件名（超长省略）和大小，可单个移除。图片走视觉模型，文本拼进上下文；最多 6 个，图片 ≤8MB、文本 ≤2MB
- **API**：`POST /api/chat/stream` 启动任务，`GET /api/chat/status?id=` 轮询增量
- **历史对话侧栏**：左侧列出所有会话（标题取第一句用户消息、显示时间），点「＋ 新增对话」开新会话；悬停会话出现 × 可删除单段对话；全部存在 localStorage
- 历史存在浏览器 localStorage，刷新不丢，「清空」带确认
- 后端 `POST /api/chat` 转发到 Ollama `/api/chat`（第一版非流式，50 秒左右；回复时状态栏显示秒数）
- 聊天前会自动让 ComfyUI 让出显存，避免 9B + 图模型撞爆 16GB
- **需要工具/审批的活还是去「AI 工作台」**：那是完整前端（20 个工具、命令审批），现在以 iframe 嵌在右侧，和聊天面板互补

实测：`qwen3.5:9b` 首次回复 **49.6 秒**（含加载模型）。

## 变声（VCClient）

- 控制台点 VCClient 会用 **`main.exe`（经典 Web 模式）** 启动：只有一个后台进程，不再弹桌面窗口；18888 的网页直接嵌在右侧。停止会结束整个进程树，停完可以马上再启动。
- 网页是 **客户端模式**：麦克风在浏览器里采集（`getUserMedia`）→ 服务端变声 → 浏览器把结果播放到「输出设备」。所以控制台给 iframe 加了 `allow="microphone"`，否则浏览器会直接拦掉采集，表现就是"点了没反应、没声音"。
- 首次点「开始」浏览器会请求麦克风权限，允许即可；输入音量条应该随说话跳动。
- **要接到游戏/Discord**：VCClient 的「输出设备」选 `CABLE Input (VB-Audio Virtual Cable)`，游戏/Discord 的麦克风选 `CABLE Output`。不要把 CABLE 设成 Windows 默认麦克风，真麦保持默认给别的软件用。
- 没声音按这个顺序查：① 输入 Level 动不动 ② 输出设备是不是 CABLE Input ③ 游戏里麦克风是不是 CABLE Output ④ 有没有别的软件独占真麦（Windows 声音设置里可关掉"允许应用程序独占控制"）。
- 全屏时右上角的显存/内存圆环会正常显示；之前是拿过渡动画中的宽度判断模式，导致全屏被误判成 full，现在用目标宽度。
- 点卡片弹出的「先卸载哪些服务？」里、以及顶部加载提示都会写**预计时间**（Ollama ~60s / ComfyUI ~90s / 工作台 ~30s / AstrBot ~30s / VCClient ~15s）。
- 启动保护会检查进程是否还活着：进程崩了不会再把「已经在启动中」卡 3 分钟，重新点就能拉起。

### 中文模型

官方模型库只有日语角色，中文建议换用中文声线训练的 RVC 模型。已经装好一个：

- **刻晴(Keqing)**：中文 CV 谢莹的声线，RVC v2.1 / 48k；上传时服务端自动把 `.pth` 转成了 ONNX（`model_dir/1/`）
- 在「模型列表」点第 2 个「刻晴(Keqing)」，音高（Pitch）往上调 **+12 半音** 左右就是男变女；觉得太尖就 +10
- 模型文件备份在 `D:\AI\vcclient-forge\incoming\Keqing_e500_s13000.pth`
- 换模型后中文发音会正常很多；耳机海绵套只影响喷麦和噪音，不影响咬字

### 语言切换

VCClient 的界面语言下拉是**整页刷新**（代码里就是 `location.reload()`），所以：

- 切语言时音频会断开，界面重载后要**重新点「开始」**
- 不要在录音/变声过程中切语言
- 切完如果麦克风没反应，刷新一次控制台里的 VCClient 页（右上「刷新」），再点开始

## 机器人（P4）

AstrBot 卡片默认打开控制台自己的「机器人」面板，把「强相关、弱绑定」这条链路直接画出来：

- **模式切换**：聊天模式 9B（32K 上下文，约 6.3G 显存）/ 游戏模式 4B（16K，约 3.4G）。点一下会：停 AstrBot → 卸 9B/4B → 改 `data/cmd_config.json` 的 `qwen-bot.model` → 用 `main.py` 重启 → 后台预热。实测 4B 生效后显存 3.4G，切回 9B 是 6.3G；重启 AstrBot 约 20~70 秒。
- **链路图**：QQ/AstrBot(6185) → Provider(`http://127.0.0.1:11434/v1`，OpenAI 兼容) → 对话模型(qwen3.5:9b-bot) + 嵌入模型(bge-m3)。
- **日志**：直接读 `AstrBot-master/data/logs/astrbot.log` 尾部，不用切到它的 WebUI。
- **预热 / 刷新 / 原生界面**：模型没进显存时可以先预热；需要完整插件管理时再切原生界面。
- **清空记忆**：停 AstrBot → 备份 `data_v4.db` → 删除 `conversations`（LLM 上下文）和 `platform_message_history`（QQ 原始消息）→ 重启。旧脚本只删 conversations，且不重启，所以机器人还能把历史读回来。
- **云端模式**：机器人面板「云端：」选一个 OpenAI 兼容 provider → 切到云端；会把 provider 写进 `cmd_config.json` 的 `provider_sources`，把 `qwen-bot` 指过去。切回 9B/4B 会恢复 `ollama-local`。
- **卸载 = 真停服务**：AstrBot 卡片的「卸载」会结束整棵进程树（约 3 个进程）并卸 9B/4B，不只是 `ollama stop`；QQ 机器人会立即停止回复。

后端接口：`GET /api/bot/info`、`GET /api/bot/logs?lines=`、`POST /api/bot/mode`、`POST /api/bot/warm`、`POST /api/bot/clear`、`POST /api/bot/cloud`。

两个改动值得记：

- AstrBot 原来的启动命令是 `switch_model.py 9b`，每次启动都会强制回 9B；现在改成直接 `main.py`，模式由面板决定。
- `cmd_config.json` 带 UTF-8 BOM，读取要用 `utf-8-sig`。

## 工作台（P5）

工作台不复刻聊天：直接嵌它自己的完整前端（会话列表、模型、上下文、工具步骤、审批弹窗都在），控制台只负责启动/预热/状态。皮肤已经换成和控制台同一套：

- 用控制台的手绘背景图 `http://127.0.0.1:9000/assets/bg.jpg`，亮色正常、暗色 `invert(1)`，和控制台主题一致
- 面板改成半透明玻璃（backdrop-filter），主色从蓝色换成控制台的青绿
- 控制台加载工作台 iframe 时带 `?theme=light|dark`；切换主题会 `postMessage` 通知，不用重载
- 工作台文件：`D:\AI\agent\web\index.html`（新增 `<style id="console-skin">` 和主题同步脚本）

下一步如果想更“全面”，可以在控制台侧加一个工作台概览（模型是否在显存、预热、最近工具调用），但目前工作台自己的头部已经显示连接、模型、上下文和每一步工具，重复做反而臃肿。

## 显存账

- 按进程归因从 PDH 的 `Dedicated Usage` 改成 `Local Usage`：前者对 dwm 这类进程会虚高（实测 dwm 报 7.3G，实际 326M），后者加起来和 DXGI 总占用对得上
- ComfyUI 的 `/free` 只卸模型，不释放进程的 CUDA/torch 上下文；实测空闲进程仍占 ~2.2G。现在「卸载」会连进程一起关，另外显存卡右上角新增「释放显存」（卸载 Ollama + 关闭 ComfyUI）
- 实测：全部卸载后 5.4G → 3.0G；其中 ComfyUI 空闲进程 141M，其余是 dwm 326M、Edge 678M、壁纸 872M、GameViewer 1G 等桌面程序

### 工作台生图

- 工作台调 ComfyUI 时不再弹黑框、不再开浏览器标签：优先 POST 控制台的 `/api/service/comfyui/load`，由控制台用隐藏进程启动；控制台不在才退回本机 `start-comfyui.bat`（`CREATE_NO_WINDOW`）
- `start-comfyui.bat` 的「已在运行 → 打开浏览器」分支已删掉
- 出图后模型如果没说话，前端会补一句「图已经生成好了，见上方」；正常情况会照旧汇报路径、尺寸、引擎和耗时
- 实测：工作台聊天 → generate_image → 210 秒出 1536² → 图片事件 + 模型回复「图片已生成完成…」

## 提示词与翻译

「必须英文」不是 ComfyUI 的限制，是控制台以前的保守校验；现在已经放开：

- 输入框 **中英文都可以**，不勾选「中转英」就按原文直接生成（SDXL 的 CLIP 对中文效果差，Z-Image 的 Qwen 文本编码器好一些，但都不如英文稳）
- 右上角「中转英：」勾选后，**只有提示词里含中文时**才先翻译成英文再生成；纯英文不额外翻译
- 下拉里列出本机 Ollama 的对话模型（已加载的排前面），选择会记住；没有模型时下拉显示「无可用模型」，勾选后会明确报错，不勾选仍可正常生成
- 翻译调用本机模型，14 秒左右；**没有 Ollama 的人只是用不了翻译，不会影响中英文直接生成**

如果以后打包成软件给没有本地模型的用户：

- 方案 A：内置一个小的离线翻译模型（OPUS-MT zh-en，约 100MB，ONNX/CPU 可跑），体积换通用性
- 方案 B：接在线翻译 API（DeepL/Google），需要网络和 key，做成可选配置
- 方案 C：保持现状（可选本地翻译 + 英文提示），最轻，但没模型的人要自己翻译

现在用的是 C 的增强版：能用就自动翻，不能用就提示，不拖累英文流程。

## 云端模型（OpenAI 兼容）

Ollama 卡片的原生聊天里点「☁ 云端」，可以加任何 OpenAI Chat Completions 兼容端点：

- DeepSeek、OpenAI、硅基流动、Moonshot、LM Studio、vLLM…
- 填 Base URL（到 `/v1`）、API Key（可空）、模型名，先「测试连接」再保存
- 保存后会出现在聊天模型下拉的「云端（OpenAI 兼容）」分组里
- 配置存 `data/cloud.json`（已 gitignore；key 本地明文，打包产品时应换系统凭据存储）
- 实测：用本机 Ollama 的 `http://127.0.0.1:11434/v1` 当测试端点，`/models`、测试连接、流式对话全部通过；真实云端还没测（这台机器没有现成 key）

**哪些服务能用：**

| 服务 | 云端 LLM |
|---|---|
| Ollama 卡片（原生聊天） | ✅ 已接入，模型下拉里直接选 |
| 翻译（生图卡片） | ✅ 已接：中→英下拉里会列出云端 provider |
| AI 工作台 | ❌ 它的 server.py 直接调 Ollama；要改工作台自己的 provider |
| AstrBot | ✅ 机器人面板「云端：」选 provider 后切到云端模式；切回 9B/4B 恢复本地源 |
| ComfyUI / VCClient | ❌ 图像/音频服务，不吃 LLM |

接口：`GET/POST /api/cloud/providers`、`POST /api/cloud/providers/delete`、`POST /api/cloud/test`、`POST /api/cloud/chat/stream`、`GET /api/cloud/chat/status?id=`。

实现只用标准库 `urllib`：控制台保持零第三方依赖，不需要 httpx/requests。
## 工作状态（没有另做一套布局）

第二套"三栏布局"评估后没有单独做——现有分屏已经能承担工作区，另起一套只会多一份维护。改成把工作状态补进分屏：

- 面板左侧新增**服务图标栏**：点图标直接切换服务，图标角上的小点是实时状态（绿/黄/红）
- 图标上**右键**：一键加载 / 卸载显存（全屏模式下不用退出也能卸）
- 顶部「全屏」：一键把左侧控制台收到 0，再点恢复（宽度记忆）
- 服务没起来时，面板里直接给「加载这个服务」按钮，起来后自动换成真实界面
- Ollama 这种没有网页界面的服务，面板里给「查看模型清单」
- 拖拽、折叠、状态点、通用 `?open=stage&key=...` 深链都保留
## 加载 / 卸载到底做了什么

显存没法统一「一键释放」，每个服务的方式不同，控制台按各自的正规接口做：

| 服务 | 加载 | 卸载 | 释放的是什么 |
|---|---|---|---|
| Ollama | 空 prompt + `keep_alive=30m` 预热 `qwen3.5:9b` | 对已加载模型发 `keep_alive=0` | 模型占的 5~7GB |
| ComfyUI | 端口没开就跑 `comfyui-user.bat`（私有 TEMP、隐藏控制台） | `POST /free {"unload_models": true}` | 模型 + 缓存 |
| AI 工作台 | 没开就 `pythonw server.py`（`WB_NO_UI=1`），已开则预热 `qwen3.5:9b` | 卸掉它用的模型 | Ollama 里那个 9B |
| AstrBot | 没开就 `switch_model.py 9b`，已开则预热 `qwen3.5:9b-bot` | 卸掉 `9b-bot` / `4b-bot` | Ollama 里那个 bot 模型 |
| VCClient | 没开就拉起 `vcclient-forge.exe` | **结束进程树**（它没有卸载接口） | 进程自己的 2~4GB |

启动进程一律用绝对路径 + **隐藏控制台**（`CREATE_NO_WINDOW`），窗口不弹、不随控制台退出；端口已经开着就绝不重复拉，冷启动中重复点也只会得到「正在启动中」。

## 分屏：左边控制台，右边服务界面

点击卡片 → 互斥窗口 → 确定后，右侧立刻展开一个 `<iframe>`，装的就是服务自己的网页（ComfyUI / 工作台 / AstrBot WebUI 都允许被嵌入，已用响应头确认没有 `X-Frame-Options`）。

中间那条竖线可以拖：

| 左侧宽度 | 显示什么 |
|---|---|
| ≥ 720px | 完整控制台（hero、卡片、表盘、进程榜） |
| 560~719px | 显存/内存并排两栏：总百分比 + 具体进程（不画进度条） |
| 200~559px | 单列：总百分比 + 具体进程，进程名过长省略号 |
| < 200px | 松手自动贴到 0：整块让给服务界面，显存/内存变右上角圆环 |

宽度记在 `localStorage`，下次打开还是你拖的位置。拖到最右会直接关掉服务面板。拖动时用 `pointer capture`，松手有缓动；聚焦边界线后方向键可微调。

箭头键（聚焦边界线后）也能左右微调，键盘党可用。

## 互斥窗口怎么做的

点任意卡片都会先弹一个 470px 的小窗口：五个服务只显示**图标 + 名字**，名字下面一个**小方框**，勾选 = 确定要卸载它（可多选，默认预勾当前占着显存的）。

点右下角「确定」后：先 `POST /api/unload {keys:[...]}` 批量卸载，再 `POST /api/service/<key>/load` 加载你点的那张卡，过程用底部 toast 逐条反馈。

## 接口

| 接口 | 说明 |
|---|---|
| `GET /api/status` | 五服务状态 + 每服务用量 + 显存 + 内存 + 阈值 |
| `GET /api/vram` / `GET /api/memory` | 单独取显存 / 内存 |
| `GET /api/ollama/models` | 已安装模型（名称 / 参数量 / 大小 / 日期） |
| `GET /api/icon?pid=1234` | 进程图标 PNG |
| `POST /api/service/<key>/load` | 加载一个服务 |
| `POST /api/service/<key>/unload` | 卸载一个服务 |
| `POST /api/unload` body `{"keys": [...]}` | 批量卸载（互斥窗口用） |
| `GET /api/health` | 控制台自检 |

## 数据是怎么来的

### 服务状态：三步探活

1. **TCP 连接**（0.45s 超时）→ 连不上 = 离线
2. **健康接口**（0.9s）→ 2xx/3xx = 在线，超时/非 2xx = 无响应
3. **明细**：Ollama `GET /api/tags` + `/api/ps`；ComfyUI `GET /system_stats`

### 每个服务的显存/内存怎么归因

- 端口 → 进程号：`GetExtendedTcpTable` 拿监听表（比 netstat 子进程稳）
- 进程显存：PDH `\GPU Process Memory(*)\Dedicated Usage`，按 pid 汇总
- 模型显存：Ollama `/api/ps` 的 `size_vram`，按 `config.py` 里各服务认领的模型名归属
- **Ollama 卡片取「进程显存」和「模型显存」的较大值**——两者说的是同一块显存，相加会翻倍
- 内存：`GetProcessMemoryInfo` 的 `WorkingSetSize`

### 显存总览

DXGI 拿卡名/总显存/LUID，PDH `\GPU Adapter Memory(*)\Dedicated Usage` 拿占用，用 LUID 对号；虚拟显示适配器（MuMu/GameViewer）克隆同一块卡，按「同型号同显存」合并。

### 图标

`SHGetFileInfoW` → `HICON` → `GetDIBits` → 手写 PNG（zlib）。没有 Pillow，全靠 ctypes + 标准库。

## 目录

```
console/
├─ console_server.py   # 探活 + API + 动作路由 + 静态托管
├─ config.py           # 端口/路径/模型归属/启动命令，全集中在这里
├─ actions.py          # 加载 / 卸载 / 启动进程 / 用量归因
├─ ports.py            # 端口→pid、进程树结束
├─ gpu.py              # 显存（DXGI + PDH）
├─ memory.py           # 物理内存 + 进程排行
├─ procs.py            # 进程列表 / 路径 / 工作集
├─ icons.py            # exe → PNG 图标
├─ start-console.bat   # 一键启动（纯 ASCII，原因见踩坑）
├─ docs/screenshots/
└─ web/                # 无构建步骤的前端
```

## 绿色包（网页端）

`D:\AI\console-dist\本地AI控制台\` 是不需要装 Python 的成品。双击桌面「本地AI控制台」→ 默认浏览器打开面板。

| 文件 | 作用 |
|---|---|
| `本地AI控制台.exe` | 入口：单实例探测 → 起服务 → 开浏览器 → 关窗即停；也支持 `--stop` / `--port` |
| `打开面板.vbs` | 桌面快捷方式指向它：隐藏拉起 exe，不闪黑窗口 |
| `停止控制台.bat` | 开机静默启动的实例没有窗口可关，用它停（内部就是 `exe --stop`） |
| `使用说明.txt` | 给使用者看的说明 |

- 打包：`powershell -ExecutionPolicy Bypass -File .\build-package.ps1`（onedir；20.9MB；启动到可用 0.5 秒）
- 开机自启：`autostart.vbs` 优先拉起绿色包，找不到才回退到源码形态；已在跑就不再拉第二个
- 打包兼容：`config.py` 在 `sys.frozen` 时把前端目录指向 `sys._MEIPASS`，源码形态行为完全不变
- 停止靠端口找 pid（`ports.owner_pid`），不按进程名猜

### 自用档 / 打包档（profile）

同一份代码、两个档，靠程序旁的 `profile.txt`（或环境变量 `CONSOLE_PROFILE`）区分，缺省 `self`：

| 档 | 用途 | 差异 |
|---|---|---|
| `self` | 自己用 | 机器人面板显示「聊天模式 9B / 游戏模式 4B」两张预设卡；路径走 `config.py` 里的 `D:\AI\...` |
| `portable` | 打包给别人 | 隐藏两张模式卡，换成「对话模型」下拉（列这条 provider 真实存在的模型）；AstrBot 目录必须写在 exe 旁的 `settings.json`，**不猜我们的路径** |

```powershell
build-package.ps1 -Profile self                            # -> D:\AI\console-dist
build-package.ps1 -Profile portable -OutDir D:\AI\console-dist-public
```

后端配套：`bot.py` 不再假设 provider 叫 `qwen-bot`，而是按 `provider_sources` 的 `type` 找对话源；模型清单从 `/v1/models` 或 `/api/tags` 现取；切模型只改 `provider.model` 然后重启 AstrBot。接口新增 `GET /api/bot/models`、`POST /api/bot/model`（支持 `dry_run`）。

### 打包版（portable）的边界

| 能力 | 自用档 | 打包版 |
|---|---|---|
| 启动本机服务（ComfyUI / AstrBot / 工作台 / VCClient） | 会拉起 | **拒绝**，只连接；`actions.py` 里挡住 |
| 机器人面板 | 9B/4B 模式卡 | 对话模型下拉（可配 `astrbot_root`） |
| 生图画廊 | `D:\AI\ComfyUI\output` | `settings.json` 的 `comfyui_output` |
| 生图 checkpoint | 自动挑 | 面板上「checkpoint」下拉（`GET /api/image/models` 现问 ComfyUI） |
| 端口 | 固定 | `ollama_port` / `comfyui_port` 同时覆盖环境检测和卡片探活 |
| 卡片 | 5 张 | 隐藏「AI 工作台 / VCClient」（别人机器上不存在） |
| 环境检测 | 不显示 | 顶部横幅：几项就绪 + 缺项怎么补 + 重新检测 |

## 验收记录（2026-11-15 实测）

| 检查项 | 结果 |
|---|---|
| 探活 | 11434 / 8188 / 8642 / 6185 在线，18888 离线（当时没开） |
| 加载 | `POST /api/service/ollama/load` → `qwen3.5:9b 已进显存（5.5G，28~31s）` |
| 卸载 | `POST .../unload` → 显存从 **8.4G 回落到 2.0G** |
| 重复计数 | 修复前 Ollama 卡显示 12,125MB（进程 6.5G + 模型 5.5G），修复后 **6.5G** |
| 互斥窗口 | 五服务图标+名字+小方框，Ollama 默认预勾，确定后先卸后载 |
| 分屏 | ComfyUI 内嵌成功（1600×950），拖动三档：完整 / 百分比 / 圆环 |
| ComfyUI 启动 | 私有 TEMP 后 **45 秒** 起来，无 PowerShell 空窗、无窗口风暴 |
| 截图 | `01-overview.png`、`04-stage-comfy.png`、`05-stage-compact.png`、`06-stage-mini.png` |

## 踩坑记录

1. **`Get-NetTCPConnection` 不可全信**：自动化环境里它可能返回空（WMI/CIM 受限），会误导成「服务全挂」。探活只用原始 socket。
2. **`start-console.bat` 里不能写中文**：混中文 + `chcp 65001` 会让 cmd 读错行偏移。启动脚本纯 ASCII。
3. **Windows 上 `SO_REUSEADDR` 允许同端口重复绑定**：老实例不退出也能「重启成功」，请求随机打到旧进程，改代码看起来不生效。已显式 `allow_reuse_address = False`，端口被占直接启动失败。
4. **同一块显存不能算两次**：Ollama 的进程显存（llama-server）和 `/api/ps` 的模型大小是同一块，取 max 而不是相加。
5. **Ollama 的模型进程叫 `llama-server.exe`**，不叫 `ollama.exe`，按名字找模型进程要带上它。
6. **虚拟显示适配器**：MuMu / GameViewer 克隆同一块 6800 XT，显存统计按「同型号同显存」合并。
7. **ComfyUI 的窗口风暴**：`comfyui-user.bat` 里有 `for /f`、`findstr`、管道，如果父进程用 `DETACHED_PROCESS` 拉起（没有控制台），每个子命令都会**自己弹一个窗口**，关一个来一个。改成 `CREATE_NO_WINDOW`（看不见的控制台）后子命令都挂在上面，界面不再被刷屏。
8. **`%TEMP%\pkgver.txt` 被锁死**：某个残留进程占着这个文件，ComfyUI 启动脚本写到这行就整批退出（`另一个程序正在使用此文件`）。给 ComfyUI 传私有的 `TEMP/TMP` 目录即可绕开，不用改它的脚本。
9. **打包后 `WEB_DIR` 会指向不存在的目录**：PyInstaller 下 `__file__` 不再指向项目目录，前端静态文件在 `sys._MEIPASS/web`。`config.py` 里加了 `sys.frozen` 分支，否则页面直接 404。
10. **`pip install` 在本机装不上 PyInstaller**：pip 的解包临时目录落进工作区后连 ACL 都读不出来（`Get-Acl` 报 unauthorized），pip 自己被 `Errno 13` 挡住。改用 `packaging/install_wheels.py` 自己下 wheel 解包，只用标准库，也不污染全局 site-packages。
11. **重新打包前必须先停掉运行中的实例**：exe 在跑时 `_internal\*.dll` 被锁，PyInstaller 清理 dist 会 `WinError 5 拒绝访问`。`build-package.ps1` 现在会先 `--stop`，停不掉再按进程名强制结束。
12. **VBScript 里 `sub` 是保留字**：拿它当变量名会让整个脚本解析失败，而 `wscript` 静默不报错——表现是「开机自启什么都没发生」。`autostart.vbs` 因此改名并用 `cscript` 复验过。
13. **AstrBot 面板不能假设 provider 叫什么**：原来写死 `id=qwen-bot` / `source=ollama-local` / `qwen3.5:9b-bot`，换台机器必然报「配置里找不到」。现在按 `provider_sources.type` 里有没有 `chat_completion` 来找对话 provider（并跳过 `embedding`），模型清单现问 `/v1/models` 或 `/api/tags`。
14. **打包档不能回退到自用的绝对路径**：`portable` 档下 `astrbot_root` 没配就直接报「还没配置 … 在 settings.json 里填」，而不是悄悄去读 `D:\AI\workspace\AstrBot-master`——否则在别人机器上会给出莫名其妙的错误。
15. **ComfyUI 的 output 目录写死会让别人的画廊永远是空的**：`imagegen.OUTPUT_DIR` 改成 `output_dir()`，优先取 `settings.json` 的 `comfyui_output`；目录穿越校验也跟着换成新目录。
16. **`ollama_models()` 查的是 `/api/ps`（已加载进显存的）**，不是 `/api/tags`（已安装的）。环境检测里拿它数模型会误报「一个模型都没有」，要直接读 `/api/tags`。
9. **冷启动重复点击**：ComfyUI 要 40~100 秒才监听端口，这期间端口是关的，重复点会拉起多个实例抢同一个端口。加了 `_STARTING` 冷却（180 秒）+ 端口检查。

## 下一步（P2）

- 生图表单（提示词 / 尺寸 / 引擎）直接调 ComfyUI
- 出图队列 + 进度条 + `output` 画廊
- 反推提示词（上传图 → describe_image → 填回表单）

## 已知边界

- 只监听 `127.0.0.1`，不给局域网看
- P1 的「加载」对 ComfyUI 只保证进程起来，具体模型的加载仍由第一次出图触发
- VCClient 没有卸载接口，卸载 = 结束进程（会中断正在用的变声）
- 受保护进程读不到名字和图标，用占位图 + pid 显示


























