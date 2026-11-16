#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4：AstrBot × Ollama 的「强相关、弱绑定」链路

- info：当前机器人模型 / 模式 / Ollama 是否已加载 / 端口状态
- mode：停 AstrBot → 卸模型 → 改 cmd_config.json → 起 AstrBot → 后台预热
- logs：astrbot.log 尾部
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time

import actions
import config
import ports

ROOT = r"D:\AI\workspace\AstrBot-master"
CFG = os.path.join(ROOT, "data", "cmd_config.json")
LOG = os.path.join(ROOT, "data", "logs", "astrbot.log")
MODELS = {"9b": "qwen3.5:9b-bot", "4b": "qwen3.5:4b-bot"}
LABELS = {"9b": "聊天模式 9B", "4b": "游戏模式 4B"}
PERSONA = "你是玖零：温和、短句、先接情绪再给判断、不讨好也不硬顶。"
SWITCHING: dict[str, float] = {}


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.4):
            return True
    except OSError:
        return False


def _read_cfg() -> dict:
    with open(CFG, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _bot_provider(cfg: dict) -> dict:
    return next((item for item in cfg.get("provider") or [] if item.get("id") == "qwen-bot"), {})


def info() -> dict:
    try:
        cfg = _read_cfg()
    except (OSError, ValueError) as exc:
        return {"ok": False, "message": f"读 AstrBot 配置失败：{exc}"}

    provider = _bot_provider(cfg)
    model = provider.get("model") or ""
    mode = next((key for key, value in MODELS.items() if value == model), "custom")
    sources = cfg.get("provider_sources") or []
    source = next((item for item in sources if item.get("id") == provider.get("provider_source_id")), {})
    embed = next((item for item in cfg.get("provider") or [] if item.get("id") == "qwen-embed"), {})

    loaded = {item.get("name"): item for item in actions.ollama_models()}
    active = loaded.get(model) or {}
    role = next((item.get("role", "") for item in config.SERVICES if item.get("key") == "astrbot"), "")

    return {
        "ok": True,
        "bot": {
            "online": _port_open(int(config.SERVICE_BY_KEY["astrbot"]["port"])),
            "role": role,
            "model": model,
            "mode": mode,
            "label": LABELS.get(mode, "自定义模型"),
            "provider": {
                "id": provider.get("provider_source_id"),
                "type": source.get("type"),
                "api_base": source.get("api_base"),
            },
            "embedding": embed.get("model"),
            "loaded": bool(active),
            "vram_bytes": active.get("size_vram", 0),
            "loaded_models": [
                {"name": name, "vram_bytes": item.get("size_vram", 0)}
                for name, item in loaded.items()
            ],
            "log_path": LOG,
        },
    }


def logs(lines: int = 40) -> dict:
    try:
        count = max(1, min(200, int(lines)))
    except (TypeError, ValueError):
        count = 40
    try:
        with open(LOG, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - 24000))
            text = handle.read().decode("utf-8", "replace")
    except OSError as exc:
        return {"ok": False, "message": f"读日志失败：{exc}"}
    rows = [row.rstrip() for row in text.splitlines() if row.strip()]
    return {"ok": True, "lines": rows[-count:]}


def warm() -> dict:
    try:
        model = _bot_provider(_read_cfg()).get("model") or MODELS["9b"]
    except (OSError, ValueError):
        model = MODELS["9b"]
    result = actions.ollama_warm(model)
    result["model"] = model
    return result


def switch_mode(mode: str) -> dict:
    if mode not in MODELS:
        return {"ok": False, "message": "mode 只能是 9b 或 4b"}
    if SWITCHING.get("at") and time.time() - SWITCHING["at"] < 60:
        return {"ok": False, "message": "正在切换中，别重复点"}
    SWITCHING["at"] = time.time()

    model = MODELS[mode]
    try:
        pid = ports.owner_pid(int(config.SERVICE_BY_KEY["astrbot"]["port"]))
        if pid:
            ports.kill_tree(pid)
        time.sleep(0.8)
        actions.ollama_unload(list(MODELS.values()))

        cfg = _read_cfg()
        provider = _bot_provider(cfg)
        if not provider:
            return {"ok": False, "message": "配置里找不到 id=qwen-bot 的 provider"}
        provider["model"] = model
        temp = CFG + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, ensure_ascii=False, indent=2)
        os.replace(temp, CFG)

        service = config.SERVICE_BY_KEY["astrbot"]
        actions._start_if_down(service)  # 直接用 main.py 起，避免 switch_model.py 又强制回 9B
        threading.Thread(target=actions.ollama_warm, args=(model,), daemon=True).start()
    finally:
        SWITCHING.pop("at", None)

    return {
        "ok": True,
        "message": f"已切到{LABELS[mode]}（{model}），正在后台加载模型",
        "mode": mode,
        "model": model,
    }

