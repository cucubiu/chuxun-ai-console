#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境检测：这台机器上到底有什么、哪些能用。

打包版给别人时，控制台只做「壳」——发现、连接、管理，不替别人装东西。
所以先体检，把话说清楚：有 → 直接用；没有 → 告诉他要装什么、填哪里。

每一项都返回 status + hint，前端直接照着显示，不做二次推断。
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request

import actions
import config
import profile

STATUS_OK = "ok"
STATUS_PARTIAL = "partial"
STATUS_MISSING = "missing"

# 本项目另外两套程序（工作台 / VCClient）：别人的机器上没有，打包档不计入体检
SELF_ONLY_KEYS = frozenset({"workbench", "vcclient"})

TIMEOUT = 1.2


def _http_ok(port: int, path: str, timeout: float = TIMEOUT,
             host: str = "127.0.0.1") -> tuple[bool, bytes]:
    try:
        with urllib.request.urlopen(
            f"http://{host}:{port}{path}", timeout=timeout
        ) as response:
            return response.status == 200, response.read(65536)
    except (OSError, urllib.error.URLError, ValueError):
        return False, b""


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.4)
    try:
        return sock.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def _item(key, name, role, status, detail, hint, port=None) -> dict:
    return {
        "key": key,
        "name": name,
        "role": role,
        "status": status,
        "detail": detail,
        "hint": hint,
        "port": port,
    }


# ---------------------------------------------------------------- 各项检测
def _service_host(key: str) -> str:
    """服务主机：settings.json 的 <key>_host 优先，其次服务表，最后回环地址。"""
    service = config.SERVICE_BY_KEY.get(key) or {}
    return str(profile.get(f"{key}_host") or service.get("host") or config.SERVICE_HOST)


def _service_port(key: str, fallback: int) -> int:
    """服务端口：settings.json 优先，其次服务表，最后给个兜底常量。

    服务表可能被 CONSOLE_SERVICES_JSON 整表替换（测试或自定义部署），
    所以这里不能假设 key 一定存在（2026-12-06 修：原来直接下标会 KeyError）。
    """
    service = config.SERVICE_BY_KEY.get(key) or {}
    return int(profile.get(f"{key}_port") or service.get("port") or fallback)


def _check_ollama() -> dict:
    port = _service_port("ollama", config.OLLAMA_PORT)
    host = _service_host("ollama")
    if not _port_open(port, host):
        return _item("ollama", "Ollama", "模型底座", STATUS_MISSING,
                     f"端口 {port} 没有响应",
                     "先安装并启动 Ollama（ollama.com 下载），装完 `ollama serve` 或开桌面端",
                     port)
    ok, body = _http_ok(port, "/api/tags", host=host)
    if not ok:
        return _item("ollama", "Ollama", "模型底座", STATUS_PARTIAL,
                     f"端口 {port} 在监听，但 /api/tags 没应答",
                     "可能是别的程序占了端口；改 settings.json 里的 ollama_port", port)
    # 注意：/api/tags 才是「已安装的模型」，/api/ps 只列已经压进显存的
    try:
        rows = json.loads(body.decode("utf-8", "replace")).get("models") or []
    except (ValueError, UnicodeDecodeError):
        rows = []
    names = [item.get("name") for item in rows if item.get("name")]
    chat = [n for n in names if not any(h in n.lower() for h in ("embed", "bge-", "e5-"))]
    if not names:
        return _item("ollama", "Ollama", "模型底座", STATUS_PARTIAL,
                     f"端口 {port} 通了，但一个模型都没有",
                     "拉一个对话模型，例如 `ollama pull qwen2.5:7b`", port)
    if not chat:
        return _item("ollama", "Ollama", "模型底座", STATUS_PARTIAL,
                     f"只有 embedding 模型（{len(names)} 个）",
                     "聊天需要对话模型，例如 `ollama pull qwen2.5:7b`", port)
    return _item("ollama", "Ollama", "模型底座", STATUS_OK,
                 f"{len(chat)} 个对话模型可用（含 {chat[0]}）",
                 "", port)


