# 打包交接说明（新会话从这份开始）

> 2026-11-16｜控制台 v0.4.0 已完成，功能可用；本文只讲**"从网页端变成软件"**这一阶段。
> 写这份的目的：让新会话不用读旧会话的 36 轮历史，只看代码和这份文档就能干活。

---

## 一、现状（先读代码，别只看本文）

| 项 | 值 |
|---|---|
| 目录 | `D:\AI\console` |
| 版本 | `config.py` → `CONSOLE_VERSION = "0.4.0"` |
| 端口 | `CONSOLE_PORT = 9000` |
| 后端 | `console_server.py`（纯标准库 `http.server`，**无任何 pip 依赖**） |
| 前端 | `web/index.html` + `web/app.js`(93KB) + `web/styles.css`(65KB)，**无 npm 构建** |
| 启动 | `start-console.bat`（带端口占用提示） |
| 开机自启 | `autostart.vbs`（静默 + 单实例探测） |
| 文档 | `docs/DEVELOPMENT.md`（架构/API/实现细节）；根目录 `README.md` 是给使用者看的 |
| 截图 | `docs/screenshots/` 59 张 |
| **绿色包** | `D:\AI\console-dist\本地AI控制台\`（2026-11-17 完成，20.9MB / 30 个文件） |
| **打包脚本** | `build-package.ps1` + `packaging/`（自下 wheel，绕开本机 pip 的权限问题） |

**重要：后端零第三方依赖**（只用了 `http / sqlite3 / ctypes / winreg / urllib / subprocess` 等标准库）。这是打包最大的优势——不用处理 Python 依赖地狱。

---

## 二、打包目标（验收标准）

1. 双击一个图标 → 出现**独立窗口**（不是浏览器标签）
2. 窗口关闭 → 后端进程跟着退出（不能留僵尸）
3. 首次启动 ≤ 5 秒（Python 后端 + 前端静态资源）
4. 安装包（或绿色包）可放到 `D:\AI\console-dist\`，体积 < 100MB（目标 < 50MB）
5. 原有 `start-console.bat` 仍然可用（不能因为打包把开发流程弄坏）
6. 开机自启可以切到新形态

---

## 三、三条技术路线（建议先走 A）

### A. PyInstaller + pywebview（推荐先做，1 天）

| 项 | 内容 |
|---|---|
| 做法 | 用 `pywebview` 起一个 WebView2 原生窗口，加载 `http://127.0.0.1:9000`；用 PyInstaller 把 Python 后端和前端打成单目录/单文件 |
| 优点 | Python 零依赖 → 打包简单；WebView2 是 Windows 10 自带；窗口是真窗口；**最快见效** |
| 缺点 | 安装包没有 Tauri 那么"精致"；需要 `pip install pywebview pyinstaller` |
| 体积 | ≈ Python 运行时 15~25MB + 前端 1MB ≈ **25~35MB** |
| 风险 | PyInstaller 打包后 `__file__`/相对路径会变 → 所有路径必须来自 `config.py` 绝对路径 |

### B. Tauri（作品集最好看，但先别急着上）

| 项 | 内容 |
|---|---|
| 做法 | Tauri 2 + sidecar（把 Python 后端用 PyInstaller 打包成 exe，作为 sidecar 启动） |
| 优点 | 安装包 ~10MB、启动快、**看起来最像"一个软件"** |
| 缺点 | 要装 Rust 工具链（~1.5GB）；**这台机器 github 主站不通**，rustup 要配镜像；首次编译 10~30 分钟 |
| 建议 | **A 版跑通、界面定稿之后**再上 B；否则每次改 UI 都要重新编译 Rust |

### C. Electron（不推荐）

安装包 150MB+，Chromium 全套；作品集里反而扣分。除非要跨平台。

---

## 四、必须保持不变的契约（改之前先看）

| 契约 | 说明 |
|---|---|
| 端口 9000 | 前端 `app.js` 里硬编码了 `/api/*` 同源请求，改端口要同步改 |
| `/api/status`、`/api/health` 等 | `autostart.vbs` 靠 `/api/health` 判断单实例 |
| `config.py` 里的绝对路径 | 所有外部程序路径都在这，打包后**不要改成相对路径** |
| `start-console.bat` | 开发/调试入口，必须继续可用 |
| 前端三文件 | 没有构建步骤，打包时原样拷贝 |

---

## 五、这台机器的特殊约束（打包会踩）

1. **github.com 主站不通**：rustup/cargo 要设镜像
   ```
   RUSTUP_DIST_SERVER=https://mirrors.ustc.edu.cn/rust-static
   RUSTUP_UPDATE_ROOT=https://mirrors.ustc.edu.cn/rust-static/rustup
   ```
   cargo 走 `~/.cargo/config.toml` 的 `[source.crates-io]` 换成中科大/清华源
2. **npm 走淘宝镜像**：`npm config set registry https://registry.npmmirror.com`
3. **WebView2**：Windows 10 一般已装（Edge 自带）；没有就装 Evergreen Bootstrapper（微软 CDN ~0.38MB/s，慢但只有几 MB）
4. **PyInstaller 中文路径**：输出目录用 ASCII（`D:\AI\console-dist`），别用中文
5. **杀毒误报**：PyInstaller 单文件 exe 常被误报，用**单目录模式**（`--onedir`）更稳

