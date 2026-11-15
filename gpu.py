#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""显存读取（AMD / Windows，零第三方依赖）

为什么不用常规方案：
  · `nvidia-smi` —— 这台是 RX 6800 XT（gfx1030），没有 nvidia-smi
  · WMI `Win32_VideoController.AdapterRAM` —— 只报 32 位值，16GB 会被截成 4GB
  · `pynvml` —— 只认 NVIDIA
  · PowerShell `Get-Counter` —— 要起子进程 + 解析管道的 stdout，脆弱且慢

这里走两条纯 ctypes 的 Windows 官方 API：
  1. DXGI（dxgi.dll）：CreateDXGIFactory1 → IDXGIFactory1::EnumAdapters1 → GetDesc1
     → 显卡名、总显存（DedicatedVideoMemory）、LUID
  2. PDH（pdh.dll）：\\GPU Adapter Memory(*)\\Dedicated Usage 与
     \\GPU Process Memory(*)\\Dedicated Usage → 当前占用，以及按进程归因
  总显存兜底：注册表 HardwareInformation.qwMemorySize

PDH 的实例名里带 LUID（如 luid_0x00000000_0x0000A732_phys_0），
用它与 DXGI 的 AdapterLuid 对上号，就能确认「谁的 16GB」——
本机的 MuMu / GameViewer 虚拟显示适配器会克隆同一块物理卡，
所以按「同型号同显存」把克隆体一起算进主适配器。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import sys
import uuid
import winreg

import procs

if sys.platform != "win32":  # pragma: no cover - 控制台只服务这台 Windows
    raise ImportError("gpu.py 目前只支持 Windows")

# ---------------------------------------------------------------- PDH 常量
PDH_FMT_DOUBLE = 0x00000200
PDH_FMT_NOCAP100 = 0x00008000

_pdh = ctypes.WinDLL("pdh.dll")
_dxgi = ctypes.WinDLL("dxgi.dll")

_IID_IDXGIFACTORY1 = uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387")
_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"

_LUID_RE = re.compile(r"luid_(0x[0-9a-fA-F]+)_(0x[0-9a-fA-F]+)_phys_\d+", re.I)
_PID_RE = re.compile(r"pid_(\d+)_", re.I)


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wt.DWORD), ("HighPart", wt.LONG)]


class _DXGI_ADAPTER_DESC1(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", wt.UINT),
        ("DeviceId", wt.UINT),
        ("SubSysId", wt.UINT),
        ("Revision", wt.UINT),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _LUID),
        ("Flags", wt.UINT),
    ]


class _PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [("CStatus", wt.DWORD), ("doubleValue", ctypes.c_double)]


# ---------------------------------------------------------------- COM 小工具
def _com_method(obj, index: int, restype, *argtypes):
    """按 vtable 序号取 COM 方法指针（ctypes 没有现成胶水）。"""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, *argtypes)(vtbl[index])


def _com_release(obj) -> None:
    try:
        _com_method(obj, 2, ctypes.c_ulong, ctypes.c_void_p)(obj)
    except Exception:  # noqa: BLE001 - 释放失败不影响读数
        pass


def _luid_key(high: int, low: int) -> str:
    return f"0x{high & 0xFFFFFFFF:08x}:0x{low & 0xFFFFFFFF:08x}"


# ---------------------------------------------------------------- DXGI
def dxgi_adapters() -> list[dict]:
    """枚举显示适配器：[{name, vram_bytes, luid, vendor, device}]（可能含虚拟适配器）。"""
    out: list[dict] = []
    factory = ctypes.c_void_p()
    iid = ctypes.c_char_p(_IID_IDXGIFACTORY1.bytes_le)
    try:
        if _dxgi.CreateDXGIFactory1(iid, ctypes.byref(factory)) != 0 or not factory:
            return out
    except OSError:
        return out

    try:
        enum = _com_method(
            factory, 12, ctypes.c_long,
            ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p),
        )
        for index in range(16):
            adapter = ctypes.c_void_p()
            if enum(factory, index, ctypes.byref(adapter)) != 0 or not adapter:
                break
            try:
                desc_fn = _com_method(
                    adapter, 10, ctypes.c_long,
                    ctypes.c_void_p, ctypes.POINTER(_DXGI_ADAPTER_DESC1),
                )
                desc = _DXGI_ADAPTER_DESC1()
                if desc_fn(adapter, ctypes.byref(desc)) == 0:
                    out.append({
                        "name": desc.Description.strip(),
                        "vram_bytes": int(desc.DedicatedVideoMemory),
                        "luid": _luid_key(desc.AdapterLuid.HighPart, desc.AdapterLuid.LowPart),
                        "vendor": f"{desc.VendorId:04x}",
                        "device": f"{desc.DeviceId:04x}",
                    })
            finally:
                _com_release(adapter)
    finally:
        _com_release(factory)
    return out


