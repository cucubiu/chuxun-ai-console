#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""物理内存快照（Windows，零依赖）

总量/可用量：kernel32!GlobalMemoryStatusEx
按进程归因：psapi!GetProcessMemoryInfo 的 WorkingSetSize（见 procs.py）

注意：这里报的是**物理内存**（RAM），不是显存。两者在 16GB 卡 + 24GB 内存的机器上
是两笔独立预算 —— 模型权重放显存，进程、KV cache 的宿主侧、浏览器放内存。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

import procs

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wt.DWORD),
        ("dwMemoryLoad", wt.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _aggregate(rows: list[dict], limit: int) -> list[dict]:
    """同一 exe 的多个进程合并成一行（浏览器/Electron 类应用常开十几个进程）。"""
    groups: dict[str, dict] = {}
    for row in rows:
        key = (row.get("exe") or row.get("name") or "").lower()
        group = groups.get(key)
        if group is None:
            group = {
                "pid": row["pid"],
                "name": row.get("name"),
                "exe": row.get("exe"),
                "used_bytes": 0,
                "instances": 0,
                "_largest": 0,
            }
            groups[key] = group
        group["used_bytes"] += row["used_bytes"]
        group["instances"] += 1
        if row["used_bytes"] > group["_largest"]:
            group["_largest"] = row["used_bytes"]
            group["pid"] = row["pid"]
    merged = sorted(groups.values(), key=lambda g: -g["used_bytes"])[:limit]
    for group in merged:
        group.pop("_largest", None)
    return merged


def snapshot(limit: int = 6) -> dict:
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not _k32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return {"ok": False, "total_bytes": None, "used_bytes": None,
                "free_bytes": None, "percent": None, "processes": []}

    total = int(status.ullTotalPhys)
    free = int(status.ullAvailPhys)
    used = max(0, total - free)
    # 先多取一些候选再按应用聚合，避免「同名的三个进程各占一行」
    candidates = procs.top_by_working_set(limit * 10, min_bytes=48 * 1024 * 1024)
    return {
        "ok": True,
        "total_bytes": total,
        "used_bytes": used,
        "free_bytes": free,
        "percent": round(used / total, 4),
        "load_percent": int(status.dwMemoryLoad),
        "processes": _aggregate(candidates, limit),
    }


if __name__ == "__main__":  # 手动体检：python memory.py
    import json

    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
