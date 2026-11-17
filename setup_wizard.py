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

    return {
        "ok": True,
        "profile": profile.NAME,
        "need_setup": need_setup,
        "settings_path": str(path),
        "settings_exists": exists,
        "settings_error": error,
        "writable": _settings_writable(),
        "values": values,
        "detected": _detected(),
        "links": LINKS,
        "restart_hint": "改了端口或目录后，关掉窗口重新双击图标才会完全生效",
    }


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
