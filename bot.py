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
import shutil
import socket
import sqlite3
import threading
import time

import actions
import cloud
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
    source_id = provider.get("provider_source_id") or ""
    sources = cfg.get("provider_sources") or []
    source = next((item for item in sources if item.get("id") == source_id), {})
    cloud_mode = source_id.startswith("cloud-")
    mode = "cloud" if cloud_mode else next(
        (key for key, value in MODELS.items() if value == model), "custom")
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
            "label": "云端模式" if cloud_mode else LABELS.get(mode, "自定义模型"),
            "cloud_provider": source_id[6:] if cloud_mode else None,
            "provider": {
                "id": source_id,
                "type": source.get("type"),
                "api_base": source.get("api_base"),
            },
            "embedding": embed.get("model"),
            "loaded": bool(active) and not cloud_mode,
            "vram_bytes": active.get("size_vram", 0) if not cloud_mode else 0,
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
        cfg = _read_cfg()
        provider = _bot_provider(cfg)
        model = provider.get("model") or MODELS["9b"]
        if (provider.get("provider_source_id") or "").startswith("cloud-"):
            return {"ok": True, "message": "云端模式不需要预热本机模型", "model": model}
    except (OSError, ValueError):
        model = MODELS["9b"]
    result = actions.ollama_warm(model)
    result["model"] = model
    return result


def switch_cloud(provider_id: str) -> dict:
    """把 AstrBot 的 qwen-bot 指到控制台里配置的 OpenAI 兼容云端。"""
    provider_cfg = cloud.get_provider(provider_id)
    if not provider_cfg:
        return {"ok": False, "message": "云端配置不存在，请先在聊天面板添加"}
    if SWITCHING.get("at") and time.time() - SWITCHING["at"] < 60:
        return {"ok": False, "message": "正在切换中，别重复点"}
    SWITCHING["at"] = time.time()

    source_id = f"cloud-{provider_id}"
    try:
        pid = ports.owner_pid(int(config.SERVICE_BY_KEY["astrbot"]["port"]))
        if pid:
            ports.kill_tree(pid)
        time.sleep(0.8)
        actions.ollama_unload(list(MODELS.values()))

        cfg = _read_cfg()
        if os.path.exists(CFG):
            shutil.copy2(CFG, CFG + ".bak-cloud-" + time.strftime("%Y%m%d-%H%M%S"))

        sources = cfg.setdefault("provider_sources", [])
        source = next((item for item in sources if item.get("id") == source_id), None)
        payload = {
            "id": source_id,
            "type": "openai_chat_completion",
            "provider": "openai",
            "provider_type": "chat_completion",
            "enable": True,
            "key": [provider_cfg.get("api_key") or "ollama"],
            "api_base": provider_cfg.get("base_url"),
            "timeout": 300,
            "proxy": "",
            "custom_headers": {},
        }
        if source is None:
            sources.append(payload)
        else:
            source.update(payload)

        provider = _bot_provider(cfg)
        if not provider:
            return {"ok": False, "message": "配置里找不到 id=qwen-bot 的 provider"}
        provider["provider_source_id"] = source_id
        provider["model"] = provider_cfg.get("model")
        provider["enable"] = True
        provider["modalities"] = ["text"]

        temp = CFG + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, ensure_ascii=False, indent=2)
        os.replace(temp, CFG)

        actions._start_if_down(config.SERVICE_BY_KEY["astrbot"])
    finally:
        SWITCHING.pop("at", None)

    return {
        "ok": True,
        "message": f"已切到云端模式（{provider_cfg.get('name')} · {provider_cfg.get('model')}），AstrBot 正在重启",
        "mode": "cloud",
        "model": provider_cfg.get("model"),
    }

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
        provider["provider_source_id"] = "ollama-local"
        provider["model"] = model
        provider["modalities"] = ["text", "image"]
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
DB = os.path.join(ROOT, "data", "data_v4.db")
CLEAR_TABLES = ("conversations", "platform_message_history",
                "webchat_threads", "session_project_relations", "platform_sessions")


def clear_history() -> dict:
    """真正清空机器人记忆：停进程 → 备份 DB → 删对话/消息表 → 重启。

    只删 conversations 不够：QQ 原始消息在 platform_message_history，
    不删的话机器人重启后还能把旧聊天读回来。
    """
    killed = []
    pid = ports.owner_pid(int(config.SERVICE_BY_KEY["astrbot"]["port"]))
    if pid:
        killed = ports.kill_tree(pid)
        time.sleep(1.5)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backups = []
    if os.path.exists(DB):
        try:
            for suffix in ("", "-wal", "-shm"):
                src = DB + suffix
                if os.path.exists(src):
                    dst = f"{src}.bak-{stamp}"
                    shutil.copy2(src, dst)
                    backups.append(dst)
        except OSError as exc:
            return {"ok": False, "message": f"备份数据库失败，未删除：{exc}"}

    counts = {}
    try:
        conn = sqlite3.connect(DB, timeout=15)
        try:
            cur = conn.cursor()
            for table in CLEAR_TABLES:
                try:
                    counts[table] = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    cur.execute(f"DELETE FROM {table}")
                except sqlite3.Error:
                    counts[table] = 0
            conn.commit()
            try:
                cur.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return {"ok": False, "message": f"清空失败：{exc}"}

    restart_error = ""
    try:
        service = config.SERVICE_BY_KEY["astrbot"]
        actions._start_if_down(service)
        model = _bot_provider(_read_cfg()).get("model")
        if model:
            threading.Thread(target=actions.ollama_warm, args=(model,), daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        restart_error = f"；但重启 AstrBot 失败：{exc}"

    total = sum(int(v or 0) for v in counts.values())
    message = (f"已清空 {counts.get('conversations', 0)} 段对话、"
               f"{counts.get('platform_message_history', 0)} 条原始消息并重启机器人")
    if restart_error:
        message += restart_error
    return {
        "ok": True,
        "message": message,
        "counts": counts,
        "deleted": total,
        "backup": backups[0] if backups else None,
        "killed": killed,
    }

