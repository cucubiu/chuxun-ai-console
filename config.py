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
CONSOLE_VERSION = "0.4.0"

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
OLLAMA_DEFAULT_MODEL = "qwen3.5:9b"     # 点 Ollama 卡片时预热的模型
OLLAMA_KEEP_ALIVE = "30m"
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
        "note": "qwen3.5:9b / 4b / bge-m3",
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
                  # 用户环境的 %TEMP%\pkgver.txt 被某个进程锁死，ComfyUI 启动脚本
                  # 写这个临时文件会整批退出 —— 给它一个私有 TEMP 目录绕开
                  "env": {"TEMP": r"D:\AI\console\logs\tmp",
                          "TMP": r"D:\AI\console\logs\tmp"},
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
        "note": "9B + 20 个工具",
        "models": ["qwen3.5:9b"],
        "start": {
            "kind": "pythonw",
            "path": PYTHONW,
            "args": [r"D:\AI\agent\server.py"],
            "cwd": r"D:\AI\agent",
            # 和工作台启动器一致：不弹 UI 窗口，上下文 32768 省显存
            "env": {"WB_NO_UI": "1", "WB_CONTEXT": "32768"},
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
        "note": "聊天模式 9B / 游戏模式 4B",
        "models": ["qwen3.5:9b-bot", "qwen3.5:4b-bot"],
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

# ---------------------------------------------------------------- 端口覆盖（打包档）
# 别人的 Ollama / ComfyUI 可能不在默认端口：settings.json 里写 ollama_port / comfyui_port
# 就能同时影响「环境检测」和「卡片探活」，不至于说明和实现对不上。
# 自用档没有 settings.json，这段完全不生效。
try:
    import profile as _profile

    for _service in SERVICES:
        _custom = _profile.get(f"{_service['key']}_port")
        if _custom:
            _service["port"] = int(_custom)
            _service["ui"] = f"http://127.0.0.1:{_service['port']}"
except (ImportError, TypeError, ValueError):
    pass

_override = os.environ.get("CONSOLE_SERVICES_JSON")
if _override:
    try:
        SERVICES = json.loads(_override)
    except json.JSONDecodeError as exc:  # 覆盖写坏了就别让服务起不来
        raise SystemExit(f"CONSOLE_SERVICES_JSON 不是合法 JSON: {exc}") from exc

SERVICE_BY_KEY = {s["key"]: s for s in SERVICES}


