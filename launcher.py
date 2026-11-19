#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 AI 控制台 · 绿色包入口（双击即用）

行为：
  1. 先问 9000 端口上的 /api/health —— 已经有实例就只开浏览器，不再起第二个
  2. 没有实例就地起 HTTP 服务（同进程线程，不 fork），就绪后再开浏览器
  3. 关闭这个窗口 = 停止控制台（各 AI 服务不受影响，它们本来就独立跑）

为什么不用 Get-NetTCPConnection 判断单实例：
  交接知识库里已经写死「端口是唯一可靠判据」，而这里连 netstat 都不可用
  （沙箱/权限下会整条命令失败），所以直接打 /api/health —— 既证明端口通，
  又证明端口后面是控制台本尊，不是别的进程。
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import config


# ---------------------------------------------------------------- 小工具
def _console_title(text: str) -> None:
    """有控制台窗口就改标题（没有就静默跳过）。"""
    try:
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    except Exception:  # noqa: BLE001 - 标题失败不影响启动
        pass


def _health(url: str, timeout: float = 0.8) -> dict | None:
    """返回健康检查 JSON；连不上/不是控制台返回 None。"""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            import json
            payload = json.loads(response.read(4096).decode("utf-8", "replace"))
        if payload.get("service") == "local-ai-console":
            return payload
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return None


def _wait_ready(health_url: str, timeout: float) -> dict | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        payload = _health(health_url)
        if payload:
            return payload
        time.sleep(0.25)
    return None


def _port_in_use(host: str, port: int) -> bool:
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        return sock.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def _pid_alive(pid: int) -> bool:
    """进程还在不在（Windows 用 OpenProcess + GetExitCodeProcess）。"""
    if pid <= 0:
        return True
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001 - 探测失败就当它活着，宁可多活不误杀
        return True


def _watch_parent(parent_pid: int, stop_flag: threading.Event) -> None:
    """外壳（Tauri）死掉就跟着退：不留占端口的僵尸进程。"""
    while not stop_flag.wait(2.0):
        if not _pid_alive(parent_pid):
            print("父进程已退出，控制台跟着退出（不留僵尸进程）")
            sys.stdout.flush()
            os._exit(0)


# ---------------------------------------------------------------- 主流程
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{config.CONSOLE_NAME} 绿色包")
    parser.add_argument("--host", default=config.CONSOLE_HOST)
    parser.add_argument("--port", type=int, default=config.CONSOLE_PORT)
    parser.add_argument("--no-browser", action="store_true", help="不自动开浏览器")
    parser.add_argument("--verbose", action="store_true", help="打印每条请求日志")
    # 兼容外部调用（比如 Tauri 外壳）：--quiet 等价于「不要 verbose」
    parser.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--ready-timeout", type=float, default=20.0)
    parser.add_argument("--stop", action="store_true",
                        help="停止正在运行的控制台（开机静默启动时用它）")
    # Tauri 外壳会传自己的 pid：外壳一死，后端跟着退，避免留下占端口的僵尸
    parser.add_argument("--parent-pid", type=int, default=0,
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        # line_buffering：被重定向到文件时也能立刻看到日志（否则进程被杀会丢输出）
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except AttributeError:
        pass

    url = f"http://{args.host}:{args.port}/"
    health_url = f"http://{args.host}:{args.port}/api/health"
    _console_title(f"{config.CONSOLE_NAME} v{config.CONSOLE_VERSION}")

    # 0) --stop：按端口找到监听者再结束进程树（不按进程名猜，见交接说明第 2 节）
    if args.stop:
        from ports import kill_tree, owner_pid

        pid = owner_pid(args.port)
        if not pid:
            print(f"{args.port} 上没有控制台在跑（本来就没开）")
            return 0
        killed = kill_tree(pid)
        if killed:
            print(f"已停止控制台（pid {pid}）。各 AI 服务不受影响。")
            return 0
        print(f"停止失败（pid {pid}）：可能权限不足，试试任务管理器。")
        return 1

    # 1) 已有实例：只开浏览器
    existing = _health(health_url)
    if existing:
        print(f"{config.CONSOLE_NAME} 已在运行（v{existing.get('version')}，"
              f"已跑 {existing.get('uptime_s')} 秒）")
        if not args.no_browser:
            print(f"  已在浏览器打开：{url}")
            webbrowser.open(url)
        else:
            print(f"  地址：{url}")
        print("  不用重复启动。要停止它，关掉最初那个控制台窗口即可。")
        return 0

    # 2) 端口被别的程序占着：说清楚，别让人以为控制台起不来的原因是玄学
    #    但要先排除「上一个实例正在启动、还没就绪」——否则会误报占用
    if _port_in_use(args.host, args.port):
        for _ in range(16):  # 最多等 4 秒
            time.sleep(0.25)
            late = _health(health_url)
            if late:
                print(f"{config.CONSOLE_NAME} 已在启动中（v{late.get('version')}），这里不再重复拉")
                if not args.no_browser:
                    print(f"  已在浏览器打开：{url}")
                    webbrowser.open(url)
                else:
                    print(f"  地址：{url}")
                return 0
        print(f"端口 {args.port} 已被其它程序占用，而且它不是控制台（/api/health 不是本服务）。")
        print(f"  按端口查是谁：TcpView / netstat -ano | findstr :{args.port}")
        print("  或换端口启动：本地AI控制台.exe --port 9001")
        return 1

    # 3) 本机起服务：线程里跑，主线程负责等就绪 + 开浏览器
    from console_server import main as server_main

    server_args = ["--host", args.host, "--port", str(args.port), "--no-browser"]
    if not args.verbose:
        server_args.append("--quiet")

    worker = threading.Thread(target=server_main, args=(server_args,), name="console-server")
    worker.daemon = True
    worker.start()

    payload = _wait_ready(health_url, args.ready_timeout)
    if not payload:
        print(f"启动失败：{args.ready_timeout:.0f} 秒内 /api/health 没有就绪。")
        print("  常见原因：端口被占、web/ 目录缺失（打包时 --add-data 漏了）。")
        return 1

    if not args.no_browser:
        webbrowser.open(url)

    print(f"  {config.CONSOLE_NAME} v{config.CONSOLE_VERSION} 已就绪 → {url}")
    print("  ⚠ 关闭这个窗口 = 停止控制台（Ollama / ComfyUI 等服务不受影响）")
    print()

    if args.parent_pid:
        # 被外壳拉起时：外壳没了就跟着退（哪怕外壳是被强杀的）
        threading.Thread(
            target=_watch_parent,
            args=(args.parent_pid, threading.Event()),
            daemon=True,
        ).start()

    try:
        while worker.is_alive():
            worker.join(0.5)
    except KeyboardInterrupt:
        print("\n控制台已退出（各服务仍在运行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
