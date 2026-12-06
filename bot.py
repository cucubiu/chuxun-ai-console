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
import urllib.error
import urllib.request
from urllib.parse import urlparse

import actions
import cloud
import config
import ports
import profile

# 自用档的两个「模式」是预设，不是通用概念：别人的机器上没有这两个模型名。
# 2026-11-22：9B 全线下线（连文件删掉），"9b" 这个档位改指 gemma4 12B。
MODELS = {"9b": "gemma4:long", "4b": "qwen3.5:4b-bot"}
LABELS = {"9b": "聊天模式 Gemma", "4b": "游戏模式 4B"}
PLATFORM_LABELS = {
    "qq_official": "QQ 官方机器人",
    "aiocqhttp": "QQ 个人号",
    "telegram": "Telegram",
    "discord": "Discord",
    "wecom": "企业微信",
    "lark": "飞书",
    "dingtalk": "钉钉",
    "slack": "Slack",
    "webchat": "网页聊天",
}
PERSONA = "你是玖零：温和、短句、先接情绪再给判断、不讨好也不硬顶。"
SWITCHING: dict[str, float] = {}


# ---------------------------------------------------------------- 路径（可配置）
def root() -> str:
    """AstrBot 根目录：portable 档必须由 settings.json 指定，不猜我们的路径。"""
    configured = profile.get("astrbot_root")
    if configured:
        return str(configured)
    if profile.IS_PORTABLE:
        return ""
    return config.ASTRBOT_ROOT


def cfg_path() -> str:
    return os.path.join(root(), "data", "cmd_config.json")


def log_path() -> str:
    return os.path.join(root(), "data", "logs", "astrbot.log")


def db_path() -> str:
    return os.path.join(root(), "data", "data_v4.db")


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.4):
            return True
    except OSError:
        return False


def _read_cfg() -> dict:
    with open(cfg_path(), "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _sources(cfg: dict) -> dict[str, dict]:
    return {item.get("id"): item for item in cfg.get("provider_sources") or []}


def _source_of(cfg: dict, provider: dict) -> dict:
    return _sources(cfg).get(provider.get("provider_source_id")) or {}


def _is_chat_source(source: dict) -> bool:
    stype = (source.get("type") or "").lower()
    return "embedding" not in stype and ("chat" in stype or "completion" in stype)


def _is_local_source(source: dict) -> bool:
    host = (urlparse(source.get("api_base") or "").hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def _bot_provider(cfg: dict) -> dict:
    """找「对话用」的 provider —— 不假设它叫 qwen-bot（别人不会这么命名）。

    自用档仍优先 qwen-bot 以保持原行为，找不到就取第一个可用的对话 provider。
    """
    providers = [item for item in (cfg.get("provider") or []) if item.get("enable") is not False]
    for item in providers:
        if item.get("id") == "qwen-bot" and _is_chat_source(_source_of(cfg, item)):
            return item
    for item in providers:
        if _is_chat_source(_source_of(cfg, item)):
            return item
    return {}


def _embed_provider(cfg: dict) -> dict:
    for item in cfg.get("provider") or []:
        if "embedding" in (_source_of(cfg, item).get("type") or "").lower():
            return item
    return {}


def _missing_root() -> dict:
    return {
        "ok": False,
        "message": f"还没配置 AstrBot 目录：在 {profile.settings_path()} 里填 astrbot_root",
        "path": "",
        "profile": profile.NAME,
    }


def platforms() -> list[dict]:
    """AstrBot 里配置的「机器人」= 平台适配器（原生界面里加的那几个）。

    注意：AstrBot 只有一条对话 provider，所有适配器共用同一个模型；
    换模型是全局生效的，不是每个机器人一份。
    """
    try:
        cfg = _read_cfg()
    except (OSError, ValueError):
        return []
    out: list[dict] = []
    for item in (cfg.get("platform") or []):
        if not isinstance(item, dict):
            continue
        ptype = str(item.get("type") or "")
        out.append({
            "id": str(item.get("id") or ""),
            "type": ptype,
            "enable": bool(item.get("enable")),
            "label": PLATFORM_LABELS.get(ptype, ptype),
        })
    return out


def verify_model() -> dict:
    """用 AstrBot 完全相同的链路（provider source 的 api_base + provider 的 model）
    发一条极短请求，看应答里回显的模型名到底是什么。

    配置里写的 ≠ 实际在答的；这个函数就是用来消掉这个不确定性的。
    """
    try:
        cfg = _read_cfg()
    except (OSError, ValueError) as exc:
        return {"ok": False, "message": f"读 AstrBot 配置失败：{exc}"}
    provider = _bot_provider(cfg)
    if not provider:
        return {"ok": False, "message": "配置里没有可用的对话 provider"}
    model = provider.get("model") or ""
    source = _source_of(cfg, provider)
    base = str(source.get("api_base") or "").rstrip("/")
    if not base:
        return {"ok": False, "message": "这条 provider source 没有 api_base"}
    url = base + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "只回一个字：好"}],
        "max_tokens": 8,
        "stream": False,
    }
    started = time.time()
    try:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            body = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - 直接把错误回给用户看
        return {"ok": False, "message": f"请求失败：{type(exc).__name__}: {exc}", "url": url}
    seconds = round(time.time() - started, 1)
    answered = body.get("model") or "（接口没回显模型名）"
    content = ""
    try:
        content = (body.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    except Exception:
        pass
    same = (answered == model)
    return {
        "ok": True,
        "configured": model,
        "answered_by": answered,
        "same": same,
        "seconds": seconds,
        "reply": content[:40],
        "url": url,
        "message": (
            f"配置里是 {model}，实际应答的是 {answered}（{seconds}s）"
            if same else
            f"⚠️ 不一致：配置写 {model}，实际应答 {answered}（{seconds}s）"
        ),
    }


def info() -> dict:
    if not root():
        return _missing_root()
    try:
        cfg = _read_cfg()
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "message": f"读 AstrBot 配置失败：{exc}",
            "path": cfg_path(),
            "profile": profile.NAME,
        }

    provider = _bot_provider(cfg)
    if not provider:
        return {
            "ok": False,
            "message": "AstrBot 配置里没有可用的对话 provider（先用原生界面加一个）",
            "path": cfg_path(),
            "profile": profile.NAME,
        }

    model = provider.get("model") or ""
    source = _source_of(cfg, provider)
    cloud_mode = not _is_local_source(source)
    mode = "cloud" if cloud_mode else next(
        (key for key, value in MODELS.items() if value == model), "custom")
    embed = _embed_provider(cfg)

    loaded = {item.get("name"): item for item in actions.ollama_models()}
    active = loaded.get(model) or {}
    role = next((item.get("role", "") for item in config.SERVICES if item.get("key") == "astrbot"), "")

    if cloud_mode:
        label = "云端模型" if profile.IS_PORTABLE else "云端模式"
    else:
        label = "对话模型" if profile.IS_PORTABLE else LABELS.get(mode, "自定义模型")

    source_id = source.get("id") or ""
    return {
        "ok": True,
        "profile": profile.NAME,
        "bot": {
            "online": _port_open(int(config.SERVICE_BY_KEY["astrbot"]["port"])),
            "role": role,
            "model": model,
            "mode": mode,
            "label": label,
            "provider_id": provider.get("id"),
            "platforms": platforms(),
            "cloud_provider": source_id[6:]
                if cloud_mode and source_id.startswith("cloud-") else None,
            "provider": {
                "id": source_id,
                "type": source.get("type"),
                "api_base": source.get("api_base"),
                "local": not cloud_mode,
            },
            "embedding": embed.get("model") if embed else None,
            "loaded": bool(active) and not cloud_mode,
            "vram_bytes": active.get("size_vram", 0) if not cloud_mode else 0,
            "loaded_models": [
                {"name": name,
                 "vram_bytes": item.get("size_vram", 0),
                 "context_length": item.get("context_length")}
                for name, item in loaded.items()
            ],
            "log_path": log_path(),
        },
    }


