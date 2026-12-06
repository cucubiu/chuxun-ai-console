#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生图任务：ComfyUI 工作流 + 后台队列

工作流与踩坑结论来自工作台（D:\\AI\\agent\\server.py 的 generate_image），这里重写成
独立模块，给控制台用：
  · Z-Image Turbo：8 步、cfg 1，默认引擎
  · SDXL Juggernaut：24 步，写实向
  · 高清修复走潜空间放大，像素上限 1536×1536（gfx1030 超了会原生崩）
  · 出图前先卸 Ollama 模型；出图后让 ComfyUI 释放缓存，避免之后加载 9B 撞爆 16GB
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import ctypes
from ctypes import wintypes

import cloud
import config

import actions
import profile

COMFY = f"http://{config.COMFY_HOST}:{config.COMFY_PORT}"
OLLAMA = f"http://{config.OLLAMA_HOST}:{config.OLLAMA_PORT}"
OUTPUT_DIR = Path(r"D:\AI\ComfyUI\output")  # 自用默认；portable 档用 output_dir() 取 settings


def output_dir() -> Path:
    """ComfyUI 的 output 目录。打包档由 settings.json 的 comfyui_output 指定——
    别人的 ComfyUI 不会装在我们的 D:\\AI 下面，不配置的话画廊永远是空的。"""
    custom = profile.get("comfyui_output")
    return Path(str(custom)) if custom else OUTPUT_DIR

HIRES_MAX_PIXELS = 1536 * 1536
SDXL_NEG = ("lowres, blurry, bad anatomy, extra fingers, extra limbs, watermark, text, "
            "signature, jpeg artifacts, oversaturated")

JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
_last_engine = {"name": None}


# ---------------------------------------------------------------- HTTP
def _request(url: str, payload: dict | None = None, timeout: float = 20) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}


def _comfy_post(path: str, payload: dict, timeout: float = 60) -> dict:
    return _request(COMFY + path, payload, timeout)


def _comfy_get(path: str, timeout: float = 20) -> dict:
    return _request(COMFY + path, None, timeout)


def comfy_alive(timeout: float = 3) -> bool:
    try:
        with urllib.request.urlopen(COMFY + "/system_stats", timeout=timeout) as resp:
            resp.read(64)
        return True
    except (OSError, urllib.error.URLError):
        return False


def comfy_free() -> None:
    try:
        _comfy_post("/free", {"unload_models": True, "free_memory": True}, timeout=30)
    except (OSError, urllib.error.URLError):
        pass


# ---------------------------------------------------------------- 模型
def pick_zimage():
    try:
        unet = _comfy_get("/object_info/UNETLoader")["UNETLoader"]["input"]["required"]["unet_name"][0]
        clip = _comfy_get("/object_info/CLIPLoader")["CLIPLoader"]["input"]["required"]["clip_name"][0]
        vae = _comfy_get("/object_info/VAELoader")["VAELoader"]["input"]["required"]["vae_name"][0]
    except (OSError, urllib.error.URLError, KeyError, IndexError, TypeError):
        return None
    if "z_image_turbo_bf16.safetensors" not in unet:
        return None
    if "qwen_3_4b.safetensors" not in clip:
        return None
    if "ae.safetensors" not in vae:
        return None
    return ("z_image_turbo_bf16.safetensors", "qwen_3_4b.safetensors", "ae.safetensors")


def pick_checkpoint(preferred: str | None = None) -> str:
    try:
        info = _comfy_get("/object_info/CheckpointLoaderSimple")
        names = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        if preferred and preferred in names:
            return preferred
        for pref in ("Juggernaut-XL_v9.safetensors", "sd_xl_base_1.0.safetensors"):
            if pref in names:
                return pref
        return names[0] if names else ""
    except (OSError, urllib.error.URLError, KeyError, IndexError, TypeError):
        return ""


