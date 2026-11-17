#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""服务动作：加载（拉起进程 / 预热模型）、卸载（释放显存 / 停进程）

显存这东西不是每个服务都能「按文件卸载」：
  · Ollama      —— keep_alive=0 让模型退出显存；加载就是空 prompt 预热
  · ComfyUI     —— 官方 /free 接口释放模型和缓存（进程留着）
  · 工作台/机器人 —— 模型其实挂在 Ollama 上，卸载就是卸它们各自那个模型
  · VCClient    —— 没有卸载接口，只能结束进程树（这是唯一释放方式）
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request

import config
import ports
import procs
import profile

# 关键：不能给 DETACHED_PROCESS。批处理里的 for /f、findstr、管道都需要控制台，
# 父进程没有控制台时 Windows 会给每个子命令新开一个可见窗口 —— 就是「关一个来一个」。
# CREATE_NO_WINDOW 给的是一个看不见的控制台，子命令都挂上去，界面不会被刷屏。
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

# 防止「冷启动中重复点击」拉出一堆实例抢端口
STARTING_TTL = 180
_STARTING: dict[str, dict] = {}


# ---------------------------------------------------------------- HTTP 小工具
def _request(port: int, path: str, method: str = "GET",
             payload: dict | None = None, timeout: float = 2.0) -> tuple[int, bytes]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read()


def _port_open(port: int, timeout: float = 0.35) -> bool:
    with socket.socket() as sock:
        sock.settimeout(timeout)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _wait_port(port: int, seconds: float) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _port_open(port):
            return True
        time.sleep(0.4)
    return _port_open(port)



COMFY_PORT = 8188


def _comfy_free_vram() -> None:
    """准备加载 Ollama 模型前，先让 ComfyUI 吐显存，避免 16GB 撞爆。"""
    if not _port_open(COMFY_PORT):
        return
    try:
        _request(COMFY_PORT, "/free", "POST",
                 {"unload_models": True, "free_memory": True}, timeout=30)
        time.sleep(1.0)
    except (OSError, urllib.error.URLError):
        pass
# ---------------------------------------------------------------- Ollama
def ollama_models(port: int | None = None) -> list[dict]:
    port = port or config.OLLAMA_PORT
    try:
        code, body = _request(port, "/api/ps", timeout=2.0)
        if code != 200:
            return []
        return json.loads(body.decode("utf-8", "replace")).get("models") or []
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return []


def ollama_warm(model: str, port: int | None = None) -> dict:
    """空 prompt + keep_alive：把模型压进显存，不产生任何推理输出。"""
    port = port or config.OLLAMA_PORT
    started = time.time()
    try:
        code, _ = _request(port, "/api/generate", "POST", {
            "model": model,
            "prompt": "",
            "stream": False,
            "keep_alive": config.OLLAMA_KEEP_ALIVE,
        }, timeout=config.OLLAMA_LOAD_TIMEOUT)
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"加载 {model} 失败：{exc}"}
    if code != 200:
        return {"ok": False, "message": f"Ollama 返回 HTTP {code}"}
    seconds = round(time.time() - started, 1)
    loaded = next((m for m in ollama_models(port) if m.get("name") == model), None)
    size = round((loaded or {}).get("size_vram", 0) / 1024 ** 3, 1)
    return {
        "ok": True,
        "message": f"{model} 已进显存（{size}G，{seconds}s，保活 {config.OLLAMA_KEEP_ALIVE}）",
    }


def ollama_unload(models: list[str], port: int | None = None) -> dict:
    port = port or config.OLLAMA_PORT
    released = []
    for name in models:
        try:
            _request(port, "/api/generate", "POST", {
                "model": name,
                "prompt": "",
                "stream": False,
                "keep_alive": 0,
            }, timeout=config.OLLAMA_UNLOAD_TIMEOUT)
            released.append(name)
        except (OSError, urllib.error.URLError):
            continue
    if not released:
        return {"ok": True, "message": "Ollama 里没有可卸载的模型"}
    return {"ok": True, "message": f"已卸载 {len(released)} 个模型：{'、'.join(released)}"}


# ---------------------------------------------------------------- ComfyUI
def comfy_free(port: int) -> dict:
    try:
        code, _ = _request(port, "/free", "POST",
                           {"unload_models": True, "free_memory": True}, timeout=15)
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"ComfyUI /free 失败：{exc}"}
    if code >= 400:
        return {"ok": False, "message": f"ComfyUI /free 返回 HTTP {code}"}
    return {"ok": True, "message": "ComfyUI 已卸载模型并清空缓存"}


