#!/usr/bin/env python3
"""生成应用图标 assets/icon.png（1024×1024）。

图标与侧边栏左上角标识完全一致：圆角绿底 + 深色终端提示符 (>_)。
需要 Pillow：pip3 install pillow
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

SIZE = 1024
BRAND = (61, 220, 132, 255)      # #3ddc84
INK = (6, 33, 15, 255)           # #06210f
RADIUS = int(SIZE * 0.255)


def main() -> None:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(canvas)

    # 圆角方块
    pen.rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), radius=RADIUS, fill=BRAND)

    # 终端提示符 >_
    width = int(SIZE * 0.088)
    left = SIZE * 0.29
    tip = SIZE * 0.50
    top = SIZE * 0.29
    bottom = SIZE * 0.71
    pen.line([(left, top), (tip, SIZE * 0.5), (left, bottom)], fill=INK,
             width=width, joint="curve")
    pen.line([(SIZE * 0.55, bottom), (SIZE * 0.76, bottom)], fill=INK, width=width)
    for x, y in ((left, top), (left, bottom), (SIZE * 0.76, bottom)):
        pen.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=INK)

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    canvas.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
