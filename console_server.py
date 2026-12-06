#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 AI 控制台 · P0 骨架（零第三方依赖）

职责只有三件：
  1. 并发探活 Ollama / ComfyUI / 工作台 / AstrBot / VCClient（以端口为准）
  2. 聚合 GPU 显存占用（见 gpu.py：DXGI + PDH，nvidia-smi 在这台 AMD 机上不存在）
  3. 托管单页前端

启动：双击 start-console.bat，或 python console_server.py [--port 9000] [--no-browser]

接口：
  GET /api/status   五服务状态 + 显存（页面一次请求画完）
  GET /api/vram     只取显存
  GET /api/health   控制台自检
  GET /             前端页面
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import config
import chat
import cloud
import bot
import actions
import envcheck
import gpu
import icons
import imagegen
import memory
import procs
import profile
import ports
import setup_wizard

STARTED_AT = time.time()

STATUS_ONLINE = "online"
STATUS_DEGRADED = "degraded"
STATUS_OFFLINE = "offline"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
    ".woff2": "font/woff2",
}

QUIET = False


# ---------------------------------------------------------------- 探活
def _tcp_alive(port: int, timeout: float, host: str = "127.0.0.1") -> bool:
    """端口在监听 = 服务在跑（进程名不可靠，见交接说明第 2 节）。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def _http_get(port: int, path: str, timeout: float,
              host: str = "127.0.0.1") -> tuple[int, bytes]:
    conn = HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path or "/", headers={
            "Host": f"{host}:{port}",
            "User-Agent": f"local-ai-console/{config.CONSOLE_VERSION}",
            "Accept": "*/*",
            "Connection": "close",
        })
        response = conn.getresponse()
        body = response.read(65536)  # 只看前 64KB，模型清单够用
        return response.status, body
    finally:
        conn.close()


def _json_body(body: bytes) -> dict:
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _gib(size: float | int | None) -> float:
    return round((size or 0) / 1024 ** 3, 1)


def _detail_ollama(port: int, host: str = "127.0.0.1") -> str | None:
    status, body = _http_get(port, "/api/tags", config.DETAIL_TIMEOUT, host)
    if status != 200:
        return None
    models = _json_body(body).get("models") or []
    parts = [f"{len(models)} 个模型已安装"] if models else ["无模型"]

    status, body = _http_get(port, "/api/ps", config.DETAIL_TIMEOUT, host)
    if status == 200:
        loaded = _json_body(body).get("models") or []
        if loaded:
            names = "、".join(
                f"{m.get('name', '?')} {_gib(m.get('size_vram'))}G" for m in loaded
            )
            parts.append(f"正在吃显存：{names}")
        else:
            parts.append("显存里没有常驻模型")
    return " · ".join(parts)


def _detail_comfyui(port: int, host: str = "127.0.0.1") -> str | None:
    status, body = _http_get(port, "/system_stats", config.DETAIL_TIMEOUT, host)
    if status != 200:
        return None
    devices = _json_body(body).get("devices") or []
    if not devices:
        return None
    device = devices[0]
    if device.get("vram_total"):
        return f"ComfyUI 视角：{_gib(device.get('vram_free'))}G 空闲 / {_gib(device.get('vram_total'))}G"
    return None


DETAIL_COLLECTORS = {
    "ollama": _detail_ollama,
    "comfyui": _detail_comfyui,
}

# 「打开外部链接」只认这些域：前端点链接时由后端用默认浏览器打开，
# 因为在 Tauri 的 WebView 里 target=_blank 是空操作（点了没反应）。
LINK_HOSTS = {
    "ollama.com", "www.ollama.com",
    "comfy.org", "www.comfy.org",
    "github.com", "www.github.com",
    "astrbot.app", "www.astrbot.app",
}


def open_external(raw: str) -> dict:
    parsed = urlparse(raw or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return {"ok": False, "message": "只允许 http/https 链接"}
    if host not in LINK_HOSTS:
        return {"ok": False, "message": f"不认识的域名：{host or '空'}"}
    threading.Thread(target=webbrowser.open, args=(raw,), daemon=True).start()
    return {"ok": True, "url": raw}


def _decorate_processes(rows: list[dict]) -> list[dict]:
    """给进程补两个前端要用的字段：图标地址、是不是 AI 服务。"""
    out = []
    for row in rows:
        exe = row.get("exe")
        name = (row.get("name") or "").lower()
        by_path = bool(exe) and exe.lower().startswith(config.AI_ROOTS)
        out.append({
            **row,
            "icon": f"/api/icon?pid={row.get('pid')}",
            "ai_related": by_path or name in config.AI_PROCESS_NAMES,
        })
    return out


def memory_payload() -> dict:
    data = memory.snapshot()
    data["processes"] = _decorate_processes(data.get("processes") or [])
    return data


def ollama_models_payload() -> dict:
    """Ollama 没有网页界面，模型清单在控制台里就地展示（P1 的地基）。"""
    port = int(config.SERVICE_BY_KEY["ollama"]["port"])
    try:
        code, body = _http_get(port, "/api/tags", 1.5)
    except (OSError, HTTPException) as exc:
        return {"ok": False, "error": f"Ollama 不可达：{exc}", "models": []}
    if code != 200:
        return {"ok": False, "error": f"Ollama 返回 HTTP {code}", "models": []}
    payload = _json_body(body)
    models = []
    for item in payload.get("models") or []:
        details = item.get("details") or {}
        models.append({
            "name": item.get("name"),
            "size": item.get("size"),
            "modified_at": item.get("modified_at"),
            "parameter_size": details.get("parameter_size"),
            "family": details.get("family"),
        })
    models.sort(key=lambda m: -(m.get("size") or 0))
    return {"ok": True, "models": models, "count": len(models)}


def _port_up(port: int, listening: dict[int, int] | None = None,
             host: str = "127.0.0.1") -> bool:
    """端口是否在监听。

    优先查「一次取到的本机监听表」（0.2 ms）；查不到才退回 TCP 连接，
    并且给 0.12 s 的短超时 —— 实测连一个没人监听的端口，Windows 要等
    357 ms 才返回，5 个服务里 3 个离线就是 1 秒多，这是 /api/status
    原来 1.57 秒的主因（2026-12-06 实测）。

    监听表只对「本机」有效：host 不是 loopback 时直接走 TCP 连接。
    """
    if host not in ("127.0.0.1", "localhost", "::1"):
        return _tcp_alive(port, config.CONNECT_TIMEOUT, host)
    if listening is not None:
        if port in listening:
            return True
        return _tcp_alive(port, 0.12, host)
    return _tcp_alive(port, config.CONNECT_TIMEOUT, host)


def probe_service(service: dict, listening: dict[int, int] | None = None) -> dict:
    port = int(service["port"])
    host = str(service.get("host") or config.SERVICE_HOST)
    started = time.perf_counter()

    base = {
        "key": service["key"],
        "name": service["name"],
        "role": service.get("role"),
        "port": port,
        "host": host,
        "ui": service.get("ui") or f"http://{host}:{port}",
        "web_ui": service.get("web_ui", True),
        "note": service.get("note"),
        "accent": service.get("accent"),
        "health": service.get("health"),
        "custom": bool(service.get("custom")),
        "manageable": bool(service.get("start") or service.get("custom")),
        "icon": service.get("icon"),
        "type": service.get("type"),
    }

    if not _port_up(port, listening, host):
        base.update(status=STATUS_OFFLINE, latency_ms=None, detail="端口未监听")
        return base

    status = STATUS_ONLINE
    detail = "端口监听中"
    health_path = service.get("health")
    if health_path:
        try:
            code, _body = _http_get(port, health_path, config.HTTP_TIMEOUT, host)
            if 200 <= code < 400:
                detail = "接口正常"
            else:
                status = STATUS_DEGRADED
                detail = f"端口在、接口返回 HTTP {code}"
        except (OSError, HTTPException):
            # 典型场景：ComfyUI 冷启动中、服务卡死 —— 黄灯比红灯更诚实
            status = STATUS_DEGRADED
            detail = "端口在、接口没应答"

    collector = DETAIL_COLLECTORS.get(service.get("detail") or "")
    if status == STATUS_ONLINE and collector:
        try:
            extra = collector(port, host)
            if extra:
                detail = extra
        except (OSError, HTTPException, ValueError):
            pass

    # 纯 API 服务（没有网页界面）在详情里标出来，卡片上就不用再占一块地方
    if not service.get("web_ui", True) and detail:
        detail = f"纯 API · {detail}"

    base.update(
        status=status,
        latency_ms=round((time.perf_counter() - started) * 1000),
        detail=detail,
    )
    return base


def probe_all(listening: dict[int, int] | None = None) -> list[dict]:
    # 监听表只取一次，5 个服务共用（见 _port_up 的说明）
    if listening is None:
        listening = ports.listeners()
    with ThreadPoolExecutor(max_workers=config.PROBE_WORKERS) as pool:
        return list(pool.map(lambda svc: probe_service(svc, listening), config.SERVICES))


def _disabled_keys() -> list[str]:
    value = profile.get("disabled")
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item).strip()]


def _is_disabled(key: str) -> bool:
    return key in _disabled_keys()


def _set_disabled(key: str, disabled: bool) -> dict:
    """停用 / 启用：只写 settings.json 的一个键，卡片和加载都按它走。

    停用的语义是「控制台再也不碰它」：立刻停掉当前进程，之后拒绝加载。
    不做"后台循环反复杀"——那会在你手动开它画图时把渲染打断（这条是刻意的取舍）。
    """
    definition = config.SERVICE_BY_KEY.get(key)
    if not definition:
        return {"ok": False, "message": f"未知服务 {key}"}
    if not definition.get("start") and not definition.get("custom"):
        return {"ok": False, "message": "这个服务是系统常驻的（没有启动命令），停用没有意义"}

    keys = [item for item in _disabled_keys() if item != key]
    if disabled:
        keys.append(key)
    try:
        profile.set_value("disabled", keys or None)
    except OSError as exc:
        return {"ok": False, "message": f"写 settings.json 失败：{exc}"}

    if not disabled:
        return {"ok": True, "message": f"「{definition.get('name')}」已启用，下次点卡片就会加载"}

    stopped = actions.unload_service(key)
    killed = actions.stop_service(key)
    tail = "" if stopped.get("ok") else f"（释放显存时出错：{stopped.get('message')}）"
    kill_tail = "" if killed.get("ok") else f"（停进程时出错：{killed.get('message')}）"
    return {"ok": True, "message": f"「{definition.get('name')}」已停用{tail}{kill_tail}"}


def _is_local(service: dict) -> bool:
    return str(service.get("host") or "127.0.0.1") in ("127.0.0.1", "localhost", "::1")


def _custom_items() -> list[dict]:
    items = profile.get("services")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _refresh_custom_services() -> None:
    """把 settings 里的自定义服务重新挂进服务表（增删即时生效，不用重启进程）。

    只重建 custom 那部分，内置服务原样保留；服务表是原地改的，
    probe_all() 每次都读 config.SERVICES，所以下一个 /api/status 就能看到。
    """
    builtin = [s for s in config.SERVICES if not s.get("custom")]
    config.SERVICES[:] = builtin + config._custom_services(profile.get("services"))
    config.SERVICE_BY_KEY = {s["key"]: s for s in config.SERVICES}


def _save_custom_service(payload: dict) -> dict:
    """把用户填的名字 + 地址写进 settings.json 的 services 数组。

    写完之后不热改 config（服务表在导入期就固化了），前端刷新页面即可看到新卡片。
    """
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip()
    if not name or not url:
        return {"ok": False, "message": "名称和地址都要填"}
    if len(name) > 24:
        return {"ok": False, "message": "名称最多 24 个字"}
    parsed = urlparse(url if "://" in url else f"http://{url}")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return {"ok": False, "message": "地址写成 http://主机:端口 的形式，例如 http://127.0.0.1:8642"}
    items = [item for item in _custom_items() if str(item.get("name")) != name]
    entry: dict = {"name": name, "url": parsed.geturl()}
    for field in ("type", "health", "start", "cwd", "icon"):
        value = str(payload.get(field) or "").strip()
        if value:
            entry[field] = value
    items.append(entry)
    try:
        profile.set_value("services", items)
        _refresh_custom_services()
    except OSError as exc:
        return {"ok": False, "message": f"写 settings.json 失败：{exc}"}
    return {"ok": True, "message": f"已保存「{name}」，刷新页面后出现", "count": len(items)}


def _delete_custom_service(payload: dict) -> dict:
    name = str(payload.get("name") or "").strip()
    items = [item for item in _custom_items() if str(item.get("name")) != name]
    try:
        profile.set_value("services", items or None)
        _refresh_custom_services()
    except OSError as exc:
        return {"ok": False, "message": f"写 settings.json 失败：{exc}"}
    return {"ok": True, "message": f"已删除「{name}」，刷新页面后生效", "count": len(items)}


def _can_load(service: dict) -> bool:
    """这张卡片点下去能不能"加载"。

    - Ollama 的 load = 把模型压进显存（HTTP），本机和远程都成立；
    - 其它服务的 load = 拉起进程：打包档不替别人启动（profile 铁律），
      远程机器上的进程更管不到 —— 这两种情况下让前端直接开界面，别弹一个注定失败的框。

    注意：这里的 service 是探活结果，不含 start 定义，要去 config 里查原始定义。
    """
    key = service.get("key")
    if _is_disabled(key):
        return False
    if key == "ollama":
        return True
    if not _is_local(service):
        return False
    definition = config.SERVICE_BY_KEY.get(key) or {}
    # 自定义服务是用户自己填的命令（路径在他自己机器上），打包档也照办
    if definition.get("custom"):
        return bool(definition.get("start"))
    return bool(definition.get("start")) and not profile.IS_PORTABLE


def _can_unload(service: dict) -> bool:
    """能不能"卸载"：远程只有 Ollama 的 /api/generate(keep_alive=0) 是有效操作。"""
    key = service.get("key")
    if _is_local(service):
        return True
    return key == "ollama"


def status_payload() -> dict:
    listening = ports.listeners()
    services = probe_all(listening)
    summary = {
        STATUS_ONLINE: sum(1 for s in services if s["status"] == STATUS_ONLINE),
        STATUS_DEGRADED: sum(1 for s in services if s["status"] == STATUS_DEGRADED),
        STATUS_OFFLINE: sum(1 for s in services if s["status"] == STATUS_OFFLINE),
        "total": len(services),
    }
    vram = gpu.snapshot()
    vram["processes"] = _decorate_processes(vram.get("processes") or [])

    # 每个服务自己的显存/内存（卡片左下角那两个数字）
    vram_map = {int(pid): int(size) for pid, size in (vram.get("process_map") or {}).items()}
    ollama_online = any(
        s["key"] == "ollama" and s["status"] != STATUS_OFFLINE for s in services
    )
    loaded_models = actions.ollama_models() if ollama_online else []
    claimed: set[int] = set()
    for service in services:
        service["usage"] = actions.service_usage(
            service, vram_map, loaded_models,
            pid=listening.get(int(service["port"])),
            claimed=claimed,
        )
        service["disabled"] = _is_disabled(service["key"])
        # 停用只保证"控制台不再碰它"，不保证它不会自己回来（别的程序/系统自启拉起）
        service["disabled_but_running"] = bool(
            service["disabled"] and service["status"] != STATUS_OFFLINE
        )
        service["loadable"] = _can_load(service)
        service["unloadable"] = _can_unload(service)

    return {
        "ts": time.time(),
        "version": config.CONSOLE_VERSION,
        "profile": profile.NAME,
        "uptime_s": round(time.time() - STARTED_AT),
        "host": {
            "name": socket.gethostname(),
            "platform": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
        },
        "summary": summary,
        "services": services,
        "vram": vram,
        "memory": memory_payload(),
        "limits": {
            "vram_warn": config.VRAM_WARN,
            "vram_danger": config.VRAM_DANGER,
            "mem_warn": config.MEM_WARN,
            "mem_danger": config.MEM_DANGER,
        },
    }


# ---------------------------------------------------------------- HTTP
class ConsoleHandler(BaseHTTPRequestHandler):
    server_version = f"LocalAIConsole/{config.CONSOLE_VERSION}"
    protocol_version = "HTTP/1.1"

    # -- 响应小工具 ------------------------------------------------
    def _send(self, code: int, body: bytes, content_type: str,
              extra: dict | None = None, cache: str = "no-store") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload: dict, code: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _error(self, code: int, message: str) -> None:
        self._json({"error": message, "code": int(code)}, code)

    # -- 路由 ------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 - http.server 约定
        path = urlparse(self.path).path
        try:
            if path == "/api/status":
                self._json(status_payload())
            elif path == "/api/vram":
                self._json(gpu.snapshot())
            elif path == "/api/memory":
                self._json(memory_payload())
            elif path == "/api/ollama/models":
                self._json(ollama_models_payload())
            elif path == "/api/image/active":
                self._json({"ok": True, "job": imagegen.active()})
            elif path == "/api/image/status":
                query = parse_qs(urlparse(self.path).query)
                self._json(imagegen.status((query.get("id") or [""])[0]))
            elif path == "/api/image/translate/models":
                self._json(imagegen.translate_models())
            elif path == "/api/image/models":
                self._json(imagegen.catalog())
            elif path == "/api/chat/status":
                query = parse_qs(urlparse(self.path).query)
                self._json(chat.status((query.get("id") or [""])[0]))
            elif path == "/api/cloud/providers":
                self._json(cloud.list_providers())
            elif path == "/api/cloud/chat/status":
                query = parse_qs(urlparse(self.path).query)
                self._json(cloud.status((query.get("id") or [""])[0]))
            elif path == "/api/bot/info":
                self._json(bot.info())
            elif path == "/api/bot/models":
                self._json(bot.models())
            elif path == "/api/env":
                self._json(envcheck.report())
            elif path == "/api/setup":
                self._json(setup_wizard.state())
            elif path == "/api/services/presets":
                self._json({"ok": True, "presets": config.SERVICE_PRESETS})
            elif path == "/api/open-link":
                query = parse_qs(urlparse(self.path).query)
                self._json(open_external(unquote((query.get("url") or [""])[0])))
            elif path == "/api/setup/scan":
                self._json(setup_wizard.scan())
            elif path == "/api/fs/roots":
                self._json(setup_wizard.fs_roots())
            elif path == "/api/fs/list":
                query = parse_qs(urlparse(self.path).query)
                self._json(setup_wizard.fs_list(unquote((query.get("path") or [""])[0])))
            elif path == "/api/open-folder":
                query = parse_qs(urlparse(self.path).query)
                self._json(setup_wizard.open_folder((query.get("target") or ["settings"])[0]))
            elif path == "/api/bot/logs":
                query = parse_qs(urlparse(self.path).query)
                self._json(bot.logs((query.get("lines") or ["40"])[0]))
            elif path == "/api/image/file":
                query = parse_qs(urlparse(self.path).query)
                name = unquote((query.get("name") or [""])[0])
                target = imagegen.resolve_image(name)
                if not target:
                    self._error(HTTPStatus.NOT_FOUND, "没有这张图")
                    return
                ctype = "image/png" if target.suffix.lower() == ".png" else "image/jpeg"
                self._send(HTTPStatus.OK, target.read_bytes(), ctype,
                           cache="public, max-age=3600")
            elif path == "/api/gallery":
                query = parse_qs(urlparse(self.path).query)
                try:
                    limit = max(1, min(2000, int((query.get("limit") or ["12"])[0])))
                except ValueError:
                    limit = 12
                try:
                    offset = max(0, int((query.get("offset") or ["0"])[0]))
                except ValueError:
                    offset = 0
                self._json({"images": imagegen.gallery(limit, offset)})
            elif path == "/api/icon":
                self._icon()
            elif path == "/api/health":
                self._json({
                    "ok": True,
                    "service": "local-ai-console",
                    "version": config.CONSOLE_VERSION,
                    "uptime_s": round(time.time() - STARTED_AT),
                })
            elif path.startswith("/api/"):
                self._error(HTTPStatus.NOT_FOUND, f"未知接口 {path}")
            else:
                self._static(path)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # noqa: BLE001 - 接口层兜底，别让一页错误拖死服务
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, f"内部错误：{exc}")

    def _icon(self) -> None:
        """进程图标：?pid= 或 ?path=，统一回 PNG（读不到给占位图）。"""
        query = parse_qs(urlparse(self.path).query)
        path = None
        pid = (query.get("pid") or [""])[0]
        if pid.isdigit():
            path = procs.path_of(int(pid))
        if not path:
            raw = unquote((query.get("path") or [""])[0])
            if raw and os.path.isfile(raw):
                path = raw
        self._send(HTTPStatus.OK, icons.png_for_path(path), "image/png",
                   cache="public, max-age=86400")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            payload = json.loads(raw.decode("utf-8") or "{}") if raw else {}
        except (ValueError, UnicodeDecodeError):
            self._error(HTTPStatus.BAD_REQUEST, "请求体不是合法 JSON")
            return

        try:
            parts = [part for part in path.strip("/").split("/") if part]
            if path == "/api/services/custom":
                self._json(_save_custom_service(payload))
            elif path == "/api/services/custom/delete":
                self._json(_delete_custom_service(payload))
            elif len(parts) == 4 and parts[:2] == ["api", "service"] \
                    and parts[3] in ("disable", "enable"):
                self._json(_set_disabled(parts[2], parts[3] == "disable"))
            elif len(parts) == 4 and parts[:2] == ["api", "service"] \
                    and parts[3] in ("load", "unload"):
                key, action = parts[2], parts[3]
                handler = actions.load_service if action == "load" else actions.unload_service
                result = handler(key)
                result["key"] = key
                self._json(result)
            elif path == "/api/image/generate":
                self._json(imagegen.start(payload))
            elif path == "/api/image/describe":
                image = payload.get("image") or ""
                self._json(imagegen.describe(image))
            elif path == "/api/image/free":
                self._json(imagegen.free_vram())

            elif path == "/api/cloud/providers":
                self._json(cloud.save_provider(payload))
            elif path == "/api/cloud/providers/delete":
                self._json(cloud.delete_provider(payload.get("id") or ""))
            elif path == "/api/cloud/test":
                self._json(cloud.test_provider(payload))
            elif path == "/api/cloud/chat/stream":
                self._json(cloud.start_stream(payload.get("provider") or "",
                                               payload.get("model") or "",
                                               payload.get("messages") or []))
            elif path == "/api/chat":
                self._json(chat.chat(payload.get("model") or "", payload.get("messages") or []))
            elif path == "/api/chat/stream":
                self._json(chat.start_stream(payload.get("model") or "", payload.get("messages") or []))
            elif path == "/api/bot/mode":
                self._json(bot.switch_mode((payload.get("mode") or "").lower()))
            elif path == "/api/bot/model":
                self._json(bot.set_model(
                    payload.get("model") or "",
                    payload.get("source_id") or None,
                    bool(payload.get("dry_run")),
                ))
            elif path == "/api/bot/warm":
                self._json(bot.warm())
            elif path == "/api/bot/clear":
                self._json(bot.clear_history())
            elif path == "/api/bot/cloud":
                self._json(bot.switch_cloud(payload.get("provider") or ""))
            elif path == "/api/setup":
                self._json(setup_wizard.save(payload))
            elif path == "/api/image/translate":
                self._json(imagegen.translate(payload.get("prompt") or "", payload.get("model") or None))

            elif path == "/api/image/workflow":
                self._json(imagegen.build_workflow(payload))
            elif path == "/api/image/zip":
                names = payload.get("names") or []
                if not isinstance(names, list):
                    self._error(HTTPStatus.BAD_REQUEST, "names 必须是数组")
                    return
                data, filename = imagegen.zip_images([str(n) for n in names])
                if not data:
                    self._error(HTTPStatus.NOT_FOUND, "没有可下载的图")
                    return
                self._send(HTTPStatus.OK, data, "application/zip",
                           extra={"Content-Disposition": f'attachment; filename="{filename}"'})
            elif path == "/api/image/delete":
                names = payload.get("names") or []
                if not isinstance(names, list):
                    self._error(HTTPStatus.BAD_REQUEST, "names 必须是数组")
                    return
                self._json(imagegen.delete_images([str(n) for n in names]))
            elif path == "/api/unload":
                keys = payload.get("keys") or []
                if not isinstance(keys, list):
                    self._error(HTTPStatus.BAD_REQUEST, "keys 必须是数组")
                    return
                results = actions.unload_many([str(k) for k in keys])
                self._json({
                    "ok": all(r.get("ok") for r in results),
                    "results": results,
                })
            elif path == "/api/game-mode":
                self._json(actions.game_mode())
            elif path == "/api/ollama/warm":
                model = str(payload.get("model") or "").strip()
                if not model:
                    self._error(HTTPStatus.BAD_REQUEST, "model 不能为空")
                    return
                ctx = payload.get("num_ctx")
                self._json(actions.ollama_warm(model, num_ctx=int(ctx) if ctx else None))
            elif path == "/api/ollama/unload":
                models = payload.get("models") or []
                if not isinstance(models, list):
                    self._error(HTTPStatus.BAD_REQUEST, "models 必须是数组")
                    return
                self._json(actions.ollama_unload([str(m) for m in models]))
            elif path == "/api/bot/verify":
                self._json(bot.verify_model())
            else:
                self._error(HTTPStatus.NOT_FOUND, f"未知接口 {path}")
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # noqa: BLE001
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, f"动作失败：{exc}")

    def _static(self, path: str) -> None:
        rel = "index.html" if path in ("/", "") else unquote(path.lstrip("/"))
        target = (config.WEB_DIR / rel).resolve()
        try:
            target.relative_to(config.WEB_DIR.resolve())
        except ValueError:
            self._error(HTTPStatus.FORBIDDEN, "路径越界")
            return
        if not target.is_file():
            if path in ("/", "/index.html"):
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "找不到 web/index.html")
            else:
                self._error(HTTPStatus.NOT_FOUND, f"找不到 {rel}")
            return
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(HTTPStatus.OK, target.read_bytes(), content_type)

    # -- 日志 ------------------------------------------------------
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        if QUIET:
            return
        stamp = time.strftime("%H:%M:%S")
        sys.stdout.write(f"[{stamp}] {fmt % args}\n")
        sys.stdout.flush()


# ---------------------------------------------------------------- 启动
class ConsoleServer(ThreadingHTTPServer):
    """Windows 上 SO_REUSEADDR 允许同端口重复绑定（老进程悄悄截走请求），
    所以这里显式关掉：端口被占时宁可启动失败，也不要出现两个实例。"""

    allow_reuse_address = False
    daemon_threads = True


BANNER = r"""
  ___  _   _  ____  ____  _____  __     ___   ____
 |_ _|| | | |/ ___||  _ \|_   _| \ \   / / | |  _ \
  | | | | | |\___ \| |_) | | |    \ \ / /| | | | | |
  | | | |_| | ___) |  _ <  | |     \ V / | | | |_| |
 |___| \___/ |____/|_| \_\ |_|      \_/  |_| |____/
