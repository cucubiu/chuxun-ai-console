#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行档位：self（自用）/ portable（打包给别人用）

一份代码两个档，判定顺序：
  1. 环境变量 CONSOLE_PROFILE=self|portable
  2. 程序旁的 profile.txt（build-package.ps1 -Profile portable 会写）
  3. 缺省 self —— 开发和自用行为完全不变

portable 档要填别人的路径时，放一个 settings.json 在同目录（exe 旁 / 仓库根）：
  {"astrbot_root": "D:\\somewhere\\AstrBot", "comfyui_output": "..."}
没填的键回退到 config.py 里的自用默认值，所以自用档不需要这个文件。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SELF = "self"
PORTABLE = "portable"


def base_dir() -> Path:
    """程序的「身边」目录：打包后是 exe 所在目录，源码运行是仓库目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def marker_path() -> Path:
    return base_dir() / "profile.txt"


def app_data_dir() -> Path:
    """每用户数据目录（%APPDATA%\\初寻AI控制）。

    配置放这里而不是安装目录：升级/重装不丢，也不依赖安装目录是否可写。
    真正便携的用法仍然保留——把 settings.json 放在程序旁边就会优先用它。
    """
    root = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or str(base_dir())
    return Path(root) / "初寻AI控制"


def state_dir() -> Path:
    """云端 provider 等运行时数据（cloud.json）的落地目录。"""
    override = (os.environ.get("CONSOLE_STATE_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    return app_data_dir()


def settings_path() -> Path:
    """settings.json 的位置，优先级：
    1. 环境变量 CONSOLE_SETTINGS（测试/特殊部署）
    2. 程序旁边的 settings.json（便携用法）
    3. %APPDATA%\\初寻AI控制\\settings.json（默认）
    """
    override = (os.environ.get("CONSOLE_SETTINGS") or "").strip()
    if override:
        return Path(override).expanduser()
    local = base_dir() / "settings.json"
    if local.is_file():
        return local
    return app_data_dir() / "settings.json"


def _resolve() -> str:
    env = (os.environ.get("CONSOLE_PROFILE") or "").strip().lower()
    if env in (SELF, PORTABLE):
        return env
    try:
        text = marker_path().read_text(encoding="utf-8-sig").strip().lower()
        if text in (SELF, PORTABLE):
            return text
    except OSError:
        pass
    return SELF


NAME = _resolve()
IS_PORTABLE = NAME == PORTABLE

_settings: dict | None = None
_settings_error: str | None = None


def settings() -> dict:
    global _settings, _settings_error
    if _settings is None:
        try:
            data = json.loads(settings_path().read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                _settings = data
            else:
                _settings = {}
                _settings_error = "settings.json 顶层应该是一个对象 { ... }"
        except FileNotFoundError:
            _settings = {}
        except OSError as exc:
            _settings = {}
            _settings_error = f"settings.json 读不出来：{exc}"
        except ValueError as exc:
            _settings = {}
            _settings_error = f"settings.json 不是合法 JSON：{exc}"
    return _settings


def settings_error() -> str | None:
    settings()  # 先触发一次读取，错误才有内容
    return _settings_error


def get(key: str, default=None):
    value = settings().get(key)
    if value in (None, ""):
        return default
    return value


def set_value(key: str, value) -> None:
    """写回 settings.json（只在 portable 档由首次配置用）。"""
    global _settings
    data = dict(settings())
    if value in (None, ""):
        data.pop(key, None)
    else:
        data[key] = value
    settings_path().parent.mkdir(parents=True, exist_ok=True)
    temp = settings_path().with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, settings_path())
    _settings = data
