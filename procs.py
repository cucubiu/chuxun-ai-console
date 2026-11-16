#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 进程信息：pid 列表、可执行文件路径、工作集（物理内存）占用。

显存走 GPU 计数器，物理内存走 psapi 的 GetProcessMemoryInfo —— 都是 ctypes 直连，
不依赖 psutil / WMI（这台机器上 WMI 在部分环境里不可用）。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_psapi = ctypes.WinDLL("psapi", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010

_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.OpenProcess.restype = wt.HANDLE
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE, wt.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wt.DWORD)
]


class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


def _open(pid: int, vm: bool = False) -> int | None:
    access = PROCESS_QUERY_LIMITED_INFORMATION
    if vm:
        access = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
    handle = _k32.OpenProcess(access, False, pid)
    return handle or None


def path_of(pid: int) -> str | None:
    """进程可执行文件全路径；受保护进程返回 None。"""
    handle = _open(pid)
    if not handle:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if _k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return None
    finally:
        _k32.CloseHandle(handle)



TH32CS_SNAPPROCESS = 0x00000002

_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


_k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.Process32FirstW.restype = wt.BOOL
_k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.Process32NextW.restype = wt.BOOL


def _toolhelp_name(pid: int) -> str | None:
    """受保护进程（dwm 等）QueryFullProcessImageName 失败时的兜底。"""
    snapshot = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == -1:
        return None
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = _k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            if entry.th32ProcessID == pid:
                return entry.szExeFile or None
            ok = _k32.Process32NextW(snapshot, ctypes.byref(entry))
        return None
    finally:
        _k32.CloseHandle(snapshot)

def name_of(pid: int) -> str | None:
    path = path_of(pid)
    if path:
        return os.path.basename(path)
    return _toolhelp_name(pid)


def working_set_bytes(pid: int) -> int | None:
    handle = _open(pid, vm=True)
    if not handle:
        return None
    try:
        counters = _PROCESS_MEMORY_COUNTERS_EX()
        counters.cb = ctypes.sizeof(counters)
        ok = _psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(counters), counters.cb
        )
        return int(counters.WorkingSetSize) if ok else None
    finally:
        _k32.CloseHandle(handle)


def all_pids() -> list[int]:
    capacity = 4096
    for _ in range(4):  # 进程多时扩容重试
        buf = (wt.DWORD * capacity)()
        needed = wt.DWORD(0)
        if not _psapi.EnumProcesses(buf, ctypes.sizeof(buf), ctypes.byref(needed)):
            return []
        count = needed.value // ctypes.sizeof(wt.DWORD)
        if count < capacity:
            return [buf[i] for i in range(count)]
        capacity *= 2
    return []


def related_pids(names) -> list[int]:
    """按进程名（如 ollama.exe / llama-server.exe）找全部 pid。"""
    wanted = {str(name).lower() for name in names}
    found = []
    for pid in all_pids():
        path = path_of(pid)
        if path and os.path.basename(path).lower() in wanted:
            found.append(pid)
    return found


def top_by_working_set(limit: int = 6, min_bytes: int = 64 * 1024 * 1024) -> list[dict]:
    """物理内存占用最高的几个进程（跳过系统空壳与小进程）。"""
    rows: list[dict] = []
    for pid in all_pids():
        if pid <= 4:  # Idle / System
            continue
        used = working_set_bytes(pid)
        if not used or used < min_bytes:
            continue
        path = path_of(pid)
        rows.append({
            "pid": pid,
            "name": os.path.basename(path) if path else f"pid-{pid}",
            "exe": path,
            "used_bytes": used,
        })
    rows.sort(key=lambda r: -r["used_bytes"])
    return rows[:limit]


