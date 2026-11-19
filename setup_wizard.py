#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首次启动引导（打包版用）

目标：别人解压打开后，第一眼就知道「缺什么、去哪下、填哪里」，
填完能直接检测到并且用起来——而不是对着一个空面板猜。

设计原则：
  · 只用一条 settings.json，字段少到能一眼看懂
  · 每个字段都做「填了会怎样」的即时校验（路径不存在就当场说）
  · 端口改完要重启才生效（config.SERVICES 在 import 时定型），如实告诉用户
"""

from __future__ import annotations

import os
from pathlib import Path

import config
import envcheck
import profile

# 只放 Ollama / ComfyUI / AstrBot —— VCClient 是自用变声链路，不发给别人
LINKS = [
    {
        "key": "ollama",
        "name": "Ollama",
        "url": "https://ollama.com/download/windows",
        "note": "必需。装完它会自动在 11434 端口跑起来；再拉一个对话模型：ollama pull qwen2.5:7b",
    },
    {
        "key": "comfyui",
        "name": "ComfyUI",
        "url": "https://www.comfy.org/download",
        "note": "可选，只在要生图时需要。桌面版解压即用；装好后把它的 output 目录填到下面",
    },
    {
        "key": "comfyui_repo",
        "name": "ComfyUI（源码版 / 说明）",
        "url": "https://github.com/comfyanonymous/ComfyUI",
        "note": "已经有自己的 ComfyUI 环境就不用看这个",
    },
    {
        "key": "astrbot",
        "name": "AstrBot",
        "url": "https://github.com/AstrBotDevs/AstrBot",
        "note": "可选，只在要 QQ 机器人时需要。装好后把安装目录填到下面",
    },
]

FIELDS = ("astrbot_root", "comfyui_output", "astrbot_port", "ollama_port", "comfyui_port")

# 常见安装位置：只查固定几层，不做全盘递归（秒级返回）
COMFY_HINTS = (
    r"ComfyUI\output",
    r"ComfyUI_windows_portable\ComfyUI\output",
    r"ComfyUI\ComfyUI\output",
    r"AI\ComfyUI\output",
)
ASTRBOT_HINTS = (
    r"AstrBot",
    r"AstrBot-main",
    r"AstrBot-master",
    r"AI\AstrBot",
    r"AI\workspace\AstrBot-main",
    r"AI\workspace\AstrBot-master",
)
# 还会在下面这些父目录里列一遍「AstrBot*」再判断有没有 main.py
ASTRBOT_PARENTS = ("", "AI", "AI\\workspace", "workspace", "tools", "Desktop", "Downloads")


def _roots() -> list[str]:
    import string

    roots = [f"{drive}:\\" for drive in string.ascii_uppercase if os.path.isdir(f"{drive}:\\")]
    roots.append(os.path.expanduser("~"))
    return roots


def scan() -> dict:
    """在常见位置找 ComfyUI output 和 AstrBot 目录，找到就建议给用户。"""
    try:
        roots = _roots()
    except OSError:
        roots = []

    comfy: list[str] = []
    astrbot: list[str] = []
    for root in roots:
        for hint in COMFY_HINTS:
            path = os.path.join(root, hint)
            if os.path.isdir(path) and path not in comfy:
                comfy.append(path)
        for hint in ASTRBOT_HINTS:
            path = os.path.join(root, hint)
            if os.path.isfile(os.path.join(path, "main.py")) and path not in astrbot:
                astrbot.append(path)
        # 名字不固定的（AstrBot-main / AstrBot-dev / AstrBot-master…）列目录再看 main.py
        for parent in ASTRBOT_PARENTS:
            base = os.path.join(root, parent) if parent else root
            try:
                entries = os.listdir(base)
            except OSError:
                continue
            for name in entries:
                if not name.lower().startswith("astrbot"):
                    continue
                path = os.path.join(base, name)
                if os.path.isfile(os.path.join(path, "main.py")) and path not in astrbot:
                    astrbot.append(path)
    return {"ok": True, "comfyui_output": comfy[:5], "astrbot_root": astrbot[:5]}


# ---------------------------------------------------------------- 文件夹浏览（网页版选择器）
# 不调系统弹窗：浏览器版和 Tauri 版走同一条路，也避免无控制台进程里弹窗异常。
def fs_roots() -> dict:
    """给选择器用的起点：磁盘 + 常用目录 + 自动探测到的位置。"""
    import string

    roots: list[dict] = []
    for drive in string.ascii_uppercase:
        path = f"{drive}:\\"
        if os.path.isdir(path):
            roots.append({"name": f"{drive}: 盘", "path": path})
    home = os.path.expanduser("~")
    for label, sub in (("桌面", "Desktop"), ("下载", "Downloads"), ("文档", "Documents"), ("用户目录", "")):
        path = os.path.join(home, sub) if sub else home
        if os.path.isdir(path):
            roots.append({"name": label, "path": path})

    found = scan()
    suggestions = []
    for path in found.get("comfyui_output") or []:
        suggestions.append({"name": "可能是 ComfyUI 输出", "path": path})
    for path in found.get("astrbot_root") or []:
        suggestions.append({"name": "可能是 AstrBot", "path": path})
    return {"ok": True, "roots": roots, "suggestions": suggestions}


def fs_list(path: str) -> dict:
    """列出某个目录下的子目录（只看目录，不读文件内容）。"""
    target = os.path.abspath(os.path.expandvars((path or "").strip() or os.path.expanduser("~")))
    if not os.path.isdir(target):
        return {"ok": False, "message": f"目录不存在：{target}"}
    entries = []
    try:
        with os.scandir(target) as iterator:
            for item in iterator:
                if len(entries) >= 300:
                    break
                try:
                    if not item.is_dir():
                        continue
                except OSError:
                    continue
                if item.name.startswith(".") or item.name.lower() in ("system volume information", "$recycle.bin"):
                    continue
                entries.append({"name": item.name, "path": item.path})
    except OSError as exc:
        return {"ok": False, "message": f"读不了这个目录：{exc}"}
    entries.sort(key=lambda row: row["name"].lower())
    parent = os.path.dirname(target.rstrip("\\")) or target
    return {
        "ok": True,
        "path": target,
        "parent": parent if parent.rstrip("\\") != target.rstrip("\\") else "",
        "entries": entries,
    }


def _settings_writable() -> bool:
    path = profile.settings_path()
    parent = path.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        probe = parent / ".write-probe"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _detected() -> dict:
    """把环境检测的结果压缩成引导页要用的三行。"""
    try:
        report = envcheck.report()
    except Exception as exc:  # noqa: BLE001 - 检测失败不该让引导页打不开
        return {"ollama": {"status": "missing", "detail": f"检测失败：{exc}"}}
    out = {}
    for item in report.get("items") or []:
        if item["key"] in ("ollama", "comfyui", "astrbot"):
            out[item["key"]] = {
                "status": item["status"],
                "detail": item["detail"],
                "hint": item["hint"],
            }
    return out


def state() -> dict:
    """引导页需要的全部信息（只读）。"""
    path = profile.settings_path()
    exists = path.is_file()
    values = {key: profile.get(key, "") for key in FIELDS}
    error = getattr(profile, "settings_error", lambda: None)()
    need_setup = profile.IS_PORTABLE and (not exists or bool(error))

    cloud_info = {"count": 0, "names": []}
    try:
        import cloud

        payload = cloud.list_providers()
        providers = payload.get("providers") or []
        cloud_info = {
            "count": len(providers),
            "names": [f"{item.get('name')} · {item.get('model')}" for item in providers],
        }
    except Exception:  # noqa: BLE001 - 云端读不到不影响引导页
        pass

    return {
        "ok": True,
        "profile": profile.NAME,
        "need_setup": need_setup,
        "settings_path": str(path),
        "settings_exists": exists,
        "settings_error": error,
        "writable": _settings_writable(),
        "app_data_dir": str(profile.app_data_dir()),
        "values": values,
        "detected": _detected(),
        "suggestions": scan(),
        "cloud": cloud_info,
        "links": LINKS,
        "restart_hint": "改了端口后要关掉窗口重新打开才完全生效；路径类是立即生效的",
    }


def open_folder(target: str = "settings") -> dict:
    """在资源管理器里打开配置文件所在目录（用户不用自己拼路径）。"""
    directory = profile.settings_path().parent if target == "settings" else profile.app_data_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        os.startfile(str(directory))  # noqa: S606 - 仅打开本地目录
        return {"ok": True, "path": str(directory)}
    except OSError as exc:
        return {"ok": False, "message": f"打不开目录：{exc}"}


def _clean_path(value) -> str:
    text = str(value or "").strip().strip('"')
    return os.path.expandvars(text)


def save(payload: dict) -> dict:
    """保存用户填的字段。只写非空项；空字符串表示删除该键。"""
    warnings: list[str] = []
    saved: dict = {}

    astrbot = _clean_path(payload.get("astrbot_root"))
    if astrbot:
        if not os.path.isdir(astrbot):
            return {"ok": False, "message": f"AstrBot 目录不存在：{astrbot}"}
        if not os.path.isfile(os.path.join(astrbot, "main.py")):
            warnings.append("这个目录里没看到 main.py，确认是不是 AstrBot 的安装目录")
        saved["astrbot_root"] = astrbot
    else:
        saved["astrbot_root"] = ""

    comfy_out = _clean_path(payload.get("comfyui_output"))
    if comfy_out:
        if not os.path.isdir(comfy_out):
            warnings.append(f"ComfyUI 输出目录现在还不存在：{comfy_out}（等它生成第一张图后才有）")
        saved["comfyui_output"] = comfy_out
    else:
        saved["comfyui_output"] = ""

    ports_changed = False
    for key, default in (("ollama_port", config.OLLAMA_PORT),
                         ("comfyui_port", config.SERVICE_BY_KEY["comfyui"]["port"]),
                         ("astrbot_port", config.SERVICE_BY_KEY["astrbot"]["port"])):
        raw = payload.get(key)
        if raw in (None, ""):
            saved[key] = ""
            continue
        try:
            port = int(raw)
        except (TypeError, ValueError):
            return {"ok": False, "message": f"{key} 必须是数字（1~65535）"}
        if not 1 <= port <= 65535:
            return {"ok": False, "message": f"{key} 超出端口范围：{port}"}
        saved[key] = port
        if port != int(default):
            ports_changed = True

    try:
        for key, value in saved.items():
            profile.set_value(key, value)
    except OSError as exc:
        return {"ok": False, "message": f"写 settings.json 失败：{exc}"}

    return {
        "ok": True,
        "message": "已保存" + ("，端口改动需要重启后生效" if ports_changed else ""),
        "saved": saved,
        "warnings": warnings,
        "restart_required": ports_changed,
        "settings_path": str(profile.settings_path()),
    }