# ---------------------------------------------------------------- 进程
def _spawn(spec: dict) -> int | None:
    kind = spec.get("kind", "exe")
    path = spec["path"]
    env = os.environ.copy()
    env.update({k: str(v) for k, v in (spec.get("env") or {}).items()})

    if kind == "bat":
        args = ["cmd.exe", "/c", path]
    else:
        args = [path] + list(spec.get("args") or [])

    log_path = spec.get("log")
    handle = None
    try:
        if log_path:
            os.makedirs(os.path.dirname(log_path), exist_ok=True)
            handle = open(log_path, "ab", buffering=0)
            stdout = handle
            stderr = subprocess.STDOUT
        else:
            stdout = subprocess.DEVNULL
            stderr = subprocess.DEVNULL

        process = subprocess.Popen(
            args,
            cwd=spec.get("cwd") or os.path.dirname(path),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
        return process.pid
    except OSError:
        return None
    finally:
        if handle:
            handle.close()  # 子进程已复制句柄，父进程关掉自己的



def _pid_alive(pid: int) -> bool:
    """Windows: 进程是否还活着（用于判断启动保护能不能清掉）。"""
    if not pid:
        return False
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except (OSError, ValueError):
        return False

def _start_if_down(service: dict) -> dict:
    port = int(service["port"])
    key = service["key"]
    if _port_open(port):
        _STARTING.pop(key, None)
        return {"started": False, "message": "已经在运行"}

    # 打包版只做「壳」：别人的机器上不该被我们拉起 ComfyUI / AstrBot 这类本地程序，
    # 那些启动命令写的是我们自己的路径，在别人那儿必然是错的。
    if profile.IS_PORTABLE:
        return {
            "started": False,
            "message": "打包版不替你启动本机程序：请自己启动它，然后点刷新",
        }

    now = time.time()
    last = _STARTING.get(key)
    if last and now - last.get("ts", 0) < STARTING_TTL:
        if _pid_alive(last.get("pid", 0)):
            return {
                "started": False,
                "message": "已经在启动中了（冷启动约 1 分钟），别重复点，界面会自动出来",
            }
        _STARTING.pop(key, None)  # 进程已经没了，别拦着重新启动

    spec = service.get("start")
    if not spec:
        return {"started": False, "message": "这个服务没有配置启动命令"}

    for path in (spec.get("env") or {}).values():
        if isinstance(path, str) and path.lower().endswith(("tmp", "temp")):
            os.makedirs(path, exist_ok=True)

    pid = _spawn(spec)
    if not pid:
        return {"started": False, "message": "启动失败：命令没能执行"}
    _STARTING[key] = {"ts": now, "pid": pid}

    wait = float(spec.get("wait", 3))
    up = _wait_port(port, wait)
    if up:
        _STARTING.pop(key, None)
        return {"started": True, "message": "已启动并开始监听端口"}
    return {
        "started": True,
        "message": f"已拉起进程（pid {pid}），冷启动中，界面会自己出来",
    }


# ---------------------------------------------------------------- 对外入口
def load_service(key: str) -> dict:
    service = config.SERVICE_BY_KEY.get(key)
    if not service:
        return {"ok": False, "message": f"未知服务 {key}"}

    # 打包版只连接、不启动（ollama 的 load 只是把模型压进显存，不拉新进程，允许）
    if profile.IS_PORTABLE and key != "ollama" and service.get("start"):
        return {"ok": False,
                "message": "打包版只负责发现和连接，不替你启动本机程序；请先自己启动它再刷新"}

    if key in ("ollama", "workbench", "astrbot"):
        _comfy_free_vram()

    if key == "ollama":
        return ollama_warm(config.OLLAMA_DEFAULT_MODEL)

    if key in ("workbench", "astrbot"):
        model = (service.get("models") or [None])[0]
        started = _start_if_down(service)
        if model:
            warmed = ollama_warm(model)
            if warmed.get("ok"):
                warmed["message"] = f"{started['message']}；{warmed['message']}"
                return warmed
        return {"ok": True, "message": started["message"]}

    if key == "comfyui":
        started = _start_if_down(service)
        if started["started"]:
            return {
                "ok": True,
                "message": "ComfyUI 已拉起（冷启动约 1 分钟，右侧会自动出现界面）",
            }
        return {"ok": True, "message": started["message"]}

    if key == "vcclient":
        started = _start_if_down(service)
        if started["started"]:
            return {"ok": True, "message": "VCClient 已拉起（约 10 秒后可用）"}
        return {"ok": True, "message": started["message"]}

    return {"ok": False, "message": "这个服务还不支持加载"}


def unload_service(key: str) -> dict:
    service = config.SERVICE_BY_KEY.get(key)
    if not service:
        return {"ok": False, "message": f"未知服务 {key}"}
    _STARTING.pop(key, None)  # 停掉之后允许马上重新启动

    if key == "ollama":
        return ollama_unload([m.get("name") for m in ollama_models() if m.get("name")])

    if key == "workbench":
        models = list(service.get("models") or [])
        loaded = {m.get("name") for m in ollama_models()}
        targets = [m for m in models if m in loaded]
        if not targets:
            return {"ok": True, "message": "它用的模型不在显存里"}
        return ollama_unload(targets)

    if key == "astrbot":
        # 只卸模型不够：AstrBot 进程还在，QQ 机器人会继续回复。
        # 先停整个进程树（连带 QQ 适配器），再把 9B/4B 都踢出显存。
        port = int(service["port"])
        pid = ports.owner_pid(port)
        killed = ports.kill_tree(pid) if pid else []
        models = list(service.get("models") or [])
        loaded = {m.get("name") for m in ollama_models()}
        targets = [m for m in models if m in loaded]
        unloaded = ollama_unload(targets) if targets else {"ok": True, "message": "模型本来就不在显存里"}
        parts = []
        parts.append("已停止 AstrBot（结束 %d 个进程）" % len(killed) if killed else "AstrBot 本来就没在运行")
        parts.append(unloaded.get("message") or "")
        return {"ok": True, "message": "；".join(p for p in parts if p)}

    if key == "comfyui":
        port = int(service["port"])
        if not _port_open(port):
            return {"ok": True, "message": "ComfyUI 没在运行，显存本来就是空的"}
        comfy_free(port)
        pid = ports.owner_pid(port)
        killed = ports.kill_tree(pid) if pid else []
        if not killed:
            return {"ok": False, "message": "模型已卸，但 ComfyUI 进程没关掉"}
        return {"ok": True, "message": "ComfyUI 已关闭，模型和进程上下文一起释放"}

    if key == "vcclient":
        pid = ports.owner_pid(int(service["port"]))
        if not pid:
            return {"ok": True, "message": "VCClient 没在运行"}
        killed = ports.kill_tree(pid)
        if not killed:
            return {"ok": False, "message": "找到进程但结束失败（可能权限不足）"}
        return {"ok": True, "message": f"已停止 VCClient（结束 {len(killed)} 个进程）"}

    return {"ok": False, "message": "这个服务还不支持卸载"}


def unload_many(keys: list[str]) -> list[dict]:
    results = []
    for key in keys:
        try:
            result = unload_service(key)
        except Exception as exc:  # noqa: BLE001 - 单个失败不影响其它
            result = {"ok": False, "message": f"{key} 卸载出错：{exc}"}
        result["key"] = key
        results.append(result)
    return results


# ---------------------------------------------------------------- 用量归因
def service_usage(service: dict, vram_map: dict[int, int],
                  loaded_models: list[dict]) -> dict:
    """一个服务现在占了多少显存/内存。

    显存 = 它自己的进程 + 它认领的 Ollama 模型（模型归谁由 config 里的 models 决定）
    内存 = 它监听端口的那个进程的工作集（Ollama 额外算上 llama-server）
    """
    key = service["key"]
    port = int(service["port"])
    pid = ports.owner_pid(port) if _port_open(port) else None
    pids = [pid] if pid else []
    names = {m.get("name"): int(m.get("size_vram") or 0) for m in loaded_models}

    model_bytes = 0
    claimed: list[dict] = []
    if key == "ollama":
        model_bytes = sum(names.values())
        claimed = [{"name": n, "size_vram": s} for n, s in names.items()]
    elif key in ("workbench", "astrbot"):
        for model in service.get("models") or []:
            if model in names:
                model_bytes += names[model]
                claimed.append({"name": model, "size_vram": names[model]})

    process_vram = sum(vram_map.get(p, 0) for p in pids)
    ram = sum(procs.working_set_bytes(p) or 0 for p in pids)

    if key == "ollama":
        # Ollama 的显存和内存分散在 ollama.exe / llama-server.exe 里
        extra = [p for p in procs.related_pids(config.OLLAMA_PROCESS_NAMES) if p not in pids]
        process_vram += sum(vram_map.get(p, 0) for p in extra)
        ram += sum(procs.working_set_bytes(p) or 0 for p in extra)
        pids += extra

    # Ollama 的「进程显存」和「模型 size_vram」说的是同一块显存，取大的那个，
    # 否则会把 5.5G 算成 11G（进程榜和模型榜各算一遍）
    vram_bytes = process_vram + model_bytes
    if key == "ollama":
        vram_bytes = max(process_vram, model_bytes)

    return {
        "vram_bytes": int(vram_bytes),
        "ram_bytes": int(ram),
        "pids": pids,
        "models": claimed,
        "loaded": bool(vram_bytes),
    }