def catalog() -> dict:
    """前端下拉用：这台 ComfyUI 上真正可用的引擎和 checkpoint（现问，不猜）。"""
    if not comfy_alive():
        return {
            "ok": False,
            "message": "ComfyUI 没在运行",
            "engines": {"zimage": False, "sdxl": False},
            "checkpoints": [],
            "output_dir": str(output_dir()),
        }
    try:
        info = _comfy_get("/object_info/CheckpointLoaderSimple")
        checkpoints = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0] or []
    except (OSError, urllib.error.URLError, KeyError, IndexError, TypeError):
        checkpoints = []
    return {
        "ok": True,
        "engines": engines_available(),
        "checkpoints": list(checkpoints),
        "default": pick_checkpoint(),
        "output_dir": str(output_dir()),
    }


def engines_available() -> dict:
    zi = pick_zimage() if comfy_alive() else None
    ck = pick_checkpoint() if comfy_alive() else ""
    return {"zimage": bool(zi), "sdxl": bool(ck)}


# ---------------------------------------------------------------- 工作流
def _r8(value: float) -> int:
    return max(64, int(round(float(value) / 8.0) * 8))


def _hires_dims(w: int, h: int, scale: float) -> tuple[int, int]:
    W, H = _r8(w * scale), _r8(h * scale)
    if W * H > HIRES_MAX_PIXELS:
        k = (HIRES_MAX_PIXELS / float(W * H)) ** 0.5
        W, H = _r8(W * k), _r8(H * k)
    return max(_r8(w), W), max(_r8(h), H)


def _wf_sdxl(ckpt: str, prompt: str, w: int, h: int, seed: int,
             hires: bool = True, scale: float = 1.5, denoise: float = 0.45, steps: int = 24):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": SDXL_NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "dpmpp_2m",
            "scheduler": "karras", "denoise": 1.0, "model": ["4", 0],
            "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "console-sdxl", "images": ["8", 0]}},
    }
    out_w, out_h = w, h
    if hires:
        out_w, out_h = _hires_dims(w, h, scale)
        wf["10"] = {"class_type": "LatentUpscale", "inputs": {
            "upscale_method": "bislerp", "width": out_w, "height": out_h,
            "crop": "disabled", "samples": ["3", 0]}}
        wf["11"] = {"class_type": "KSampler", "inputs": {
            "seed": (seed + 1) % 2147483647, "steps": max(12, steps // 2), "cfg": 6.0,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": denoise,
            "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
            "latent_image": ["10", 0]}}
        wf["8"]["inputs"]["samples"] = ["11", 0]
    return wf, out_w, out_h


def _wf_zimage(unet: str, clip: str, vae: str, prompt: str, w: int, h: int, seed: int,
               hires: bool = True, scale: float = 1.5, denoise: float = 0.4, steps: int = 8):
    wf = {
        "30": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "lumina2", "device": "default"}},
        "29": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "28": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "27": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["30", 0]}},
        "33": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["27", 0]}},
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "11": {"class_type": "ModelSamplingAuraFlow", "inputs": {"shift": 3, "model": ["28", 0]}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": steps, "cfg": 1.0, "sampler_name": "res_multistep",
            "scheduler": "simple", "denoise": 1.0, "model": ["11", 0],
            "positive": ["27", 0], "negative": ["33", 0], "latent_image": ["13", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["29", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "console-zimage", "images": ["8", 0]}},
    }
    # ROCm 上 fp32 VAE 单次卷积过长会触发 TDR（驱动重置）；分块解码避开长 kernel。
    # 设 COMFY_TILED_VAE=0 可退回整图解码。
    if os.environ.get("COMFY_TILED_VAE", "1") != "0":
        wf["8"] = {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": ["3", 0], "vae": ["29", 0],
            "tile_size": 512, "overlap": 64,
            "temporal_size": 64, "temporal_overlap": 8}}
    out_w, out_h = w, h
    if hires:
        out_w, out_h = _hires_dims(w, h, scale)
        wf["20"] = {"class_type": "LatentUpscale", "inputs": {
            "upscale_method": "bislerp", "width": out_w, "height": out_h,
            "crop": "disabled", "samples": ["3", 0]}}
        wf["21"] = {"class_type": "KSampler", "inputs": {
            "seed": (seed + 1) % 2147483647, "steps": max(6, steps - 2), "cfg": 1.0,
            "sampler_name": "res_multistep", "scheduler": "simple", "denoise": denoise,
            "model": ["11", 0], "positive": ["27", 0], "negative": ["33", 0],
            "latent_image": ["20", 0]}}
        wf["8"]["inputs"]["samples"] = ["21", 0]
    return wf, out_w, out_h



