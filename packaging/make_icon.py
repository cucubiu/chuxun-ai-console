#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成控制台图标 app.ico

视觉语言直接沿用网页 favicon（深色圆角方块 + 品牌青），把面板上「五个服务围成一圈」
画成五个彩色小点，中心是品牌青圆环。多尺寸（16..256），Windows 会自己挑。

需要 Pillow（本机已有）。产物：<仓库>/app.ico 与 app-preview.png
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
if ROOT.name == "packaging":
    ROOT = ROOT.parent

BG_TOP = (13, 20, 34)        # #0d1422
BG_BOTTOM = (8, 12, 22)      # #080c16
BORDER = (40, 56, 84)
CORE = (45, 212, 191)        # #2dd4bf 品牌青
ACCENTS = [
    (34, 211, 238),          # ollama    cyan
    (167, 139, 250),         # comfyui   violet
    (96, 165, 250),          # workbench blue
    (244, 114, 182),         # astrbot   pink
    (251, 191, 36),          # vcclient  amber
]

SIZE = 1024  # 先大画再缩，边缘才干净


def build() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # 背景：圆角方块 + 上下渐变
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, SIZE - 1, SIZE - 1), radius=int(SIZE * 0.22), fill=255
    )
    grad = Image.new("RGBA", (SIZE, SIZE))
    gd = ImageDraw.Draw(grad)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        gd.line(
            [(0, y), (SIZE, y)],
            fill=tuple(
                int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)
            ) + (255,),
        )
    img.paste(grad, (0, 0), mask)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (3, 3, SIZE - 4, SIZE - 4), radius=int(SIZE * 0.22),
        outline=BORDER + (255,), width=max(2, SIZE // 200),
    )

    # 外圈淡环，暗示面板上的圆环
    ring_r = int(SIZE * 0.335)
    cx = cy = SIZE / 2
    draw.ellipse(
        (cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r),
        outline=(45, 212, 191, 46), width=max(2, SIZE // 160),
    )

    # 五个服务点（正上方开始顺时针）
    dot = int(SIZE * 0.088)
    orbit = int(SIZE * 0.335)
    for i, color in enumerate(ACCENTS):
        angle = math.radians(-90 + i * 72)
        x = cx + orbit * math.cos(angle)
        y = cy + orbit * math.sin(angle)
        glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse(
            (x - dot * 1.9, y - dot * 1.9, x + dot * 1.9, y + dot * 1.9),
            fill=color + (120,),
        )
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(SIZE // 90)))
        draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=color + (255,))

    # 中心品牌青环（实心点缩小后会糊成乒乓球，圆环才是面板的视觉语言）
    core_r = int(SIZE * 0.135)
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        (cx - core_r * 1.9, cy - core_r * 1.9, cx + core_r * 1.9, cy + core_r * 1.9),
        fill=CORE + (120,),
    )
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(SIZE // 45)))
    draw.ellipse(
        (cx - core_r, cy - core_r, cx + core_r, cy + core_r),
        outline=CORE + (255,), width=max(3, int(SIZE * 0.026)),
    )
    return img


def main() -> None:
    big = build()
    png = ROOT / "app-preview.png"
    big.save(png)

    ico = ROOT / "app.ico"
    big.save(
        ico,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"ico  {ico}  {ico.stat().st_size/1024:.1f} KB")
    print(f"png  {png}  {png.stat().st_size/1024:.1f} KB")


if __name__ == "__main__":
    main()
