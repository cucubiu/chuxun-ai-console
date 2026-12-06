#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 AI 控制台 · 集中配置

所有端口、路径、服务表集中在这里 —— 交接文档里踩过的坑：
打包/迁移后相对路径会失效，所以一律写绝对路径常量。

调试用：环境变量 CONSOLE_SERVICES_JSON 可以整表覆盖 SERVICES
（自动测试时把探活目标指到桩服务上，不改代码）。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# ---------------------------------------------------------------- 控制台自身
CONSOLE_HOST = "127.0.0.1"
CONSOLE_PORT = 9000
CONSOLE_NAME = "本地 AI 控制台"
CONSOLE_VERSION = "0.5.2"

# 打包（PyInstaller）后源码被打进 exe，__file__ 不再指向项目目录：
# 此时前端静态文件在 sys._MEIPASS/web（--add-data "web;web" 的落点）。
# 源码运行（python console_server.py）时行为不变，开发流程不受影响。
if getattr(sys, "frozen", False):
    CONSOLE_REPO = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    CONSOLE_REPO = Path(__file__).resolve().parent
WEB_DIR = CONSOLE_REPO / "web"

# 探活节奏：一次 /api/status 要在浏览器刷新间隔内跑完
CONNECT_TIMEOUT = 0.45   # TCP 握手
HTTP_TIMEOUT = 0.90      # 健康检查请求（服务卡住时不能拖死整页）
DETAIL_TIMEOUT = 0.90    # 明细请求（模型列表 / 显存明细）
PROBE_WORKERS = 8

# 告警线（只影响前端配色，不参与探活）
VRAM_WARN = 0.70
VRAM_DANGER = 0.88
MEM_WARN = 0.75
MEM_DANGER = 0.90

# 判定「这个进程是不是 AI 服务」的路径前缀（大小写不敏感）与进程名。
# 用途：内存榜里给它们打 AI 标记，方便一眼看出谁在吃内存。
# Ollama 装在 AppData、VCClient 的 main.exe 太通用 —— 所以路径 + 明确进程名两条都认。
AI_ROOTS = ("d:\\ai", "d:/ai")
AI_PROCESS_NAMES = frozenset({
    "ollama.exe",
    "ollama_llama_server.exe",
    "llama-server.exe",      # 这版 Ollama 的模型进程实际叫这个
    "vcclient-forge.exe",
    "comfyui.exe",
})

# ---------------------------------------------------------------- 加载 / 卸载
OLLAMA_PORT = 11434
OLLAMA_DEFAULT_MODEL = "gemma4:long"     # 点 Ollama 卡片时预热的模型（100K 上下文版）
# 2026-11-21：30m 太长——停用机器人/关掉界面后模型还会占着显存半小时。
# 改 10m：闲置十分钟自动释放；连续聊天时每次请求都会续期，不影响体验。
OLLAMA_KEEP_ALIVE = "10m"
# 工作台预加载时用的上下文：必须和工作台自己的 WB_CONTEXT 一致，
# 否则 Ollama 会先按全局默认装载、再按请求值重装一次。
# 2026-11-22 晚：工作台换成 gemma4:long（102400 上下文）。
# gemma4 用 1024 token 滑窗注意力，实测 32K=7.47 / 100K=7.60 / 131K=7.25 GiB，
# 上下文几乎不要钱。27B 反过来是线性涨（64KiB/token），100K 要 17GB 装不下。
WORKBENCH_NUM_CTX = 102400
OLLAMA_LOAD_TIMEOUT = 240               # 6.7GB 冷加载 + 编译，留足
OLLAMA_UNLOAD_TIMEOUT = 30
OLLAMA_PROCESS_NAMES = ("ollama.exe", "llama-server.exe", "ollama_llama_server.exe")

PYTHONW = r"C:\Users\chuxun\AppData\Local\Programs\Python\Python312\pythonw.exe"
ASTRBOT_ROOT = r"D:\AI\workspace\AstrBot-master"
# 经典 Web 模式：只有 main.exe 一个进程，18888 直接是可内嵌网页（桌面版会多开一个窗口）
VCCLIENT_EXE = (r"D:\AI\vcclient-forge\vcclient-win-x64-standard-v2.0.78-forge.0.2.0"
                r"\main.exe")