# ---------------------------------------------------------------- 反推提示词
VISION_HINTS = ("vision", "vl", "llava", "heretic")


def vision_model() -> str:
    """反推提示词要视觉模型：settings.vision_model > 名字里带 vision/vl/llava > 第一个对话模型。

    原来写死 qwen3.5:9b，那个模型早就删了，反推功能一直是坏的（2026-12-06 修）。
    """
    return actions.pick_model(VISION_HINTS, "vision_model")
DESCRIBE_PROMPT = (
    "You are a prompt engineer. Look at this image and write ONE English text-to-image prompt "
    "that would recreate it. Cover: subject, appearance, clothing, scene, lighting, style, camera. "
    "Return only the prompt in one paragraph, no explanations, no quotes."
)


def describe(image_base64: str) -> dict:
    """图片 → 英文提示词（用本机视觉模型）。先让 ComfyUI 让出显存。"""
    model = vision_model()
    if not model:
        return {"ok": False,
                "message": "这台机器上没有可用的对话模型，反推需要能看图的模型（如 qwen3-vl / llava）"}
    if not image_base64:
        return {"ok": False, "message": "没有收到图片"}
    if "," in image_base64[:100]:          # 容忍 data URL
        image_base64 = image_base64.split(",", 1)[1]

    if comfy_alive(2):
        comfy_free()

    payload = {
        "model": model,
        "stream": False,
        "messages": [{
            "role": "user",
            "content": DESCRIBE_PROMPT,
            "images": [image_base64],
        }],
        "options": {"temperature": 0.2},
    }
    try:
        response = _request(OLLAMA + "/api/chat", payload, timeout=240)
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"调用视觉模型失败：{exc}"}

    content = ((response.get("message") or {}).get("content") or "").strip()
    if not content:
        return {"ok": False, "message": "模型没有输出"}
    content = content.strip().strip('"').strip("'").strip("`").strip()
    first = content.split("\n\n")[0].strip()
    return {"ok": True, "prompt": first or content, "model": model}

def free_vram() -> dict:
    """手动让 ComfyUI 释放模型和缓存（准备切回聊天/变声时用）。"""
    if not comfy_alive(2):
        return {"ok": True, "message": "ComfyUI 没在运行"}
    comfy_free()
    _last_engine["name"] = None
    return {"ok": True, "message": "ComfyUI 已释放模型和显存缓存"}
# ---------------------------------------------------------------- 任务
def _update(job: dict, **fields) -> None:
    with LOCK:
        job.update(fields)
        job["updated"] = time.time()


def _free_ollama_vram(job: dict) -> None:
    models = actions.ollama_models()
    names = [m.get("name") for m in models if m.get("name")]
    if not names:
        return
    _update(job, message="先把 Ollama 的模型请出显存…")
    actions.ollama_unload(names)
    # 等它真的卸载完，别只睡两秒就提交
    for _ in range(20):
        if not actions.ollama_models():
            break
        time.sleep(1)


def _ensure_comfy(job: dict) -> bool:
    if comfy_alive(2):
        return True
    if profile.IS_PORTABLE:
        # 打包版不拉别人的 ComfyUI：别在这里等 4 分钟，直接说清楚
        _update(job, state="error",
                message="ComfyUI 没在运行。打包版不替你启动它——请先自己启动 ComfyUI 再试")
        return False
    _update(job, message="启动 ComfyUI（冷启动约 1 分钟）…")
    actions.load_service("comfyui")
    deadline = time.time() + 240
    while time.time() < deadline:
        if comfy_alive(2):
            return True
        time.sleep(2)
    return False