# ---------------------------------------------------------------- 模型清单 / 切换
def _list_models(source: dict) -> list[str]:
    """问 source 要模型清单：OpenAI 兼容走 /v1/models，Ollama 原生走 /api/tags。"""
    base = (source.get("api_base") or "").rstrip("/")
    if not base:
        return []
    raw_key = source.get("key")
    token = ""
    if isinstance(raw_key, list) and raw_key:
        token = str(raw_key[0] or "")
    elif isinstance(raw_key, str):
        token = raw_key
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    urls = [base + "/models"] if base.endswith("/v1") else [base + "/v1/models"]
    urls.append(base[: -3] + "/api/tags" if base.endswith("/v1") else base + "/api/tags")
    for url in urls:
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=6) as response:
                payload = json.loads(response.read(1 << 20).decode("utf-8", "replace"))
        except (OSError, urllib.error.URLError, ValueError):
            continue
        rows = payload.get("data") if isinstance(payload, dict) else None
        if rows is None and isinstance(payload, dict):
            rows = payload.get("models")
        names = []
        for item in rows or []:
            name = item.get("id") or item.get("name") or item.get("model")
            if name and name not in names:
                names.append(name)
        if names:
            return sorted(names)
    return []


_EMBED_HINTS = ("embed", "bge-", "gte-", "e5-", "rerank")


def _looks_embedding(name: str) -> bool:
    low = (name or "").lower()
    return any(hint in low for hint in _EMBED_HINTS)


def models() -> dict:
    """前端下拉的数据源：当前 provider + 这条 source 上真正存在的模型。"""
    if not root():
        return {**_missing_root(), "models": []}
    try:
        cfg = _read_cfg()
    except (OSError, ValueError) as exc:
        return {"ok": False, "message": f"读 AstrBot 配置失败：{exc}",
                "path": cfg_path(), "models": []}
    provider = _bot_provider(cfg)
    if not provider:
        return {"ok": False, "message": "AstrBot 配置里没有可用的对话 provider", "models": []}
    source = _source_of(cfg, provider)
    current = provider.get("model") or ""
    names = [name for name in _list_models(source) if not _looks_embedding(name)]
    if current and current not in names:      # 当前模型就算像 embedding 也要留在列表里
        names.insert(0, current)
    return {
        "ok": True,
        "profile": profile.NAME,
        "current": current,
        "provider_id": provider.get("id"),
        "source": {
            "id": source.get("id"),
            "type": source.get("type"),
            "api_base": source.get("api_base"),
            "local": _is_local_source(source),
        },
        "models": names,
        "hint": "" if names else "没读到模型清单：这条 source 的服务没开，或 /v1/models、/api/tags 都不通",
    }


