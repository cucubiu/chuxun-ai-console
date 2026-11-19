#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""云端大模型（OpenAI 兼容）接入。

支持任何 OpenAI Chat Completions 兼容端点：
  DeepSeek / OpenAI / 硅基流动 / Moonshot / LM Studio / vLLM ...

只用标准库 urllib（控制台零依赖）；配置存 data/cloud.json（不提交、不打印 key）。
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
# 云端 provider 配到用户目录（%APPDATA%），别落在安装包里：
# 升级/重装不丢，也不会写进 _internal（打包后那是临时解包目录）。
try:
    import profile as _profile

    DATA_DIR = str(_profile.state_dir())
except Exception:  # noqa: BLE001 - 拿不到就用老位置，别让功能整个挂掉
    pass
CONFIG = os.path.join(DATA_DIR, "cloud.json")

# 老版本把云配置写在安装目录的 data/ 下：搬到新位置时顺手迁一次，别让用户丢配置
_LEGACY_CONFIG = os.path.join(ROOT, "data", "cloud.json")
try:
    if os.path.isfile(_LEGACY_CONFIG) and not os.path.isfile(CONFIG):
        os.makedirs(DATA_DIR, exist_ok=True)
        import shutil as _shutil

        _shutil.copy2(_LEGACY_CONFIG, CONFIG)
except OSError:
    pass
LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
JOB_LIMIT = 30


def _load() -> dict:
    try:
        with open(CONFIG, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            return {"providers": []}
        data.setdefault("providers", [])
        return data
    except (OSError, ValueError):
        return {"providers": []}


def _save(data: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    temp = CONFIG + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(temp, CONFIG)


def _public(provider: dict) -> dict:
    return {
        "id": provider.get("id"),
        "name": provider.get("name") or provider.get("base_url"),
        "base_url": provider.get("base_url"),
        "model": provider.get("model"),
        "has_key": bool(provider.get("api_key")),
    }


def list_providers() -> dict:
    with LOCK:
        data = _load()
    return {"ok": True, "providers": [_public(p) for p in data.get("providers") or []]}


def save_provider(payload: dict) -> dict:
    base_url = (payload.get("base_url") or "").strip().rstrip("/")
    model = (payload.get("model") or "").strip()
    name = (payload.get("name") or model or base_url).strip()[:60]
    api_key = (payload.get("api_key") or "").strip()
    provider_id = (payload.get("id") or "").strip()
    if not base_url.startswith(("http://", "https://")):
        return {"ok": False, "message": "Base URL 必须以 http:// 或 https:// 开头"}
    if not model:
        return {"ok": False, "message": "请填模型名"}

    with LOCK:
        data = _load()
        providers = data.get("providers") or []
        existing = next((p for p in providers if p.get("id") == provider_id), None)
        if existing is None:
            provider_id = provider_id or uuid.uuid4().hex[:12]
            existing = {"id": provider_id}
            providers.append(existing)
        elif not api_key:
            # 编辑时没重填 key，就保留原来的，避免误清空
            api_key = existing.get("api_key") or ""
        existing.update({
            "id": provider_id,
            "name": name,
            "base_url": base_url,
            "model": model,
            "api_key": api_key,
        })
        data["providers"] = providers
        _save(data)
    return {"ok": True, "message": f"已保存 {name}", "provider": _public(existing)}


def delete_provider(provider_id: str) -> dict:
    with LOCK:
        data = _load()
        before = len(data.get("providers") or [])
        data["providers"] = [p for p in data.get("providers") or [] if p.get("id") != provider_id]
        _save(data)
    if len(data["providers"]) == before:
        return {"ok": False, "message": "没找到这个云端配置"}
    return {"ok": True, "message": "已删除"}


def _provider(provider_id: str) -> dict | None:
    with LOCK:
        data = _load()
    return next((p for p in data.get("providers") or [] if p.get("id") == provider_id), None)


def _headers(provider: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    key = provider.get("api_key") or ""
    if key:
        headers["Authorization"] = "Bearer " + key
    return headers


def _request(provider: dict, path: str, payload: dict | None = None, timeout: float = 120):
    url = provider["base_url"].rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url, data=data, headers=_headers(provider),
        method="POST" if payload is not None else "GET")
    return urllib.request.urlopen(request, timeout=timeout)


def list_models(provider: dict) -> dict:
    """列模型：GET /models（OpenAI 兼容）。"""
    try:
        with _request(provider, "/models", timeout=20) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except OSError:
            pass
        return {"ok": False, "message": f"HTTP {exc.code} {detail}"}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"连接失败：{exc}"}
    models = [item.get("id") for item in data.get("data") or [] if item.get("id")]
    return {"ok": True, "models": models}


def test_provider(payload: dict) -> dict:
    """用表单里的临时配置测试：优先列模型，没有 /models 就发一句 ping。"""
    base_url = (payload.get("base_url") or "").strip().rstrip("/")
    model = (payload.get("model") or "").strip()
    api_key = (payload.get("api_key") or "").strip()
    if not base_url.startswith(("http://", "https://")):
        return {"ok": False, "message": "Base URL 不对"}
    provider = {"base_url": base_url, "model": model, "api_key": api_key}
    started = time.time()
    result = list_models(provider)
    if result.get("ok"):
        elapsed = round(time.time() - started, 1)
        return {"ok": True, "message": f"连接成功（{elapsed}s）", "models": result.get("models")[:30],
                "elapsed": elapsed}
    if not model:
        return {"ok": False, "message": result.get("message") or "连接失败"}
    try:
        answer = chat_once(provider, [{"role": "user", "content": "ping"}], model, max_tokens=8)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"连接失败：{exc}"}
    return {"ok": True, "message": f"对话测试成功：{answer[:30]}", "models": [model]}