def _submit_and_wait(wf: dict, job: dict, timeout: float = 420) -> tuple[str | None, str | None]:
    response = _comfy_post("/prompt", {"prompt": wf})
    prompt_id = response.get("prompt_id")
    if not prompt_id:
        return None, f"ComfyUI 拒绝了任务：{json.dumps(response, ensure_ascii=False)[:300]}"

    started = time.time()
    last_check = started
    dead = 0
    while time.time() - started < timeout:
        time.sleep(1.5)
        try:
            history = _comfy_get(f"/history/{prompt_id}")
        except (OSError, urllib.error.URLError):
            history = {}

        if prompt_id in history:
            outputs = history[prompt_id].get("outputs", {})
            for node in outputs.values():
                for image in node.get("images", []):
                    return image.get("filename"), None
            return None, "画完了但没拿到文件名（去 output 目录看看）"

        elapsed = time.time() - started
        message = f"生成中… {elapsed:.0f}s"
        try:
            queue = _comfy_get("/queue", timeout=5)
            running = queue.get("queue_running") or []
            pending = [item[1] for item in (queue.get("queue_pending") or []) if len(item) > 1]
            if prompt_id in pending:
                message = f"排队中… 前面还有 {pending.index(prompt_id) + 1} 个"
            elif running:
                message = f"生成中… {elapsed:.0f}s"
        except (OSError, urllib.error.URLError, ValueError):
            pass
        _update(job, elapsed=round(elapsed, 1), message=message)
        if time.time() - last_check > 15:
            last_check = time.time()
            dead = 0 if comfy_alive(2) else dead + 1
            if dead >= 2:
                return None, "ComfyUI 中途崩了（多半是显存不够）。把分辨率调小一档再试。"
    return None, f"等了 {timeout:.0f} 秒还没画完"


def _run_job(job: dict, params: dict) -> None:
    try:
        _update(job, state="running", message="准备中…")
        _free_ollama_vram(job)

        if not _ensure_comfy(job):
            _update(job, state="error", message="ComfyUI 没能启动（看 D:\\AI\\console\\logs\\comfyui.log）")
            return

        engines = engines_available()
        engine = params["engine"]
        if engine == "auto":
            engine = "zimage" if engines["zimage"] else ("sdxl" if engines["sdxl"] else "")
        if engine == "zimage" and not engines["zimage"]:
            _update(job, state="error", message="Z-Image 模型不全（需要 z_image_turbo_bf16 / qwen_3_4b / ae）")
            return
        if engine == "sdxl" and not engines["sdxl"]:
            _update(job, state="error", message="checkpoints 里没有可用的 SDXL 模型")
            return
        if not engine:
            _update(job, state="error", message="既没有 Z-Image 也没有 SDXL 模型")
            return

        if _last_engine["name"] != engine:
            _update(job, message="清空 ComfyUI 旧缓存…")
            comfy_free()
        _last_engine["name"] = engine

        if engine == "zimage":
            unet, clip, vae = pick_zimage()
            wf, out_w, out_h = _wf_zimage(
                unet, clip, vae, params["prompt"], params["width"], params["height"],
                params["seed"], params["hires"])
            label = "Z-Image Turbo"
        else:
            wf, out_w, out_h = _wf_sdxl(
                pick_checkpoint(params.get("checkpoint")), params["prompt"],
                params["width"], params["height"],
                params["seed"], params["hires"])
            label = "SDXL"

        _update(job, engine=engine, size=f"{out_w}×{out_h}", message="排队中…")
        filename, error = _submit_and_wait(wf, job)
        if error:
            _update(job, state="error", message=error)
            return

        _update(
            job,
            state="done",
            image=filename,
            message=f"完成：{label} · {out_w}×{out_h}"
                    + ("（含高清修复）" if params["hires"] else "")
                    + f" · {job.get('elapsed', 0):.0f}s",
            finished=time.time(),
        )
    except Exception as exc:  # noqa: BLE001 - 任务线程兜底
        _update(job, state="error", message=f"出错：{exc}")