# ---------------------------------------------------------------- PDH
def _expand(path: str) -> list[str]:
    size = ctypes.c_ulong(0)
    _pdh.PdhExpandWildCardPathW(None, path, None, ctypes.byref(size), 0)
    if size.value == 0:
        return []
    buf = ctypes.create_unicode_buffer(size.value)
    rc = _pdh.PdhExpandWildCardPathW(None, path, buf, ctypes.byref(size), 0)
    if rc != 0:
        raise OSError(f"PdhExpandWildCardPathW 失败 rc=0x{rc & 0xFFFFFFFF:08x}")
    return [item for item in buf[: size.value].split("\0") if item]


def _read_counters(paths: list[str]) -> list[tuple[str, float | None]]:
    """一次性读一组计数器（同一 query 里批量采集，比逐个开查询快得多）。"""
    if not paths:
        return []
    query = ctypes.c_void_p()
    if _pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != 0:
        raise OSError("PdhOpenQueryW 失败")
    collected: list[tuple[str, ctypes.c_void_p]] = []
    try:
        for path in paths:
            counter = ctypes.c_void_p()
            if _pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(counter)) == 0:
                collected.append((path, counter))
        # GPU 计数器是瞬时量，但首次采集可能还没填值，采两次稳妥
        _pdh.PdhCollectQueryData(query)
        _pdh.PdhCollectQueryData(query)
        result: list[tuple[str, float | None]] = []
        for path, counter in collected:
            value = _PDH_FMT_COUNTERVALUE()
            rc = _pdh.PdhGetFormattedCounterValue(
                counter, PDH_FMT_DOUBLE | PDH_FMT_NOCAP100, None, ctypes.byref(value)
            )
            result.append((path, value.doubleValue if rc == 0 and value.CStatus == 0 else None))
        return result
    finally:
        _pdh.PdhCloseQuery(query)


# ---------------------------------------------------------------- 兜底：注册表总显存
def registry_vram_bytes() -> int:
    best = 0
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS) as root:
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as key:
                        size, _ = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")
                        best = max(best, int(size))
                except OSError:
                    continue
    except OSError:
        return 0
    return best


# ---------------------------------------------------------------- 主入口
def snapshot() -> dict:
    """当前显存快照。

    返回字段全部是「拿不到就是 None / 0」，前端不会因为读不到显卡而白屏。
    """
    adapters = [a for a in dxgi_adapters() if a["vram_bytes"] > 0]
    primary = max(adapters, key=lambda a: a["vram_bytes"]) if adapters else None

    total = primary["vram_bytes"] if primary else registry_vram_bytes()
    # 虚拟显示适配器会克隆同一块卡：同型号同显存的一起计入
    luids = {
        a["luid"] for a in adapters
        if primary and a["name"] == primary["name"] and a["vram_bytes"] == primary["vram_bytes"]
    }
    if primary and not luids:
        luids = {primary["luid"]}

    used: float | None = None
    per_pid: dict[int, float] = {}
    try:
        rows = _read_counters(_expand(r"\GPU Adapter Memory(*)\Dedicated Usage"))
        matched = [
            value for path, value in rows
            if value is not None
            and (_m := _LUID_RE.search(path))
            and _luid_key(int(_m.group(1), 16), int(_m.group(2), 16)) in luids
        ]
        # 实例名是 luid_<高32位>_<低32位>，DXGI 的 AdapterLuid 正好是 HighPart/LowPart
        if rows and matched:
            used = sum(matched)
        elif rows:
            used = sum(v for _, v in rows if v is not None)
    except OSError:
        used = None

    try:
        rows = _read_counters(_expand(r"\GPU Process Memory(*)\Dedicated Usage"))
        for path, value in rows:
            if not value:
                continue
            luid_match = _LUID_RE.search(path)
            pid_match = _PID_RE.search(path)
            if not luid_match or not pid_match:
                continue
            if _luid_key(int(luid_match.group(1), 16), int(luid_match.group(2), 16)) not in luids:
                continue
            per_pid[int(pid_match.group(1))] = per_pid.get(int(pid_match.group(1)), 0.0) + value
    except OSError:
        pass

    processes = []
    for pid, bytes_used in sorted(per_pid.items(), key=lambda kv: -kv[1])[:5]:
        exe = procs.path_of(pid)
        processes.append({
            "pid": pid,
            "name": os.path.basename(exe) if exe else f"pid-{pid}",
            "exe": exe,
            "used_bytes": int(bytes_used),
        })

    if used is not None and total:
        used = max(0, min(used, total))

    return {
        "ok": bool(total),
        "adapter": primary["name"] if primary else None,
        "source": "dxgi+pdh" if primary and used is not None else ("registry" if total else "none"),
        "total_bytes": int(total) if total else None,
        "used_bytes": int(used) if used is not None else None,
        "free_bytes": int(max(0, total - used)) if (used is not None and total) else None,
        "percent": round(used / total, 4) if (used is not None and total) else None,
        "processes": processes,
        # 全量 pid → 显存，按服务归因时用（展示只取前 5 个）
        "process_map": {str(pid): int(bytes_used) for pid, bytes_used in per_pid.items() if bytes_used},
        "adapters": [
            {"name": a["name"], "vram_bytes": a["vram_bytes"], "luid": a["luid"]}
            for a in adapters
        ],
    }


if __name__ == "__main__":  # 手动体检：python gpu.py
    import json

    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
