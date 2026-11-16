#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地对话：直接转发到 Ollama /api/chat（非流式，第一版）

注意显存：聊天要加载 9B（约 6.1G），如果 ComfyUI 还缓存着图模型，先让它让出显存。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

import imagegen

OLLAMA = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3.5:9b"


def chat(model: str, messages: list[dict]) -> dict:
    if not isinstance(messages, list) or not messages:
        return {"ok": False, "message": "消息为空"}

    clean = []
    for item in messages[-40:]:
        role = str(item.get("role") or "user")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            clean.append({"role": role, "content": content[:8000]})
    if not clean:
        return {"ok": False, "message": "消息为空"}

    if imagegen.comfy_alive(2):
        imagegen.comfy_free()

    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": clean,
        "stream": False,
        "options": {"temperature": 0.7},
    }
    started = time.time()
    try:
        request = urllib.request.Request(
            OLLAMA + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except OSError:
            pass
        return {"ok": False, "message": f"Ollama 返回 HTTP {exc.code} {detail}"}
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"连不上 Ollama：{exc}"}

    reply = ((data.get("message") or {}).get("content") or "").strip()
    if not reply:
        return {"ok": False, "message": "模型没有输出"}
    return {
        "ok": True,
        "reply": reply,
        "model": data.get("model") or payload["model"],
        "elapsed": round(time.time() - started, 1),
    }
