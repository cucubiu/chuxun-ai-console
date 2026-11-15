#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进程图标：用 Windows Shell 的图标资源把 exe 变成 PNG，给前端 <img> 直接用。

链路：SHGetFileInfoW(SHGFI_ICON) → HICON
     → GetIconInfo → hbmColor (HBITMAP)
     → GetDIBits 取 32 位 BGRA 像素
     → 手写 PNG 编码（zlib，标准库）

为什么要这么绕：P0 约定不装第三方依赖，而 Pillow / pywin32 都不在这个环境里；
图标本身也是「作品集观感」的一部分，值得用 60 行 ctypes 换掉一个依赖。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import struct
import zlib

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

SHGFI_ICON = 0x000000100
SHGFI_LARGEICON = 0x000000000   # 32×32
DIB_RGB_COLORS = 0
BI_RGB = 0

_shell32.SHGetFileInfoW.argtypes = [ctypes.c_wchar_p, wt.DWORD, ctypes.c_void_p, wt.UINT, wt.UINT]
_shell32.SHGetFileInfoW.restype = ctypes.c_size_t

_user32.GetIconInfo.argtypes = [wt.HICON, ctypes.c_void_p]
_user32.DestroyIcon.argtypes = [wt.HICON]
_user32.GetDC.argtypes = [wt.HWND]
_user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]

_gdi32.GetObjectW.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p]
_gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
                             ctypes.c_void_p, wt.UINT]
_gdi32.DeleteObject.argtypes = [wt.HANDLE]


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wt.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wt.DWORD),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wt.BOOL),
        ("xHotspot", wt.DWORD),
        ("yHotspot", wt.DWORD),
        ("hbmMask", wt.HBITMAP),
        ("hbmColor", wt.HBITMAP),
    ]


class BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wt.LONG),
        ("bmWidth", wt.LONG),
        ("bmHeight", wt.LONG),
        ("bmWidthBytes", wt.LONG),
        ("bmPlanes", wt.WORD),
        ("bmBitsPixel", wt.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def _png(size: int, rgba: bytes) -> bytes:
    """最小 PNG 编码（8 位 RGBA、逐行 filter=0）。"""
    stride = size * 4
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def _placeholder(size: int = 32) -> bytes:
    """读不到图标时用的中性占位：圆角方块 + 中心点。"""
    rgba = bytearray(size * size * 4)
    radius = 7
    cx = cy = size / 2
    for y in range(size):
        for x in range(size):
            # 圆角矩形：到边界矩形的距离
            dx = max(radius - x, x - (size - 1 - radius), 0)
            dy = max(radius - y, y - (size - 1 - radius), 0)
            inside = (dx * dx + dy * dy) <= radius * radius
            if not inside:
                continue
            dot = ((x - cx) ** 2 + (y - cy) ** 2) <= 9
            i = (y * size + x) * 4
            if dot:
                rgba[i:i + 4] = bytes((226, 232, 240, 235))
            else:
                rgba[i:i + 4] = bytes((148, 163, 184, 90))
    return _png(size, bytes(rgba))


def _extract(path: str) -> bytes | None:
    info = SHFILEINFOW()
    result = _shell32.SHGetFileInfoW(
        path, 0, ctypes.byref(info), ctypes.sizeof(info), SHGFI_ICON | SHGFI_LARGEICON
    )
    if not result or not info.hIcon:
        return None

    hicon = info.hIcon
    icon_info = ICONINFO()
    try:
        if not _user32.GetIconInfo(hicon, ctypes.byref(icon_info)):
            return None
        hbm = icon_info.hbmColor
        if not hbm:  # 单色图标没有颜色位图，直接占位
            return None

        bitmap = BITMAP()
        if not _gdi32.GetObjectW(hbm, ctypes.sizeof(BITMAP), ctypes.byref(bitmap)):
            return None
        width, height = bitmap.bmWidth, bitmap.bmHeight
        if width <= 0 or height <= 0 or width > 256 or height > 256:
            return None

        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        header.biWidth = width
        header.biHeight = -height      # 负数 = 自上而下
        header.biPlanes = 1
        header.biBitCount = 32
        header.biCompression = BI_RGB
        bmi = BITMAPINFO()
        bmi.bmiHeader = header

        buf = (ctypes.c_ubyte * (width * height * 4))()
        hdc = _user32.GetDC(None)
        try:
            if not _gdi32.GetDIBits(hdc, hbm, 0, height, buf,
                                    ctypes.byref(bmi), DIB_RGB_COLORS):
                return None
        finally:
            _user32.ReleaseDC(None, hdc)

        raw = bytes(buf)
        out = bytearray(len(raw))
        any_alpha = False
        for i in range(0, len(raw), 4):
            b, g, r, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
            out[i:i + 4] = bytes((r, g, b, a))
            if a:
                any_alpha = True
        if not any_alpha:  # 老式图标没有 alpha 通道，按不透明处理
            for i in range(3, len(out), 4):
                out[i] = 255

        if width == height:
            return _png(width, bytes(out))
        return _png(width, bytes(out))  # 非正方形极少见，前端按 object-fit 兜
    finally:
        if icon_info.hbmColor:
            _gdi32.DeleteObject(icon_info.hbmColor)
        if icon_info.hbmMask:
            _gdi32.DeleteObject(icon_info.hbmMask)
        _user32.DestroyIcon(hicon)


_cache: dict[str, bytes] = {}
_placeholder_png = _placeholder()


def png_for_path(path: str | None) -> bytes:
    """按 exe 路径取图标 PNG（内存缓存；读不到给占位图）。"""
    if not path:
        return _placeholder_png
    cached = _cache.get(path)
    if cached is not None:
        return cached
    png = None
    try:
        png = _extract(path)
    except Exception:  # noqa: BLE001 - 图标失败不能影响主流程
        png = None
    png = png or _placeholder_png
    if len(_cache) > 256:
        _cache.pop(next(iter(_cache)))
    _cache[path] = png
    return png