def start(payload: dict) -> dict:
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "message": "提示词不能为空"}

    try:
        width = int(payload.get("width") or 1024)
        height = int(payload.get("height") or 1024)
    except (TypeError, ValueError):
        width = height = 1024
    width = max(512, min(1216, _r8(width)))
    height = max(512, min(1216, _r8(height)))
    if width * height > 1024 * 1024:
        scale = ((1024 * 1024) / float(width * height)) ** 0.5
        width, height = _r8(width * scale), _r8(height * scale)

    seed = payload.get("seed")
    try:
        seed = int(seed) if seed not in (None, "", 0) else 0
    except (TypeError, ValueError):
        seed = 0
    seed = seed or int(time.time() * 1000) % 2147483647

    params = {
        "prompt": prompt,
        "width": width,
        "height": height,
        "engine": (payload.get("engine") or "auto").lower(),
        "checkpoint": (payload.get("checkpoint") or "").strip(),
        "hires": bool(payload.get("hires", True)),
        "seed": seed,
    }

    with LOCK:
        for job in JOBS.values():
            if job["state"] in ("queued", "running"):
                return {"ok": False, "message": f"还有一个任务在跑（{job['params']['prompt'][:24]}…）"}
        job_id = uuid.uuid4().hex[:10]
        job = {
            "id": job_id,
            "state": "queued",
            "message": "排队中…",
            "params": params,
            "created": time.time(),
            "updated": time.time(),
            "elapsed": 0,
            "image": None,
        }
        JOBS[job_id] = job

    threading.Thread(target=_run_job, args=(job, params), daemon=True).start()
    return {"ok": True, "id": job_id, "job": public(job)}


def public(job: dict) -> dict:
    return {
        "id": job["id"],
        "state": job["state"],
        "message": job.get("message"),
        "image": job.get("image"),
        "url": f"/api/image/file?name={job['image']}" if job.get("image") else None,
        "elapsed": job.get("elapsed", 0),
        "engine": job.get("engine"),
        "size": job.get("size"),
        "params": {k: v for k, v in job["params"].items() if k != "prompt"},
    }



def active() -> dict | None:
    """当前正在跑/排队的任务（刷新页面后也能接上）。"""
    with LOCK:
        for job in JOBS.values():
            if job["state"] in ("queued", "running"):
                return public(job)
    return None