# ---------------------------------------------------------------- 服务表
# port      —— 唯一可靠判据（交接说明第 2 节：不要按进程名找）
# health    —— 能证明「这个端口后面是它本尊」的接口；None 表示只做 TCP 探测
# ui        —— 点卡片跳转的界面地址
# web_ui    —— 是否真有网页界面。Ollama 是纯 API，根路径只有 "Ollama is running"，
#              点进去等于走进死胡同，所以卡片改成在控制台内展示详情
# detail    —— 详情采集器名字（server.py 里注册），None 表示不需要
SERVICES: list[dict] = [
    {
        "key": "ollama",
        "name": "Ollama",
        "role": "模型底座",
        "port": 11434,
        "health": "/api/tags",
        "ui": "http://127.0.0.1:11434",
        "web_ui": False,
        "detail": "ollama",
        "accent": "#22d3ee",
        "note": "gemma4 12B / 27B / 4b / bge-m3",
        "models": [],            # 空 = 显示 Ollama 托管的全部模型
        "start": None,           # 常驻服务，不用拉进程
    },
    {
        "key": "comfyui",
        "name": "ComfyUI",
        "role": "生图",
        "port": 8188,
        "health": "/system_stats",
        "ui": "http://127.0.0.1:8188",
        "web_ui": True,
        "detail": "comfyui",
        "accent": "#a78bfa",
        "note": "Z-Image Turbo / SDXL",
        "models": [],
        "start": {"kind": "bat", "path": r"D:\AI\ComfyUI\comfyui-user.bat",
                  "cwd": r"D:\AI\ComfyUI", "wait": 5,
                  # 2026-12-02：改回 D:\AI\ComfyUI（patientx-cfz/comfyui-rocm 发行版，
                  # ComfyUI 0.45.0 + AMD 官方 ROCm 10.1 + torch 2.14，gfx1030 原生）。
                  # 实测：启动 48 秒、fp16 matmul 36.2 TFLOPS、Krea2 动漫 int8 出图正常。
                  # 机智整合包 D:\chi\AI-work 保留，但不再由控制台拉起（节点多、启动慢）。
                  "env": {"TEMP": r"D:\AI\console\logs\tmp",
                          "TMP": r"D:\AI\console\logs\tmp",
                          "HIP_VISIBLE_DEVICES": "0",
                          "MIOPEN_FIND_MODE": "FAST"},
                  "log": r"D:\AI\console\logs\comfyui.log"},
    },
    {
        "key": "workbench",
        "name": "AI 工作台",
        "role": "聊天 + 干活",
        "port": 8642,
        "health": "/api/health",
        "ui": "http://127.0.0.1:8642",
        "web_ui": True,
        "detail": None,
        "accent": "#60a5fa",
        "note": "Gemma 12B · 100K 上下文 + 20 个工具",
        # models[0] 是点卡片时预热的模型；UI 下拉仍可自由切回 9B。
        "models": ["gemma4:long", "qwen3.8-27b-heretic:iq3_xxs-vision"],
        "start": {
            "kind": "pythonw",
            "path": PYTHONW,
            "args": [r"D:\AI\agent\server.py"],
            "cwd": r"D:\AI\agent",
            # 2026-11-20 用户要求：工作台上下文提到 100k（102400）。
            # 100k 的 KV 约 3.2GB，加上 9B 权重 6.3GB ≈ 9.5GB，单开够用；
            # 与生图模型同时开会撞 16GB，控制台生图前会自动卸本地模型。
            # WB_COMPACT_AT：原来默认是上下文的 25%（32768×0.25=8192），
            # 丢一篇长文进去立刻触发压缩、把正文摘没了。改成 88%（≈90K）。
            "env": {"WB_NO_UI": "1", "WB_CONTEXT": "102400",
                    "WB_COMPACT_RATIO": "0.88"},
            "wait": 4,
        },
    },
    {
        "key": "astrbot",
        "name": "AstrBot",
        "role": "QQ 机器人",
        "port": 6185,
        "health": "/",
        "ui": "http://127.0.0.1:6185",
        "web_ui": True,
        "detail": None,
        "accent": "#f472b6",
        "note": "聊天模式 Gemma / 游戏模式 4B",
        "models": ["gemma4:long", "qwen3.5:4b-bot"],
        "start": {
            "kind": "pythonw",
            "path": ASTRBOT_ROOT + r"\.venv\Scripts\pythonw.exe",
            "args": ["main.py"],
            "cwd": ASTRBOT_ROOT,
            "wait": 4,
        },
    },
    {
        "key": "vcclient",
        "name": "VCClient",
        "role": "实时变声",
        "port": 18888,
        "health": "/",
        "ui": "http://127.0.0.1:18888",
        "web_ui": True,
        "detail": None,
        "accent": "#fbbf24",
        "note": "5 个内置日语音色",
        "models": [],
        "start": {"kind": "exe", "path": VCCLIENT_EXE,
                  "cwd": r"D:\AI\vcclient-forge\vcclient-win-x64-standard-v2.0.78-forge.0.2.0", "wait": 6},
    },
]