"""


def _print_banner(host: str, port: int) -> None:
    url = f"http://{host}:{port}/"
    print(BANNER)
    print(f"  {config.CONSOLE_NAME} v{config.CONSOLE_VERSION} · P0 骨架")
    print(f"  地址   {url}")
    print(f"  服务   " + " / ".join(f"{s['name']}:{s['port']}" for s in config.SERVICES))
    print(f"  显存   {gpu.snapshot()['adapter'] or '未识别'}")
    print("  退出   Ctrl+C（关窗口即退出，不会误杀其它服务）")
    print()


def main(argv: list[str] | None = None) -> int:
    global QUIET
    parser = argparse.ArgumentParser(description="本地 AI 控制台（P0：状态面板 + 显存）")
    parser.add_argument("--host", default=config.CONSOLE_HOST, help="默认 127.0.0.1（只给本机看）")
    parser.add_argument("--port", type=int, default=config.CONSOLE_PORT, help="默认 9000")
    parser.add_argument("--no-browser", action="store_true", help="不要自动开浏览器")
    parser.add_argument("--quiet", action="store_true", help="不打印每条请求日志")
    args = parser.parse_args(argv)
    QUIET = args.quiet

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:  # 非 tty / 老环境
        pass

    try:
        httpd = ConsoleServer((args.host, args.port), ConsoleHandler)
    except OSError as exc:
        print(f"启动失败：端口 {args.port} 起不来 —— {exc}")
        print("多半是已有实例在跑。用端口确认（不要按进程名找）：")
        print(f'  Get-NetTCPConnection -State Listen -LocalPort {args.port}')
        return 1
    httpd.daemon_threads = True

    _print_banner(args.host, args.port)
    url = f"http://{args.host}:{args.port}/"
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n控制台已退出（各服务仍在运行）")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())



