def status(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        return {"ok": False, "message": "没有这个任务"}
    return {"ok": True, "job": public(job)}


def gallery(limit: int = 12, offset: int = 0) -> list[dict]:
    try:
        files = [p for p in output_dir().iterdir() if p.suffix.lower() in (".png", ".jpg", ".webp")]
    except OSError:
        return []
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for path in files[max(0, offset):max(0, offset) + limit]:
        stat = path.stat()
        out.append({
            "name": path.name,
            "url": f"/api/image/file?name={path.name}",
            "mtime": stat.st_mtime,
            "size": stat.st_size,
        })
    return out




# ---------------------------------------------------------------- 回收站
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", ctypes.c_wchar_p),
        ("pTo", ctypes.c_wchar_p),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


def _recycle(paths: list[Path]) -> bool:
    """把文件丢进 Windows 回收站（FOF_ALLOWUNDO），失败返回 False。"""
    if not paths:
        return False
    try:
        joined = "\0".join(str(p) for p in paths) + "\0\0"
        buffer = ctypes.create_unicode_buffer(joined, len(joined) + 1)
        operation = _SHFILEOPSTRUCTW()
        operation.wFunc = 3              # FO_DELETE
        operation.pFrom = ctypes.cast(buffer, ctypes.c_wchar_p)
        operation.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO|NOCONFIRMATION|SILENT|NOERRORUI
        result = _shell32.SHFileOperationW(ctypes.byref(operation))
        return result == 0 and not operation.fAnyOperationsAborted
    except (OSError, ValueError):
        return False

def delete_images(names: list[str]) -> dict:
    """删除 output 目录里的图：优先丢进 Windows 回收站，失败才直接删。"""
    targets, failed = [], []
    for name in names:
        path = resolve_image(name)
        if not path or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            failed.append(name)
            continue
        targets.append(path)

    deleted = []
    if targets:
        if _recycle(targets):
            deleted = [path.name for path in targets]
        else:
            for path in targets:
                try:
                    path.unlink()
                    deleted.append(path.name)
                except OSError:
                    failed.append(path.name)

    if not deleted:
        return {"ok": False, "message": "没有删掉任何文件", "deleted": [], "failed": failed}
    message = f"已删除 {len(deleted)} 张图（Windows 回收站）"
    if failed:
        message += f"，{len(failed)} 张失败"
    return {"ok": True, "message": message, "deleted": deleted, "failed": failed}

def resolve_image(name: str) -> Path | None:
    """只允许 output 目录下的文件，防目录穿越。"""
    if not name or "/" in name or "\\" in name or ".." in name:
        return None
    path = (output_dir() / name).resolve()
    try:
        path.relative_to(output_dir().resolve())
    except ValueError:
        return None
    return path if path.is_file() else None








ZIMAGE_DEFAULT = ("z_image_turbo_bf16.safetensors", "qwen_3_4b.safetensors", "ae.safetensors")
SDXL_DEFAULT = "Juggernaut-XL_v9.safetensors"


def build_workflow(payload: dict) -> dict:
    """把当前表单参数变成 ComfyUI 工作流（API 格式），不执行、不需要 ComfyUI 在线。"""
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "message": "提示词不能为空"}
    try:
        width = int(payload.get("width") or 1024)
        height = int(payload.get("height") or 1024)
    except (TypeError, ValueError):
        width = height = 1024
    width = max(512, min(1216, _r8(width)))
    height = max(512, min(1216, _r8(height)))
    if width * height > 1024 * 1024:
        scale = ((1024 * 1024) / float(width * height)) ** 0.5
        width, height = _r8(width * scale), _r8(height * scale)

    try:
        seed = int(payload.get("seed") or 0)
    except (TypeError, ValueError):
        seed = 0
    seed = seed or (int(time.time() * 1000) % 2147483647)
    engine = (payload.get("engine") or "auto").lower()
    if engine == "auto":
        engine = "zimage"
    hires = bool(payload.get("hires", True))

    if engine == "sdxl":
        workflow, out_w, out_h = _wf_sdxl(SDXL_DEFAULT, prompt, width, height, seed, hires)
    else:
        workflow, out_w, out_h = _wf_zimage(*ZIMAGE_DEFAULT, prompt, width, height, seed, hires)

    return {
        "ok": True,
        "workflow": workflow,
        "params": {
            "prompt": prompt,
            "width": width,
            "height": height,
            "engine": engine,
            "hires": hires,
            "seed": seed,
            "output": f"{out_w}x{out_h}",
        },
        "note": "ComfyUI API 格式：可直接 POST 到 http://127.0.0.1:8188/prompt",
    }


def zip_images(names: list[str]) -> tuple[bytes | None, str | None]:
    """把选中的图打成 zip，供「下载」用。"""
    import io
    import zipfile

    paths = []
    for name in names:
        path = resolve_image(name)
        if path:
            paths.append(path)
    if not paths:
        return None, None
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, arcname=path.name)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return buffer.getvalue(), f"console-images-{stamp}.zip"

# ---------------------------------------------------------------- 提示词翻译
OLLAMA_API = f"http://{config.OLLAMA_HOST}:{config.OLLAMA_PORT}"
TRANSLATE_PROMPT = (
    "Translate the user's Chinese text-to-image prompt into natural English. "
    "Keep visual details, style and camera words. Output ONLY the English prompt, "
    "no quotes, no explanations."
)


