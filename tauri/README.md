# Tauri 外壳（可选，做成"一个软件"的样子）

浏览器绿色包已经能用了；这一层是**额外**的：把同一个后端塞进一个原生窗口，再出个安装包。

> 产物：`初寻AI控制_0.4.0_x64-setup.exe`（NSIS，约 9 MB，装完约 24 MB）
> 装到 `%LOCALAPPDATA%\初寻AI控制\`，删除即卸载。

## 它做了什么

- 启动时把 `resources/console/` 里的控制台后端（`本地AI控制台.exe`）拉起来
- 等 `127.0.0.1:9000` 就绪，再开一个原生窗口（WebView2）指向它
- **关窗口时杀掉后端进程**，不留僵尸、不占端口
- 如果 9000 已经在跑（比如用户自己开过绿色包），直接复用，不拉第二个

## 怎么构建

前置：Rust（msvc 工具链）+ MSVC Build Tools + Node；本机走 `rsproxy.cn` 镜像。

```powershell
# 1) 先出后端（会产出 D:\AI\console-dist-public\本地AI控制台\）
cd D:\AI\console
powershell -ExecutionPolicy Bypass -File .\build-package.ps1 -Profile portable -OutDir D:\AI\console-dist-public

# 2) 把后端作为资源塞进 Tauri 工程
Copy-Item "D:\AI\console-dist-public\本地AI控制台" .\tauri\src-tauri\resources\console -Recurse -Force

# 3) 构建
cd .\tauri
npm install
npx tauri build
# 产物：src-tauri\target\release\bundle\nsis\初寻AI控制_0.4.0_x64-setup.exe
```

## 三个必须知道的坑（都踩过）

1. **别让外壳把自己当成后端**
   第一版用「递归找第一个 exe」，结果找到的是外壳自己 → `shell → shell → shell`，一次弹出 231 个窗口。
   现在有三道保险：只认 `console/` 子目录、跳过自身可执行文件、用 `CHUXUN_SHELL_DEPTH` 环境变量限制层级。

2. **`resources` 不能写成 glob 映射**
   `{"resources/console/**/*": "console/"}` 会把子目录**拍平**，`_internal\python312.dll` 被摊到根目录，
   后端一启动就报 `Failed to load Python DLL`。必须用目录形式的 `"resources": ["resources"]`。

3. **别给 launcher 传 `--quiet`**
   `--quiet` 是 `console_server.py` 的参数，`launcher.py` 不认；传了会让 argparse 直接退出（exit 2），
   表现是「窗口开了但页面空白」。现在 Rust 侧只传 `--no-browser`，launcher 也兼容了 `--quiet`。

## 当前限制

- 安装包**没有数字签名**，SmartScreen/杀软可能提示；点「仍要运行」即可
- 设置文件写在安装目录的 `resources\console\settings.json`（理想位置应是 `%APPDATA%`，待改）
- 首次打开会自动弹环境引导；填完 `settings.json` 前每次都会弹