# ---------------------------------------------------------------- 端口 / 主机覆盖（打包档）
# 别人的 Ollama / ComfyUI 可能不在默认端口、也不在这台机器上：
# settings.json 里写 ollama_port / comfyui_port 改端口，写 ollama_host / comfyui_host 改主机。
# 两处都同时影响「环境检测」「卡片探活」「界面地址」和「控制台自己发的请求」。
# 自用档没有 settings.json，这段完全不生效。
SERVICE_HOST = "127.0.0.1"

try:
    import profile as _profile

    for _service in SERVICES:
        _custom_port = _profile.get(f"{_service['key']}_port")
        if _custom_port:
            _service["port"] = int(_custom_port)
        _custom_host = str(_profile.get(f"{_service['key']}_host") or "").strip()
        _service["host"] = _custom_host or SERVICE_HOST
        if _custom_port or _service["host"] != SERVICE_HOST:
            _service["ui"] = f"http://{_service['host']}:{_service['port']}"
except (ImportError, TypeError, ValueError):
    pass

_override = os.environ.get("CONSOLE_SERVICES_JSON")
if _override:
    try:
        SERVICES = json.loads(_override)
    except json.JSONDecodeError as exc:  # 覆盖写坏了就别让服务起不来
        raise SystemExit(f"CONSOLE_SERVICES_JSON 不是合法 JSON: {exc}") from exc

SERVICE_BY_KEY = {s["key"]: s for s in SERVICES}


# ---------------------------------------------------------------- 自定义服务
# settings.json 里可以加任意本地/局域网服务，它们会作为卡片出现：
#   "services": [{"name": "我的工作台", "type": "generic", "url": "http://127.0.0.1:8642",
#                 "start": "D:\\AI\\agent\\start.bat", "cwd": "D:\\AI\\agent"}]
#
# 只保留三个"填空"字段（依据：Homarr/Homepage 的抱怨都集中在 YAML 太长；
# 32k～38k star 的面板里，用户真正会填的就是 类型 / 启动命令 / 健康路径）：
#   type   —— 选完自动带出端口、健康路径、图标
#   start  —— 启动命令（.bat / .exe），没有它就只是一张书签，面板的"启停"护城河就没了
#   health —— 端口通≠就绪；ComfyUI 加载几十秒，灯提前绿会让用户点进去白屏
SERVICE_PRESETS: dict[str, dict] = {
    "generic":     {"label": "通用 HTTP 服务", "port": None,  "health": "/",          "icon": "◆"},
    "ollama":      {"label": "Ollama",         "port": 11434, "health": "/api/tags",   "icon": "🦙"},
    "comfyui":     {"label": "ComfyUI",        "port": 8188,  "health": "/system_stats", "icon": "🎨"},
    "llamacpp":    {"label": "llama.cpp server", "port": 8080, "health": "/health",    "icon": "🧠"},
    "vllm":        {"label": "vLLM",           "port": 8000,  "health": "/health",     "icon": "⚡"},
    "lmstudio":    {"label": "LM Studio server", "port": 1234, "health": "/v1/models", "icon": "🧩"},
    "openwebui":   {"label": "Open WebUI",     "port": 3000,  "health": "/",           "icon": "💬"},
    "sillytavern": {"label": "SillyTavern",    "port": 8001,  "health": "/",           "icon": "🎭"},
    "sdwebui":     {"label": "SD WebUI",       "port": 7860,  "health": "/",           "icon": "🖼"},
    "searxng":     {"label": "SearXNG",        "port": 8888,  "health": "/",           "icon": "🔍"},
}