def _ollama_json(path: str, payload: dict | None = None, timeout: float = 90) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        OLLAMA_API + path, data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except OSError:
            pass
        raise RuntimeError(f"Ollama HTTP {exc.code} {detail}") from exc


def translate_models() -> dict:
    """给 UI 的翻译模型下拉：本机 Ollama 里可对话的模型，已加载的排前面。"""
    try:
        payload = _ollama_json("/api/tags", timeout=5)
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        return {"ok": False, "models": [], "message": f"读不到 Ollama 模型：{exc}"}
    try:
        loaded = {m.get("name") for m in (_ollama_json("/api/ps", timeout=3).get("models") or [])}
    except (OSError, ValueError, RuntimeError, urllib.error.URLError):
        loaded = set()

    models = []
    for item in payload.get("models") or []:
        name = item.get("name") or ""
        if not name:
            continue
        lowered = name.lower()
        if "embed" in lowered or lowered.startswith(("bge", "nomic", "mxbai", "snowflake")):
            continue
        models.append({
            "name": name,
            "size": item.get("size", 0),
            "loaded": name in loaded,
            "family": ((item.get("details") or {}).get("family") or ""),
        })
    models.sort(key=lambda m: (not m["loaded"], m["size"]))
    try:
        for item in cloud.list_providers().get("providers") or []:
            models.append({
                "name": f"cloud:{item['id']}",
                "label": f"{item['name']} · {item['model']}",
                "kind": "cloud",
                "provider": item["id"],
                "model": item["model"],
                "loaded": False,
                "size": 0,
                "family": "cloud",
            })
    except (OSError, ValueError):
        pass
    return {"ok": True, "models": models}


def _translate_model(preferred: str | None = None) -> str | None:
    """优先用调用方选的模型，其次已加载的 qwen，再其次 4b/9b。"""
    if preferred:
        return preferred
    try:
        loaded = [m.get("name") for m in (_ollama_json("/api/ps", timeout=3).get("models") or [])]
        for name in loaded:
            if name and "qwen" in name:
                return name
    except (OSError, ValueError, RuntimeError, urllib.error.URLError):
        pass
    try:
        tags = [m.get("name") for m in (_ollama_json("/api/tags", timeout=5).get("models") or [])]
    except (OSError, ValueError, RuntimeError, urllib.error.URLError):
        return None
    picked = actions.pick_model()
    if picked:
        return picked
    return tags[0] if tags else None


def translate(prompt: str, model: str | None = None) -> dict:
    """中→英（可选能力）：依赖本机 Ollama 的对话模型；没有就明确告诉用户。"""
    text = (prompt or "").strip()
    if not text:
        return {"ok": False, "message": "提示词为空"}

    if model and model.startswith("cloud:"):
        provider_id = model.split(":", 1)[1]
        result = cloud.chat_with(provider_id, [
            {"role": "user", "content": f"{TRANSLATE_PROMPT}\n\n{text}"},
        ], temperature=0.1)
        if not result.get("ok"):
            return {"ok": False, "message": f"云端翻译失败：{result.get('message')}"}
        answer = (result.get("text") or "").strip().strip('"').strip("'").strip("`").strip()
        return {"ok": True, "prompt": answer, "model": f"云端 · {result.get('model')}"}

    model = _translate_model(model)
    if not model:
        return {"ok": False, "message": "本机没有可用的翻译模型（需要 Ollama 的对话模型），请手动翻译成英文"}
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": [{"role": "user", "content": f"{TRANSLATE_PROMPT}\n\n{text}"}],
        "options": {"temperature": 0.1, "num_predict": 400},
    }
    try:
        data = _ollama_json("/api/chat", payload, timeout=120)
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        return {"ok": False, "message": f"翻译失败：{exc}"}
    result = ((data.get("message") or {}).get("content") or "").strip()
    result = result.strip('"').strip("'").strip("`").strip()
    if not result:
        return {"ok": False, "message": "翻译模型没有输出"}
    return {"ok": True, "prompt": result, "model": model}







