# 本地 AI 控制台

> 把六个本地 AI 服务收进一个面板：**点卡片加载、界面就在右边展开**，中间边界可拖动；右下角卸载、左下角看占用。

## 现在能做什么

- 五张服务卡片：`Ollama :11434`、`ComfyUI :8188`、`AI 工作台 :8642`、`AstrBot :6185`、`VCClient :18888`
- **点卡片 = 加载 + 在右侧内嵌打开**：先弹「互斥窗口」勾选要卸载的服务，确定后先卸载再加载，右侧立刻出现面板（没起来就显示「正在启动」占位）
- **右上角 ↗ = 去外部窗口**：在浏览器新窗口打开服务自己的界面，不占控制台位置
- **中间边界可拖动**：左侧控制台跟着变窄，按宽度自动切成三档（完整 / 只留百分比 / 全给服务界面 + 右上角圆环）
- **右下角「卸载」**：直接释放该服务占用的显存（不弹窗）
- **左下角**：这个服务此刻占多少显存 / 内存（每 3 秒刷新）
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