# 用户可以在 settings.json 里覆盖或新增预设，不用改代码：
#   "presets": {"myagent": {"label": "我的 Agent", "port": 8642,
#                           "health": "/api/health", "icon": "🤖"}}
# 覆盖是逐字段合并（没写的字段沿用内置），新增的 key 直接出现在添加服务下拉里。
BUILTIN_PRESETS: dict[str, dict] = dict(SERVICE_PRESETS)


def _apply_user_presets() -> None:
    try:
        import profile as _profile_presets

        custom = _profile_presets.get("presets")
    except (ImportError, TypeError, ValueError):
        return
    if not isinstance(custom, dict):
        return
    for key, value in custom.items():
        if not isinstance(value, dict):
            continue
        merged = dict(BUILTIN_PRESETS.get(str(key)) or {})
        merged.update({k: v for k, v in value.items() if isinstance(v, (str, int))})
        if "label" not in merged:
            merged["label"] = str(key)
        SERVICE_PRESETS[str(key)] = merged


_apply_user_presets()


def _custom_services(items) -> list[dict]:
    from urllib.parse import urlparse

    out: list[dict] = []
    for index, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not name or not url:
            continue
        kind = str(item.get("type") or "generic").strip() or "generic"
        preset = SERVICE_PRESETS.get(kind) or SERVICE_PRESETS["generic"]
        parsed = urlparse(url if "://" in url else f"http://{url}")
        host = parsed.hostname or SERVICE_HOST
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        command = str(item.get("start") or "").strip()
        start = None
        if command:
            start = {"kind": "spawn", "path": command,
                     "cwd": str(item.get("cwd") or "").strip(), "wait": 0}
        out.append({
            "key": f"custom-{index + 1}",
            "name": name,
            "role": str(item.get("role") or preset["label"]),
            "type": kind,
            "port": int(port),
            "host": host,
            "health": str(item.get("health") or preset["health"]),
            "ui": parsed.geturl(),
            "web_ui": True,
            "detail": None,
            "accent": str(item.get("accent") or "#94a3b8"),
            "icon": str(item.get("icon") or preset["icon"]),
            "note": str(item.get("note") or preset["label"]),
            "models": [],
            "start": start,
            "custom": True,
        })
    return out


try:
    import profile as _profile_services

    SERVICES.extend(_custom_services(_profile_services.get("services")))
    SERVICE_BY_KEY = {s["key"]: s for s in SERVICES}
except (ImportError, TypeError, ValueError):
    pass

# 控制台自己发请求时用的地址：必须和卡片上显示的一致（原来写死 11434/8188，
# settings.json 改了端口只影响卡片，聊天和生图还走老端口 —— 2026-12-06 修）
OLLAMA_PORT = int((SERVICE_BY_KEY.get("ollama") or {}).get("port") or OLLAMA_PORT)
OLLAMA_HOST = str((SERVICE_BY_KEY.get("ollama") or {}).get("host") or SERVICE_HOST)
COMFY_PORT = int((SERVICE_BY_KEY.get("comfyui") or {}).get("port") or 8188)
COMFY_HOST = str((SERVICE_BY_KEY.get("comfyui") or {}).get("host") or SERVICE_HOST)





