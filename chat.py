#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地对话：转发到 Ollama /api/chat

- 流式：后台线程读 NDJSON，前端轮询 /api/chat/status 增量渲染
- 附件：图片转 base64 进 images；文本拼进 content（带文件名，截断）
- 显存：聊天前让 ComfyUI 让出显存
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import actions
import config
import imagegen

OLLAMA = f"http://{config.OLLAMA_HOST}:{config.OLLAMA_PORT}"
def _default_model() -> str:
    """没指定模型时用哪个：本机第一个能聊的（不再写死 9B，那个模型早删了）。"""
    return actions.pick_model()
MAX_FILES = 6
MAX_TEXT_CHARS = 20000
MAX_IMAGE_CHARS = 14_000_000  # base64 约 10MB

JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
JOB_LIMIT = 30


def _strip_data_url(value: str) -> str:
    if value.startswith("data:") and "," in value[:200]:
        return value.split(",", 1)[1]
    return value


def _format_messages(messages: list[dict]) -> tuple[list[dict], str]:
    """把前端消息整理成 Ollama 格式，附件只在带 attachments 的那条上处理。"""
    output: list[dict] = []
    last_user_content = ""
    for item in messages:
        role = "assistant" if item.get("role") == "assistant" else "user"
        content = str(item.get("content") or "")
        images = [str(x) for x in (item.get("images") or []) if isinstance(x, str)]
        attachments = item.get("attachments") or []

        if attachments:
            parts = [content] if content.strip() else []
            for attachment in attachments[:MAX_FILES]:
                name = str(attachment.get("name") or "附件")[:120]
                kind = attachment.get("kind")
                if kind == "image":
                    data = _strip_data_url(str(attachment.get("data") or ""))
                    if len(data) > MAX_IMAGE_CHARS:
                        continue
                    images.append(data)
                    parts.append(f"[图片附件：{name}]")
                else:
                    body = str(attachment.get("content") or "")[:MAX_TEXT_CHARS]
                    parts.append(f"\n[附件：{name}]\n```\n{body}\n```")
            content = "\n".join(parts).strip()
            if role == "user":
                last_user_content = content

        message = {"role": role, "content": content[:80000]}
        if images:
            message["images"] = images[-6:]
        output.append(message)

    return output, last_user_content


def _update(job: dict, **fields) -> None:
    with LOCK:
        job.update(fields)


def _run(job: dict, messages: list[dict]) -> None:
    try:
        if imagegen.comfy_alive(2):
            imagegen.comfy_free()

        payload = {
            "model": job["model"],
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.7},
        }
        request = urllib.request.Request(
            OLLAMA + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=600) as response:
            for raw in response:
                line = raw.strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                piece = (chunk.get("message") or {}).get("content") or ""
                if piece:
                    with LOCK:
                        job["text"] += piece
                if chunk.get("done"):
                    _update(job, state="done", elapsed=round(time.time() - job["started"], 1))
                    return
        _update(job, state="done", elapsed=round(time.time() - job["started"], 1))

    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except OSError:
            pass
        _update(job, state="error", message=f"Ollama 返回 HTTP {exc.code} {detail}",
                elapsed=round(time.time() - job["started"], 1))
    except (OSError, urllib.error.URLError) as exc:
        _update(job, state="error", message=f"连不上 Ollama：{exc}",
                elapsed=round(time.time() - job["started"], 1))
    except Exception as exc:  # 兜底，别让线程静默死掉
        _update(job, state="error", message=f"出错：{exc}",
                elapsed=round(time.time() - job["started"], 1))


def start_stream(model: str, messages: list[dict]) -> dict:
    formatted, user_content = _format_messages(messages or [])
    if not formatted or not any(item["role"] == "user" for item in formatted):
        return {"ok": False, "message": "消息为空"}

    job_id = f"chat-{int(time.time() * 1000) % 100000000:08d}"
    job = {
        "id": job_id,
        "state": "running",
        "text": "",
        "message": "",
        "model": model or _default_model(),
        "started": time.time(),
        "elapsed": 0,
        "user_content": user_content,
    }
    with LOCK:
        JOBS[job_id] = job
        if len(JOBS) > JOB_LIMIT:
            for stale in sorted(JOBS, key=lambda key: JOBS[key]["started"])[: len(JOBS) - JOB_LIMIT]:
                JOBS.pop(stale, None)
    threading.Thread(target=_run, args=(job, formatted), daemon=True).start()
    return {"ok": True, "id": job_id}


def status(job_id: str) -> dict:
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return {"ok": False, "message": "任务不存在或已过期"}
        elapsed = job["elapsed"] or round(time.time() - job["started"], 1)
        return {
            "ok": True,
            "job": {
                "id": job_id,
                "state": job["state"],
                "text": job["text"],
                "message": job["message"],
                "elapsed": elapsed,
                "model": job["model"],
                "user_content": job["user_content"],
            },
        }


def chat(model: str, messages: list[dict]) -> dict:
    """非流式旧接口，保留兼容（工具/脚本可能还在用）。"""
    formatted, _ = _format_messages(messages or [])
    if not formatted:
        return {"ok": False, "message": "消息为空"}
    if imagegen.comfy_alive(2):
        imagegen.comfy_free()

    payload = {"model": model or _default_model(), "messages": formatted,
               "stream": False, "options": {"temperature": 0.7}}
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
    return {"ok": True, "reply": reply, "model": data.get("model") or payload["model"],
            "elapsed": round(time.time() - started, 1)}


