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
             payload: dict | None = None, timeout: float = 2.0,
             host: str | None = None) -> tuple[int, bytes]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    target = host or config.OLLAMA_HOST
    request = urllib.request.Request(
        f"http://{target}:{port}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read()


def _port_open(port: int, timeout: float = 0.35, host: str = "127.0.0.1") -> bool:
    with socket.socket() as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def _wait_port(port: int, seconds: float, host: str = "127.0.0.1") -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _port_open(port, host=host):
            return True
        time.sleep(0.4)
    return _port_open(port, host=host)



COMFY_PORT = config.COMFY_PORT          # settings.json 可覆盖


def _comfy_free_vram() -> None:
    """准备加载 Ollama 模型前，先让 ComfyUI 吐显存，避免 16GB 撞爆。"""
    if not _port_open(COMFY_PORT, host=config.COMFY_HOST):
        return
    try:
        _request(COMFY_PORT, "/free", "POST",
                 {"unload_models": True, "free_memory": True}, timeout=30,
                 host=config.COMFY_HOST)
        time.sleep(1.0)
    except (OSError, urllib.error.URLError):
        pass
# ---------------------------------------------------------------- Ollama
def ollama_installed(port: int | None = None) -> list[dict]:
    """已安装的模型（/api/tags）。和 /api/ps 不是一回事：
    ps 只列"已经压进显存"的，tags 才是这台机器上到底装了什么。"""
    port = port or config.OLLAMA_PORT
    try:
        code, body = _request(port, "/api/tags", timeout=3.0)
        if code != 200:
            return []
        return json.loads(body.decode("utf-8", "replace")).get("models") or []
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return []


def ollama_models(port: int | None = None) -> list[dict]:
    port = port or config.OLLAMA_PORT
    try:
        code, body = _request(port, "/api/ps", timeout=2.0)
        if code != 200:
            return []
        return json.loads(body.decode("utf-8", "replace")).get("models") or []
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return []


def ollama_warm(model: str, port: int | None = None, num_ctx: int | None = None) -> dict:
    """空 prompt + keep_alive：把模型压进显存，不产生任何推理输出。

    num_ctx 必须和真正使用它的服务一致，否则 Ollama 会先按默认上下文装载，
    第一句话再按新值重装一遍（白等一次加载）。"""
    port = port or config.OLLAMA_PORT
    started = time.time()
    body = {
        "model": model,
        "prompt": "",
        "stream": False,
        "keep_alive": config.OLLAMA_KEEP_ALIVE,
    }
    if num_ctx:
        body["options"] = {"num_ctx": num_ctx}
    code = None
    last_error = None
    # 实测偶发 500（模型正被别的进程加载时），重试一次基本都能过
    for attempt in range(2):
        try:
            code, _ = _request(port, "/api/generate", "POST", body,
                               timeout=config.OLLAMA_LOAD_TIMEOUT)
            if code == 200:
                break
            last_error = f"Ollama 返回 HTTP {code}"
        except (OSError, urllib.error.URLError) as exc:
            last_error = str(exc)
        if attempt == 0:
            time.sleep(3)
    if code != 200:
        return {"ok": False, "message": f"加载 {model} 失败：{last_error}"}
    seconds = round(time.time() - started, 1)
    loaded = next((m for m in ollama_models(port) if m.get("name") == model), None)
    size = round((loaded or {}).get("size_vram", 0) / 1024 ** 3, 1)
    return {
        "ok": True,
        "message": f"{model} 已进显存（{size}G，{seconds}s，保活 {config.OLLAMA_KEEP_ALIVE}）",
    }


def _kill_orphan_runners() -> int:
    """清理「Ollama 已经不认识、但还活着占显存」的 runner 进程。

    实测过：keep_alive=0 之后 /api/ps 已经空了，llama-server.exe 却还占着 4.7GB。
    只在 ps 为空时才动手，避免误杀正在推理的进程。
    """
    try:
        _status, raw = _request(config.OLLAMA_PORT, "/api/ps", "GET", timeout=5)
        payload = json.loads(raw.decode("utf-8"))
        if payload.get("models"):
            return 0
    except (OSError, ValueError, urllib.error.URLError):
        return 0
    killed = 0
    for image in ("llama-server.exe", "ollama_llama_server.exe"):
        try:
            subprocess.run(
                ["taskkill", "/IM", image, "/F"],
                capture_output=True,
                timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            killed += 1
        except (OSError, subprocess.SubprocessError):
            continue
    if killed:
        time.sleep(0.6)
    return killed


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
    # 卸完之后收一下滞留的 runner（它会白占几个 G，而且 /api/ps 看不到）
    orphans = _kill_orphan_runners()
    if not released:
        return {"ok": True, "message": "Ollama 里没有可卸载的模型"
                + (f"，已清理 {orphans} 个滞留进程" if orphans else "")}
    tail = f"，并清理了 {orphans} 个滞留进程" if orphans else ""
    return {"ok": True, "message": f"已卸载 {len(released)} 个模型：{'、'.join(released)}{tail}"}


# ---------------------------------------------------------------- ComfyUI
def comfy_free(port: int, host: str | None = None) -> dict:
    try:
        code, _ = _request(port, "/free", "POST",
                           {"unload_models": True, "free_memory": True}, timeout=15,
                           host=host or config.COMFY_HOST)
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

    is_bat = kind == "bat" or (kind == "spawn" and str(path).lower().endswith((".bat", ".cmd")))
    if is_bat:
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
    if _port_open(port, host=str(service.get("host") or "127.0.0.1")):
        _STARTING.pop(key, None)
        return {"started": False, "message": "已经在运行"}

    # 打包版只做「壳」：别人的机器上不该被我们拉起 ComfyUI / AstrBot 这类本地程序，
    # 那些启动命令写的是我们自己的路径，在别人那儿必然是错的。
    # 自定义服务是用户自己填的命令（路径就在他自己机器上），打包档也照办
    if profile.IS_PORTABLE and not service.get("custom"):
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
    up = _wait_port(port, wait, str(service.get("host") or "127.0.0.1"))
    if up:
        _STARTING.pop(key, None)
        return {"started": True, "message": "已启动并开始监听端口"}
    return {
        "started": True,
        "message": f"已拉起进程（pid {pid}），冷启动中，界面会自己出来",
    }


# ---------------------------------------------------------------- 对外入口
def _pick_default_model() -> str:
    """点 Ollama 卡片时该预热哪个模型。

    自用档：config 里写死的那个（本机固定用它）。
    打包档：**不能写死**——别人的机器上没有 gemma4:long，点一下就是"加载失败"。
    改为：settings.json 的 default_model > /api/tags 里第一个非 embedding 模型。
    返回空串表示这台机器一个对话模型都没有（调用方要给可读的提示）。
    """
    return pick_model()


_EMBED_HINTS = ("embed", "bge-", "e5-", "gte-")


def pick_model(prefer: tuple[str, ...] = (),
               configured_key: str = "default_model") -> str:
    """选一个能用的对话模型：settings 指定 > 关键词偏好 > 第一个非 embedding。

    `prefer` 用来区分用途，例如反推提示词需要视觉模型，就传 ("vision","vl","llava")。
    找不到返回空串，调用方必须给可读提示，不许静默失败。
    """
    configured = str(profile.get(configured_key) or "").strip()
    if configured:
        return configured
    names = [str(m.get("name") or "") for m in ollama_installed()]
    chat = [n for n in names if n and not any(h in n.lower() for h in _EMBED_HINTS)]
    for token in prefer:
        for name in chat:
            if token in name.lower():
                return name
    if not profile.IS_PORTABLE:
        return config.OLLAMA_DEFAULT_MODEL
    return chat[0] if chat else ""


def load_service(key: str) -> dict:
    service = config.SERVICE_BY_KEY.get(key)
    if not service:
        return {"ok": False, "message": f"未知服务 {key}"}

    # 停用中的服务：控制台不再碰它（启用走 /api/service/<key>/enable）
    disabled = {str(item) for item in (profile.get("disabled") or [])}
    if str(key) in disabled:
        return {"ok": False,
                "message": f"「{service.get('name')}」已停用：在卡片上右键 → 启用，再来加载"}

    # 打包版只连接、不启动（ollama 的 load 只是把模型压进显存，不拉新进程，允许）
    if profile.IS_PORTABLE and key != "ollama" and service.get("start"):
        return {"ok": False,
                "message": "打包版只负责发现和连接，不替你启动本机程序；请先自己启动它再刷新"}

    if key in ("ollama", "workbench", "astrbot"):
        _comfy_free_vram()

    if key == "ollama":
        model = _pick_default_model()
        if not model:
            return {"ok": False,
                    "message": "这台机器上还没有对话模型。先 `ollama pull qwen2.5:7b` 之类拉一个，"
                               "或在 settings.json 里用 default_model 指定"}
        return ollama_warm(model, num_ctx=int(profile.get("default_num_ctx") or 0) or None)

    if key in ("workbench", "astrbot"):
        model = (service.get("models") or [None])[0]
        started = _start_if_down(service)
        if model:
            warm_ctx = config.WORKBENCH_NUM_CTX if key == "workbench" else None
            warmed = ollama_warm(model, num_ctx=warm_ctx)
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

    # 自定义服务与其它按端口能找到的：结束它的进程树
    port = int(service["port"])
    host = str(service.get("host") or "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1"):
        return {"ok": False, "message": "这是另一台机器上的服务，本机没法替你停"}
    pid = ports.owner_pid(port)
    if not pid:
        return {"ok": True, "message": f"{service.get('name')} 没在运行"}
    killed = ports.kill_tree(pid)
    if not killed:
        return {"ok": False, "message": "找到进程但结束失败（可能权限不足）"}
    return {"ok": True, "message": f"已停止「{service.get('name')}」（结束 {len(killed)} 个进程）"}


def stop_service(key: str) -> dict:
    """停用用：按端口结束整个进程树，不管它是谁拉起来的。

    和 unload_service 的区别：unload 只释放显存（Ollama 卸模型、ComfyUI 调 /free），
    进程还在；停用要的是"别再跑了"，所以直接结束进程树。
    """
    service = config.SERVICE_BY_KEY.get(key)
    if not service:
        return {"ok": False, "message": f"未知服务 {key}"}
    host = str(service.get("host") or "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1"):
        return {"ok": False, "message": "这是另一台机器上的服务，本机没法替你停"}
    pid = ports.owner_pid(int(service["port"]))
    if not pid:
        return {"ok": True, "message": f"「{service.get('name')}」本来就没在运行"}
    killed = ports.kill_tree(pid)
    if not killed:
        return {"ok": False, "message": "找到进程但结束失败（可能权限不足）"}
    return {"ok": True, "message": f"已停止「{service.get('name')}」（结束 {len(killed)} 个进程）"}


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


def game_mode() -> dict:
    """游戏模式：一次把会抢显存的东西全停掉，只留控制台。

    - Ollama：卸载所有驻留模型（含 QQ 机器人正在用的 9B）
    - ComfyUI：连进程一起关（只 /free 会残留 ~2.2G 上下文）
    - 工作台：卸掉它占的模型

    留着的：控制台本身（几乎不占显存）、QQ 机器人进程（下次有人说话会自己重载模型）。
    """
    results = unload_many(["ollama", "comfyui", "workbench"])
    messages = [str(r.get("message", "")) for r in results if r.get("message")]
    ok = all(bool(r.get("ok")) for r in results)
    return {
        "ok": ok,
        "message": "；".join(messages) if messages else "显存本来就是空的",
        "results": results,
    }


# ---------------------------------------------------------------- 用量归因
# service_usage 的「pid 未提供」哨兵：None 是合法值（= 查过了，没人监听）
_PID_UNKNOWN = object()


def _model_fit(item: dict) -> dict:
    """把一个 /api/ps 条目变成「显存账」：它到底有多少在 GPU 上。

    Ollama 的 size 是模型总大小，size_vram 是真正进了显存的部分，差额就是
    被挤到 CPU/内存里的层。比值 < 1 时生成速度会掉一个数量级，
    所以这里给出三态而不是只报一个数字。
    """
    size = int(item.get("size") or 0)
    vram = int(item.get("size_vram") or 0)
    ratio = (vram / size) if size else 0.0
    state = "gpu" if ratio >= 0.99 else ("partial" if vram > 0 else "cpu")
    return {
        "name": item.get("name"),
        "size": size,
        "size_vram": vram,
        "gpu_ratio": round(ratio, 3),
        "state": state,
        "context_length": item.get("context_length"),
    }


def service_usage(service: dict, vram_map: dict[int, int],
                  loaded_models: list[dict], pid=_PID_UNKNOWN,
                  claimed: set[int] | None = None) -> dict:
    """一个服务现在占了多少显存/内存。

    显存 = 它自己的进程 + 它认领的 Ollama 模型（模型归谁由 config 里的 models 决定）
    内存 = 它监听端口的那个进程的工作集（Ollama 额外算上 llama-server）

    pid 由调用方（status_payload）从监听表里带进来；不带的时候才自己查端口 ——
    「连一个没监听的端口」在 Windows 上要 357 ms，5 个服务加起来就是 1 秒多。
    """
    key = service["key"]
    port = int(service["port"])
    if pid is _PID_UNKNOWN:
        pid = ports.owner_pid(port) if _port_open(port) else None

    # 同一个进程被两张卡认领（内置卡 + 指向同一端口的自定义卡）时不要重复计账：
    # 先到先得，后来的只标「共用」，数字显示 0。
    if claimed is not None and pid:
        if pid in claimed:
            return {"vram_bytes": 0, "ram_bytes": 0, "pids": [pid],
                    "models": [], "loaded": False, "shared": True}
        claimed.add(pid)
    pids = [pid] if pid else []
    by_name = {m.get("name"): m for m in loaded_models}
    names = {n: int(m.get("size_vram") or 0) for n, m in by_name.items()}

    model_bytes = 0
    claimed: list[dict] = []
    if key == "ollama":
        model_bytes = sum(names.values())
        claimed = [_model_fit(by_name[n]) for n in names]
    elif key in ("workbench", "astrbot"):
        for model in service.get("models") or []:
            if model in names:
                model_bytes += names[model]
                claimed.append(_model_fit(by_name[model]))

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










