#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包依赖安装器（不经过 pip）

为什么不用 pip：这台机器上 pip 的解包临时目录一旦落在工作区里，
连它的 ACL 都读不出来（Get-Acl 报 unauthorized），pip 自己被 Errno 13 挡住。
本脚本自己下载 wheel 再解包，全程只用标准库 —— 顺带也不污染全局 site-packages。

产物：<仓库>/.packenv/vendor/  （PyInstaller 及其依赖，供 PYTHONPATH 使用）
"""

from __future__ import annotations

import html
import os
import re
import sys
import urllib.request
import zipfile

# Windows 上 Python 默认按控制台代码页（cp1252/cp936）输出，print 中文会直接
# UnicodeEncodeError 退出 1 —— GitHub Actions 上就是这么红掉的（2026-12-06）。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent
if ROOT.name == "packaging":          # 放在 packaging/ 里时，根目录是上一层
    ROOT = ROOT.parent
ENV_DIR = ROOT / ".packenv"
VENDOR = ENV_DIR / "vendor"
WHEELS = ENV_DIR / "wheels"

# 索引源：默认清华镜像（国内快），失败自动退回官方 PyPI（GitHub Actions 上更稳）。
# 覆盖方式：CONSOLE_WHEEL_INDEX="https://a/simple/;https://b/simple/"
DEFAULT_INDEXES = [
    "https://pypi.tuna.tsinghua.edu.cn/simple/",
    "https://pypi.org/simple/",
]
INDEXES = [
    item.strip().rstrip("/") + "/"
    for item in (os.environ.get("CONSOLE_WHEEL_INDEX") or "").split(";")
    if item.strip()
] or DEFAULT_INDEXES

PACKAGES = [
    "pyinstaller",
    "pyinstaller-hooks-contrib",
    "altgraph",
    "packaging",
    "pefile",
    "pywin32-ctypes",
    "setuptools",
]

# 不再写死 cp312：按当前解释器生成标签，3.11/3.13 的 runner 也能用
PY_TAG = "cp%d%d" % sys.version_info[:2]
OK_TAGS = (
    "-py3-none-any.whl",
    "-py2.py3-none-any.whl",
    "-none-any.whl",
    "-py3-none-win_amd64.whl",
    "-%s-%s-win_amd64.whl" % (PY_TAG, PY_TAG),
)


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "console-pack/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def pick_wheel(page: str, pkg: str, page_url: str) -> str | None:
    links = re.findall(r'href="([^"]+\.whl(?:#[^"]*)?)"', page)
    candidates = []
    for href in links:
        url = urljoin(page_url, href)
        name = url.split("/")[-1].split("#")[0]
        if not name.lower().startswith(pkg.replace("-", "_").lower()) and \
                not name.lower().startswith(pkg.lower()):
            continue
        if not name.lower().endswith(OK_TAGS):
            continue
        numbers = tuple(int(n) for n in re.findall(r"\d+", name)[:4])
        candidates.append((numbers, url))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1]


def extract(wheel: Path, dest: Path) -> int:
    count = 0
    with zipfile.ZipFile(wheel) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = dest / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                out.write(src.read())
            count += 1
    return count


def main() -> int:
    VENDOR.mkdir(parents=True, exist_ok=True)
    WHEELS.mkdir(parents=True, exist_ok=True)
    print(f"[env ] Python {sys.version.split()[0]}  tag={PY_TAG}  win_amd64")
    print(f"[env ] index 顺序: {', '.join(INDEXES)}")

    for pkg in PACKAGES:
        url = None
        errors = []
        for base in INDEXES:
            page_url = base + pkg + "/"
            try:
                page = get(page_url).decode("utf-8", "replace")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{base} 索引页取不到 {exc}")
                continue
            url = pick_wheel(page, pkg, page_url)
            if url:
                print(f"[src ] {pkg} <- {base}")
                break
            errors.append(f"{base} 没有适配 {PY_TAG}/win_amd64 的 wheel")
        if not url:
            print(f"[FAIL] {pkg}: " + " | ".join(errors))
            return 1
        filename = html.unescape(url.split("/")[-1].split("#")[0])
        wheel = WHEELS / filename
        if not wheel.exists():
            data = get(url)
            wheel.write_bytes(data)
            print(f"[get ] {filename}  {len(data)/1024:.0f} KB")
        else:
            print(f"[skip] {filename}  已下载")
        print(f"[unp ] {filename}  {extract(wheel, VENDOR)} 个文件")

    sys.path.insert(0, str(VENDOR))
    import PyInstaller  # noqa: F401
    print(f"\nPyInstaller {PyInstaller.__version__} 可用 -> {VENDOR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