def set_model(model: str, source_id: str | None = None, dry_run: bool = False) -> dict:
    """把对话 provider 换成指定模型（只改模型字段，不动别的链路）。

    别人机器上通常只有一个 provider，换模型 = 改它的 model；
    自用档切 9B/4B 仍然走 switch_mode，行为不变。
    """
    model = (model or "").strip()
    if not model:
        return {"ok": False, "message": "模型名不能为空"}
    if SWITCHING.get("at") and time.time() - SWITCHING["at"] < 60:
        return {"ok": False, "message": "正在切换中，别重复点"}

    try:
        cfg = _read_cfg()
    except (OSError, ValueError) as exc:
        return {"ok": False, "message": f"读 AstrBot 配置失败：{exc}"}
    provider = _bot_provider(cfg)
    if not provider:
        return {"ok": False, "message": "AstrBot 配置里没有可用的对话 provider"}

    old_model = provider.get("model") or ""
    old_source = provider.get("provider_source_id") or ""
    wanted_source = source_id or old_source
    source = _sources(cfg).get(wanted_source) or {}
    if source_id and not source:
        return {"ok": False, "message": f"配置里没有 id={source_id} 的 provider_source"}
    local = _is_local_source(source)

    plan = {
        "provider_id": provider.get("id"),
        "from": old_model,
        "to": model,
        "source": source.get("id") or old_source,
        "local": local,
    }
    if dry_run:
        return {"ok": True, "dry_run": True, "plan": plan}

    SWITCHING["at"] = time.time()
    try:
        pid = ports.owner_pid(int(config.SERVICE_BY_KEY["astrbot"]["port"]))
        if pid:
            ports.kill_tree(pid)
        time.sleep(0.8)
        if local:
            actions.ollama_unload([name for name in {old_model, model} if name])

        cfg = _read_cfg()  # 重启期间可能被改过，写回前重读
        provider = _bot_provider(cfg)
        if not provider:
            return {"ok": False, "message": "AstrBot 配置里没有可用的对话 provider"}
        if source_id:
            provider["provider_source_id"] = source_id
        provider["model"] = model
        shutil.copy2(cfg_path(), cfg_path() + ".bak-model-" + time.strftime("%Y%m%d-%H%M%S"))
        temp = cfg_path() + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, ensure_ascii=False, indent=2)
        os.replace(temp, cfg_path())

        actions._start_if_down(config.SERVICE_BY_KEY["astrbot"])
        if local:
            threading.Thread(target=actions.ollama_warm, args=(model,), daemon=True).start()
    finally:
        SWITCHING.pop("at", None)

    message = f"已切到 {model}，AstrBot 正在重启" + (
        "，模型后台加载中" if local else "（云端，不占本机显存）")
    return {"ok": True, "message": message, "model": model,
            "source": plan["source"], "local": local}


def logs(lines: int = 40) -> dict:
    try:
        count = max(1, min(200, int(lines)))
    except (TypeError, ValueError):
        count = 40
    try:
        with open(log_path(), "rb") as handle:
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
        if os.path.exists(cfg_path()):
            shutil.copy2(cfg_path(), cfg_path() + ".bak-cloud-" + time.strftime("%Y%m%d-%H%M%S"))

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

        temp = cfg_path() + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, ensure_ascii=False, indent=2)
        os.replace(temp, cfg_path())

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
        temp = cfg_path() + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, ensure_ascii=False, indent=2)
        os.replace(temp, cfg_path())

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
CLEAR_TABLES = ("conversations", "platform_message_history",
                "webchat_threads", "session_project_relations", "platform_sessions")


def clear_history() -> dict:
    """真正清空机器人记忆：停进程 → 备份 DB → 删对话/消息表 → 重启。

    只删 conversations 不够：QQ 原始消息在 platform_message_history，
    不删的话机器人重启后还能把旧聊天读回来。
    """
    db = db_path()
    killed = []
    pid = ports.owner_pid(int(config.SERVICE_BY_KEY["astrbot"]["port"]))
    if pid:
        killed = ports.kill_tree(pid)
        time.sleep(1.5)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backups = []
    if os.path.exists(db):
        try:
            for suffix in ("", "-wal", "-shm"):
                src = db + suffix
                if os.path.exists(src):
                    dst = f"{src}.bak-{stamp}"
                    shutil.copy2(src, dst)
                    backups.append(dst)
        except OSError as exc:
            return {"ok": False, "message": f"备份数据库失败，未删除：{exc}"}

    counts = {}
    try:
        conn = sqlite3.connect(db, timeout=15)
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