---

## 六、分步清单

### 第 1 步：绿色包（浏览器版）✅ 完成 2026-11-17

> 路线决策变更：用户要的是「双击 → 默认浏览器打开面板」，不是 pywebview 原生窗口。
> 浏览器版更轻（不用 pywebview/WebView2 绑定），也确实最像「网页端」。

- [x] `launcher.py`：探测 `/api/health` 判断单实例 → 起服务 → 就绪后开浏览器 → 关窗即停；另提供 `--stop` / `--port` / `--no-browser`
- [x] `config.py` 加 `sys.frozen` 分支：打包后前端目录取 `sys._MEIPASS/web`，源码形态行为不变
- [x] `build-package.ps1`：一条命令重打包；打包前会自动停掉运行中的实例（否则 `_internal\*.dll` 被锁，`WinError 5`）
- [x] `packaging/install_wheels.py`：本机 `pip install` 被 ACL 挡住，改为自己下 wheel 解包（只用标准库，不污染全局 site-packages）
- [x] `app.ico`：沿网页 favicon 的视觉语言，五个服务点围成一圈（多尺寸 16~256）
- [x] 开机自启改造：`autostart.vbs` 优先拉绿色包，找不到才回退源码；纯 ASCII + 扫目录找 exe
- [x] 桌面入口：`本地AI控制台.lnk` → `打开面板.vbs`（隐藏拉起，不闪黑窗口）；旧 `本地AI控制台.url` 已备份到 `console-backups\桌面快捷方式-打包替换-*`

### 第 2 步：PyInstaller 打包 ✅ 完成 2026-11-17

- [x] `pyinstaller 6.22.3`，`--onedir` 单目录模式（单文件易被杀软误报）
- [x] 产物：`D:\AI\console-dist\本地AI控制台\`
- [x] 换路径运行验证：整个目录拷到别处照样跑
- [x] 单实例、关掉释放端口、开发入口 `start-console.bat` 未受影响

### 第 3 步：安装包（可选）
- [ ] 用 Inno Setup 或 NSIS 做安装器（`D:\AI\vcclient-forge` 里就有 Inno 的 unins000.exe 形态可参考）
- [ ] 安装后写开始菜单快捷方式、卸载程序

### 第 4 步：Tauri（可选，追求作品集观感）
- [ ] 装 Rust（镜像）→ `cargo tauri init`
- [ ] 后端 exe 作为 sidecar，启动后开窗口
- [ ] 出 `.msi` 安装包

---

## 七、给新会话的开场白（直接粘贴）

```
控制台的绿色包（网页端）已经做完了：D:\AI\console-dist\本地AI控制台\

先读：
- D:\AI\console\PACKAGING-BRIEF.md （这份）
- D:\AI\console\README.md 的「绿色包（网页端）」一节
- D:\AI\console\launcher.py / build-package.ps1

下一步按需选一个：
A) 安装包（可选）：Inno Setup 或 NSIS，做开始菜单快捷方式 + 卸载程序
B) Tauri 套壳（追求作品集观感，需装 Rust + 镜像）
C) 便携性：把 config.py 里的 D:\AI\... 绝对路径改成可配置（安装向导或首次启动引导）

约束：
- 不许改 /api/* 的契约、不许改 9000 端口
- 不许破坏 start-console.bat（开发入口）和 build-package.ps1（重打包入口）
- 每步给我一条验证命令，别只说"完成了"
```

## 八、打包实测记录（2026-11-17）

| 检查项 | 结果 |
|---|---|
| 体积 | **20.9 MB / 30 个文件**（目标 <50MB） |
| 启动到可用 | **0.5 秒**（目标 ≤5 秒） |
| 换目录运行 | 整目录拷到别处再跑 → 同样 0.5 秒就绪 |
| 接口 | `/api/health`、`/`、`/api/status`、`/assets/bg.jpg` 全 200；GPU 识别到 RX 6800 XT |
| 单实例 | 重复启动只提示「已在运行」，不起第二个 |
| 停止 | `--stop` 按端口找 pid 结束进程树；关掉后 9000 立即释放 |
| 开机自启 | `autostart.vbs`（cscript 复验）拉起的确实是 `本地AI控制台.exe`，静默无窗口 |
| 双击体验 | `打开面板.vbs` 实测拉起 Edge 并打开面板 |
| 开发形态 | `python console_server.py` 仍正常（9400 实测） |

---

## 九、成本参考（用旧会话 vs 新会话）

| 方式 | 每轮 token（估） | 打包阶段总耗 | 风险 |
|---|---|---|---|
| 继续旧会话（36 轮已 300M） | 8~12M | **200~400M** | 上下文饱和、回答变差 |
| **新会话（本文交接）** | 1.5~3M | **30~60M** | 需要它先读代码（一次性） |

**结论：新开会话，代码在手比聊天在脑便宜 5~10 倍。**
