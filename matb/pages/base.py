"""页面基类与通用布局辅助。"""

from __future__ import annotations

import tkinter as tk
from typing import Sequence

from ..theme import C, FONT
from ..widgets import Btn, Card, ScrollArea, txt


class BasePage(tk.Frame):
    key = ""
    title = ""
    subtitle = ""

    def __init__(self, master, app):
        super().__init__(master, bg=C["bg"])
        self.app = app
        self.scroll = ScrollArea(self, bg="bg", padx=24, pady=18)
        self.scroll.pack(fill="both", expand=True)
        self.root = self.scroll.inner
        self.build()

    # ------------------------------------------------------ 覆盖点
    def build(self) -> None:
        raise NotImplementedError

    def on_show(self) -> None:
        pass

    def on_snapshot(self, snap) -> None:
        pass

    # ------------------------------------------------------ 布局
    def card(self, title: str | None = None, desc: str | None = None,
             pady: tuple[int, int] = (0, 14)) -> Card:
        card = Card(self.root, title=title, desc=desc)
        card.pack(fill="x", pady=pady)
        return card

    def add(self, widget: tk.Widget, pady: tuple[int, int] = (0, 14)) -> tk.Widget:
        widget.pack(fill="x", pady=pady)
        return widget


def button_grid(parent, items: Sequence[tuple], cols: int = 3, gap: int = 8,
                bg: str = "card") -> tk.Frame:
    """items: (text, command, variant) 或 (text, command)"""
    grid = tk.Frame(parent, bg=C[bg])
    for idx, item in enumerate(items):
        text, cmd = item[0], item[1]
        variant = item[2] if len(item) > 2 else "default"
        row, col = divmod(idx, cols)
        btn = Btn(grid, text, cmd, variant=variant)
        btn.grid(row=row, column=col, sticky="ew",
                 padx=(0 if col == 0 else gap, 0),
                 pady=(0 if row == 0 else gap, 0))
    for col in range(cols):
        grid.columnconfigure(col, weight=1, uniform="btn")
    return grid


def section_label(parent, text: str, bg: str = "card") -> tk.Label:
    lb = txt(parent, text, "small_bold", "text_dim", bg=bg)
    lb.pack(anchor="w", pady=(2, 6))
    return lb


def hint(parent, text: str, bg: str = "card", color: str = "muted") -> tk.Label:
    lb = tk.Label(parent, text=text, font=FONT["tiny"], fg=C[color], bg=C[bg],
                  anchor="w", justify="left", wraplength=760, bd=0)
    lb.pack(fill="x")
    return lb


def mono_path(parent, text: str, bg: str = "card", limit: int = 60) -> tk.Label:
    from ..widgets import ellipsize
    lb = tk.Label(parent, text=ellipsize(text or "—", limit), font=FONT["mono_sm"],
                  fg=C["muted"], bg=C[bg], anchor="w", bd=0)
    lb.pack(fill="x")
    return lb
