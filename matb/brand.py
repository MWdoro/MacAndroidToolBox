"""品牌标识：侧边栏、关于页与应用图标共用的图形。"""

from __future__ import annotations

import tkinter as tk

from .widgets import round_rect

BRAND = "#3ddc84"
BRAND_INK = "#06210f"


def draw_logo(canvas: tk.Canvas, size: int = 34, x: int = 0, y: int = 0,
              radius: float | None = None) -> None:
    """绘制圆角方块 + 终端提示符（>_），与 Dock 图标保持一致。"""
    r = radius if radius is not None else size * 0.255
    round_rect(canvas, x + 0.5, y + 0.5, x + size - 0.5, y + size - 0.5,
               r, BRAND, None, 0)
    width = max(1.6, size * 0.088)
    left = x + size * 0.29
    tip = x + size * 0.50
    top = y + size * 0.29
    bottom = y + size * 0.71
    canvas.create_line(left, top, tip, y + size * 0.5, left, bottom,
                       fill=BRAND_INK, width=width, capstyle="round",
                       joinstyle="round")
    canvas.create_line(x + size * 0.55, bottom, x + size * 0.76, bottom,
                       fill=BRAND_INK, width=width, capstyle="round")
