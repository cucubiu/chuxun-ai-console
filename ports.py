#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端口 → 进程号，以及进程树操作（Windows，零依赖）

做「每个服务的显存/内存」时，必须先回答：这个端口是谁在听？
`GetExtendedTcpTable` 一次拿到整张 TCP 监听表，比起 netstat 子进程稳得多。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import socket
import struct

_iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)

AF_INET = 2
TCP_TABLE_OWNER_PID_LISTENER = 3
ERROR_INSUFFICIENT_BUFFER = 122
TH32CS_SNAPPROCESS = 0x00000002
PROCESS_TERMINATE = 0x0001
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.c_void_p]
_k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.c_void_p]
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.OpenProcess.restype = wt.HANDLE
_k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]


class MIB_TCPROW_OWNER_PID(ctypes.Structure):
    _fields_ = [
        ("dwState", wt.DWORD),
        ("dwLocalAddr", wt.DWORD),
        ("dwLocalPort", wt.DWORD),
        ("dwRemoteAddr", wt.DWORD),
        ("dwRemotePort", wt.DWORD),
        ("dwOwningPid", wt.DWORD),
    ]


class PROCESSENTRY32W(ctypes.Structure):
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
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _listeners() -> list[tuple[int, int]]:
    """[(端口, pid)]，只含 LISTEN 的 IPv4。"""
    size = wt.DWORD(0)
    _iphlpapi.GetExtendedTcpTable(
        None, ctypes.byref(size), False, AF_INET,
        TCP_TABLE_OWNER_PID_LISTENER, 0,
    )
    if size.value == 0:
        return []
    buf = (ctypes.c_ubyte * size.value)()
    rc = _iphlpapi.GetExtendedTcpTable(
        buf, ctypes.byref(size), False, AF_INET,
        TCP_TABLE_OWNER_PID_LISTENER, 0,
    )
    if rc != 0:
        return []

    count = ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0]
    rows = ctypes.cast(
        ctypes.byref(buf, ctypes.sizeof(wt.DWORD)),
        ctypes.POINTER(MIB_TCPROW_OWNER_PID),
    )
    out = []
    for i in range(count):
        row = rows[i]
        # dwLocalPort 的低 16 位是网络字节序，顺手换回主机序
        port = socket.ntohs(row.dwLocalPort & 0xFFFF)
        out.append((port, int(row.dwOwningPid)))
    return out


def listeners() -> dict[int, int]:
    """{端口: pid} —— 一次取整张 IPv4 监听表。

    比「逐个端口 connect 一下」快两个数量级：本机连一个没人监听的端口，
    Windows 要等到超时才返回（实测 357 ms/个），而取表 0.2 ms。
    控制台只探本机服务，所以这张表就是权威判据。
    """
    table: dict[int, int] = {}
    for listen_port, pid in _listeners():
        table[listen_port] = pid
    return table


def owner_pid(port: int) -> int | None:
    for listen_port, pid in _listeners():
        if listen_port == port:
            return pid
    return None


def _process_table() -> dict[int, int]:
    """{pid: 父 pid}"""
    snapshot = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return {}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    table: dict[int, int] = {}
    try:
        if not _k32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return {}
        while True:
            table[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            if not _k32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        _k32.CloseHandle(snapshot)
    return table


def children(pid: int) -> list[int]:
    """递归找出全部子孙进程（VCClient 的 main.exe 挂在启动器下面）。"""
    table = _process_table()
    found: list[int] = []
    frontier = [pid]
    while frontier:
        current = frontier.pop()
        for child_pid, parent_pid in table.items():
            if parent_pid == current and child_pid not in found:
                found.append(child_pid)
                frontier.append(child_pid)
    return found


def kill_tree(pid: int) -> list[int]:
    """终止进程及其子孙，返回实际尝试结束的 pid 列表。"""
    targets = children(pid) + [pid]
    killed = []
    for target in targets:
        handle = _k32.OpenProcess(PROCESS_TERMINATE, False, target)
        if not handle:
            continue
        try:
            if _k32.TerminateProcess(handle, 1):
                killed.append(target)
        finally:
            _k32.CloseHandle(handle)
    return killed


def _probe_port(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":  # 体检：python ports.py
    for p in (11434, 8188, 8642, 6185, 18888):
        print(f"{p}: up={_probe_port(p)} pid={owner_pid(p)}")