def _check_comfyui() -> dict:
    port = _service_port("comfyui", 8188)
    host = _service_host("comfyui")
    if not _port_open(port, host):
        return _item("comfyui", "ComfyUI", "生图", STATUS_MISSING,
                     f"端口 {port} 没有响应",
                     "先自己启动 ComfyUI（本控制台不替你装、也不替你启动它）", port)
    ok, body = _http_ok(port, "/system_stats", host=host)
    if not ok:
        return _item("comfyui", "ComfyUI", "生图", STATUS_PARTIAL,
                     f"端口 {port} 在监听，但 /system_stats 没应答",
                     "可能是别的程序；改 settings.json 里的 comfyui_port", port)
    try:
        import imagegen
        engines = imagegen.engines_available()
    except Exception:  # noqa: BLE001 - 探测失败不该让整页崩
        engines = {"zimage": False, "sdxl": False}
    if engines.get("sdxl") or engines.get("zimage"):
        if profile.IS_PORTABLE:
            out = str(profile.get("comfyui_output") or "")
            if not out:
                return _item("comfyui", "ComfyUI", "生图", STATUS_PARTIAL,
                             "已连接、模型可用，但没配置输出目录",
                             "在 settings.json 填 comfyui_output（ComfyUI 的 output 目录），否则画廊里看不到图",
                             port)
            if not os.path.isdir(out):
                return _item("comfyui", "ComfyUI", "生图", STATUS_PARTIAL,
                             f"已连接、模型可用，但输出目录不存在：{out}",
                             "等 ComfyUI 生成第一张图后该目录才会出现；或把 settings.json 的 comfyui_output 改对",
                             port)
        return _item("comfyui", "ComfyUI", "生图", STATUS_OK,
                     "已连接，模型可用", "", port)
    return _item("comfyui", "ComfyUI", "生图", STATUS_PARTIAL,
                 "已连接，但没找到可用的 checkpoint",
                 "在 ComfyUI 的 models/checkpoints 里放一个 SDXL 模型（如 sd_xl_base_1.0）", port)


def _check_astrbot() -> dict:
    port = _service_port("astrbot", 6185)
    root = str(profile.get("astrbot_root") or ("" if profile.IS_PORTABLE else config.ASTRBOT_ROOT))
    if not root:
        return _item("astrbot", "AstrBot", "QQ 机器人", STATUS_MISSING,
                     "还没配置 AstrBot 目录",
                     f"把 AstrBot 装好后，在 {profile.settings_path()} 里填 astrbot_root", port)
    if not os.path.isdir(root):
        return _item("astrbot", "AstrBot", "QQ 机器人", STATUS_MISSING,
                     f"配置的目录不存在：{root}",
                     "检查 settings.json 里的 astrbot_root 是否指到 AstrBot 安装目录", port)
    cfg = os.path.join(root, "data", "cmd_config.json")
    if not os.path.isfile(cfg):
        return _item("astrbot", "AstrBot", "QQ 机器人", STATUS_PARTIAL,
                     f"目录在，但没找到 data/cmd_config.json",
                     "先运行一次 AstrBot（原生 WebUI）让它生成配置，再刷新这里", port)
    if not _port_open(port, _service_host("astrbot")):
        return _item("astrbot", "AstrBot", "QQ 机器人", STATUS_PARTIAL,
                     "配置读得到，但进程没在跑",
                     "启动 AstrBot 的 main.py，或在本面板点「加载这个服务」（自用档会替你启动）", port)
    return _item("astrbot", "AstrBot", "QQ 机器人", STATUS_OK, "已连接", "", port)


def _check_workbench() -> dict:
    port = _service_port("workbench", 8642)
    if not _port_open(port, _service_host("workbench")):
        return _item("workbench", "AI 工作台", "聊天 + 干活", STATUS_MISSING,
                     f"端口 {port} 没有响应",
                     "这是本项目的另一个程序（D:\\AI\\agent），没有就忽略这张卡片", port)
    return _item("workbench", "AI 工作台", "聊天 + 干活", STATUS_OK, "已连接", "", port)


def _check_vcclient() -> dict:
    port = _service_port("vcclient", 18888)
    if not _port_open(port, _service_host("vcclient")):
        return _item("vcclient", "VCClient", "实时变声", STATUS_MISSING,
                     f"端口 {port} 没有响应",
                     "没有变声需求就忽略这张卡片", port)
    return _item("vcclient", "VCClient", "实时变声", STATUS_OK, "已连接", "", port)


# ---------------------------------------------------------------- 汇总
def report() -> dict:
    items = [
        _check_ollama(),
        _check_comfyui(),
        _check_astrbot(),
        _check_workbench(),
        _check_vcclient(),
    ]
    # 打包档不把「本项目的另两个自用程序」算进体检：
    # 卡片已经在前端隐藏了，这里再把它们算进 ok/total 会让陌生人以为
    # 装好 Ollama 也只有 2/5 就绪（2026-12-06 修）。
    if profile.IS_PORTABLE:
        items = [item for item in items if item["key"] not in SELF_ONLY_KEYS]
    ok = [item for item in items if item["status"] == STATUS_OK]
    missing = [item for item in items if item["status"] != STATUS_OK]

    notes = []
    if profile.IS_PORTABLE:
        notes.append("打包版只负责发现和连接：不会替你启动或安装 Ollama / ComfyUI。")
        notes.append("窗口标题若被系统当成病毒拦截，请点「允许运行」并加入白名单（本软件无数字签名）。")
    error = profile.settings_error()
    if error:
        notes.append(f"{error}（改好之后重启程序）")

    return {
        "ok": True,
        "profile": profile.NAME,
        "summary": {"ok": len(ok), "total": len(items), "missing": len(missing)},
        "items": items,
        "notes": notes,
        "settings_path": str(profile.settings_path()),
    }