def chat_once(provider: dict, messages: list[dict], model: str | None = None,
              temperature: float = 0.7, max_tokens: int | None = None) -> str:
    payload = {
        "model": model or provider.get("model"),
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    with _request(provider, "/chat/completions", payload, timeout=180) as response:
        data = json.loads(response.read().decode("utf-8", "replace"))
    return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""


def start_stream(provider_id: str, model: str, messages: list[dict]) -> dict:
    provider = _provider(provider_id)
    if not provider:
        return {"ok": False, "message": "云端配置不存在，请重新添加"}
    job_id = f"cloud-{int(time.time() * 1000) % 100000000:08d}"
    job = {
        "id": job_id,
        "state": "running",
        "text": "",
        "message": "",
        "model": model or provider.get("model"),
        "provider": provider.get("name"),
        "started": time.time(),
        "elapsed": 0,
    }
    with LOCK:
        JOBS[job_id] = job
        if len(JOBS) > JOB_LIMIT:
            for stale in sorted(JOBS, key=lambda key: JOBS[key]["started"])[: len(JOBS) - JOB_LIMIT]:
                JOBS.pop(stale, None)
    threading.Thread(target=_run, args=(job, provider, messages), daemon=True).start()
    return {"ok": True, "id": job_id}


def _run(job: dict, provider: dict, messages: list[dict]) -> None:
    payload = {
        "model": job["model"],
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
    }
    try:
        with _request(provider, "/chat/completions", payload, timeout=300) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    item = json.loads(chunk)
                except ValueError:
                    continue
                delta = ((item.get("choices") or [{}])[0].get("delta") or {})
                piece = delta.get("content") or ""
                if piece:
                    with LOCK:
                        job["text"] += piece
        with LOCK:
            job["state"] = "done"
            job["elapsed"] = round(time.time() - job["started"], 1)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except OSError:
            pass
        with LOCK:
            job["state"] = "error"
            job["message"] = f"HTTP {exc.code} {detail}"
            job["elapsed"] = round(time.time() - job["started"], 1)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        with LOCK:
            job["state"] = "error"
            job["message"] = f"连接失败：{exc}"
            job["elapsed"] = round(time.time() - job["started"], 1)


def status(job_id: str) -> dict:
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return {"ok": False, "message": "任务不存在或已过期"}
        elapsed = job["elapsed"] or round(time.time() - job["started"], 1)
        return {"ok": True, "job": {
            "id": job_id,
            "state": job["state"],
            "text": job["text"],
            "message": job["message"],
            "elapsed": elapsed,
            "model": job["model"],
            "provider": job["provider"],
        }}
def get_provider(provider_id: str) -> dict | None:
    """供 imagegen / bot 使用；包含 key，不要返回给前端。"""
    return _provider(provider_id)


def chat_with(provider_id: str, messages: list[dict], model: str | None = None,
              temperature: float = 0.2, max_tokens: int | None = None) -> dict:
    provider = _provider(provider_id)
    if not provider:
        return {"ok": False, "message": "云端配置不存在"}
    try:
        text = chat_once(provider, messages, model or provider.get("model"),
                         temperature=temperature, max_tokens=max_tokens)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except OSError:
            pass
        return {"ok": False, "message": f"HTTP {exc.code} {detail}"}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"连接失败：{exc}"}
    if not text.strip():
        return {"ok": False, "message": "云端模型没有输出"}
    return {"ok": True, "text": text, "provider": provider.get("name"), "model": model or provider.get("model")}
