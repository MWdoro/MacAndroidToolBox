"""自绘 UI 组件：圆角卡片 / 按钮 / 胶囊 / 输入框 / 表格 / 控制台。

Tk 原生控件不支持圆角，这里用 Canvas 绘制圆角矩形并在其中嵌入内容框架，
因此界面在 macOS 上也不受 Aqua 外观影响，深浅色都能精确控制。
"""

from __future__ import annotations

import math
import os
import queue
import sys
import tkinter as tk
import unicodedata
from tkinter import filedialog, ttk
from typing import Callable, Iterable, Sequence

from .theme import C, CURSOR_HAND, FONT, mix, shade

# ------------------------------------------------------------------ 基础


def txt(parent, text: str, font: str = "body", fg: str = "text", bg: str = "card",
        **kw) -> tk.Label:
    return tk.Label(parent, text=text, font=FONT[font], fg=C[fg], bg=C[bg],
                    bd=0, **kw)


def hline(parent, color: str = "border", bg: str = "card") -> tk.Frame:
    line = tk.Frame(parent, bg=C[color], height=1)
    line.pack(fill="x", pady=0)
    return line


def dot(parent, color: str = "accent", size: int = 8, bg: str = "card") -> tk.Canvas:
    c = tk.Canvas(parent, width=size, height=size, bg=C.get(bg, bg), highlightthickness=0, bd=0)
    c.create_oval(0, 0, size - 1, size - 1, fill=C.get(color, color), outline="")
    return c


def wrap_cjk(text: str, units: int = 58) -> str:
    """按显示宽度换行（中文按 2 列计），弥补 Tk 只在空格处断行的问题。"""
    lines: list[str] = []
    for para in str(text).split("\n"):
        current, width = "", 0
        for ch in para:
            ch_width = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            if (width + ch_width > units and current
                    and ch not in "，。、；：！？）】》”’%"):
                lines.append(current)
                current, width = "", 0
            current += ch
            width += ch_width
        lines.append(current)
    return "\n".join(lines)


def ellipsize(text: str, limit: int = 46) -> str:
    text = str(text or "")
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def outside_bg(master, fallback: str = "card") -> str:
    try:
        value = master.cget("bg")
        if value:
            return value
    except Exception:
        pass
    return C[fallback]


# ------------------------------------------------------------------ 圆角绘制


def _round_path(x0: float, y0: float, x1: float, y1: float, r: float) -> list[float]:
    """圆角矩形的矢量路径（顺时针，从左上角弧起点开始），弧按 ~1px 采样。"""
    steps = max(4, int(round(r)))
    coords: list[float] = []
    for cx, cy, a0 in ((x0 + r, y0 + r, 180.0), (x1 - r, y0 + r, 270.0),
                       (x1 - r, y1 - r, 0.0), (x0 + r, y1 - r, 90.0)):
        for i in range(steps + 1):
            angle = math.radians(a0 + 90.0 * i / steps)
            coords.append(cx + r * math.cos(angle))
            coords.append(cy + r * math.sin(angle))
    return coords


def round_rect(canvas: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
               radius: float, fill: str | None, outline: str | None = None,
               width: int = 1, tags: str | tuple = ()) -> None:
    """在 Canvas 上绘制圆角矩形。

    整个形状是**一条矢量路径**，填充与描边由同一个 polygon 完成：
    - 矢量交给系统按设备像素绘制，高分屏不会出现位图放大后的 2×2 色块（发虚）；
    - 填充与描边共用同一条边界，Tk 先填后描，不可能在两者之间漏出背景色（切边/断口）；
    - 路径整体内缩半个线宽，1px 描边完整落在画布内，不会被画布边缘裁掉半条。
    """
    if x1 - x0 < 2 or y1 - y0 < 2 or not (fill or outline):
        return
    r = float(max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2)))
    if r < 1.5:
        if fill or outline:
            canvas.create_rectangle(x0, y0, x1, y1, fill=fill or "",
                                    outline=outline or "", width=width, tags=tags)
        return
    stroke = bool(outline) and width > 0
    # 填充与描边共用**同一条路径**：Tk 先填后描，两者边界必然重合，
    # 不会出现「填充与描边之间漏出背景色」的 1px 断口（切边）。
    inset = width / 2 if stroke else 0.0
    path = _round_path(x0 + inset, y0 + inset, x1 - inset, y1 - inset,
                       max(0.5, r - inset))
    canvas.create_polygon(path, fill=fill or "",
                          outline=outline if stroke else "",
                          width=width if stroke else 0, tags=tags)


class RoundPanel(tk.Frame):
    """圆角面板：Canvas 画底，内部内容框架自动撑开高度。"""

    def __init__(self, master, bg: str = "card", radius: int = 16,
                 padx: int = 18, pady: int = 16, border: bool = True,
                 accent: str | None = None, fit_content: bool = False, **kw):
        background = outside_bg(master)
        super().__init__(master, bg=background, bd=0, highlightthickness=0, **kw)
        self._bg_key = bg
        self._outside = background
        self._radius = radius
        self._padx = padx
        self._pady = pady
        self._border = border
        self._accent = accent
        self._fit_content = fit_content

        self.canvas = tk.Canvas(self, bg=background, bd=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=C[bg])
        self._win = self.canvas.create_window(padx, pady, window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._on_content)
        self.canvas.bind("<Configure>", self._on_canvas)

    def _on_content(self, _event=None) -> None:
        height = self.content.winfo_reqheight() + 2 * self._pady + 3
        if abs(int(self.canvas.cget("height") or 0) - height) > 1:
            self.canvas.configure(height=height)
        if self._fit_content:
            width = self.content.winfo_reqwidth() + 2 * self._padx
            if abs(int(self.canvas.cget("width")) - width) > 2:
                self.canvas.configure(width=width)
        self._draw()

    def _on_canvas(self, event=None) -> None:
        width = self.canvas.winfo_width()
        if width > 2 * self._padx:
            self.canvas.itemconfigure(self._win, width=width - 2 * self._padx)
        self._draw()

    def _draw(self) -> None:
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w <= 4 or h <= 4:
            return
        c.delete("panel")
        round_rect(c, 0.5, 0.5, w - 0.5, h - 0.5, self._radius, C[self._bg_key],
                   C["border"] if self._border else None, 1, tags="panel")
        if self._accent:
            round_rect(c, 1, 13, 4.5, h - 13, 1.75, C[self._accent], None, 0, tags="panel")
        c.tag_lower("panel", self._win)


# ------------------------------------------------------------------ 卡片


class Card(RoundPanel):
    """圆角卡片，body 用于放内容。"""

    def __init__(self, master, title: str | None = None, desc: str | None = None,
                 padx: int = 18, pady: int = 16, bg: str = "card", **kw):
        super().__init__(master, bg=bg, radius=16, padx=padx, pady=pady, **kw)
        self.inner = self.content
        self.head = None
        self.head_right = None
        if title:
            self.head = tk.Frame(self.inner, bg=C[bg])
            self.head.pack(fill="x")
            left = tk.Frame(self.head, bg=C[bg])
            left.pack(side="left", fill="x", expand=True)
            txt(left, title, "h1", bg=bg).pack(anchor="w")
            if desc:
                txt(left, desc, "small", "muted", bg=bg).pack(anchor="w", pady=(3, 0))
            self.head_right = tk.Frame(self.head, bg=C[bg])
            self.head_right.pack(side="right", anchor="ne")
        self.body = tk.Frame(self.inner, bg=C[bg])
        self.body.pack(fill="both", expand=True, pady=(12 if title else 0, 0))


class Banner(RoundPanel):
    """左侧色条的圆角提示条。"""

    KINDS = {
        "info": ("blue", "提示"),
        "warn": ("warn", "注意"),
        "danger": ("danger", "警告"),
        "ok": ("accent", "完成"),
    }

    def __init__(self, master, text: str, kind: str = "info", tag: str | None = None):
        color, label = self.KINDS.get(kind, self.KINDS["info"])
        super().__init__(master, bg="card2", radius=12, padx=16, pady=11, accent=color)
        head = tk.Frame(self.content, bg=C["card2"])
        head.pack(fill="x")
        txt(head, tag or label, "small_bold", color, bg="card2").pack(side="left")
        self.label = tk.Label(self.content, text=text, font=FONT["small"],
                              fg=C["text_dim"], bg=C["card2"], justify="left",
                              anchor="w", wraplength=760, bd=0)
        self.label.pack(fill="x", pady=(2, 0))


# ------------------------------------------------------------------ 按钮


def btn_style(variant: str) -> dict:
    """按当前主题计算按钮配色。"""
    if variant == "primary":
        bg = C["accent"]
        fg = C["accent_ink"]
        return dict(bg=bg, fg=fg, hover=shade(bg, 0.14), active=shade(bg, -0.10),
                    border=bg, disabled_bg=mix(bg, C["card"], 0.70),
                    disabled_fg=mix(fg, C["card"], 0.55))
    if variant == "danger":
        bg = mix(C["danger"], C["card"], 0.86)
        fg = C["danger"]
        return dict(bg=bg, fg=fg, hover=mix(C["danger"], C["card"], 0.78),
                    active=mix(C["danger"], C["card"], 0.92),
                    border=mix(C["danger"], C["card"], 0.55), disabled_bg=bg,
                    disabled_fg=C["muted"])
    if variant == "warn":
        bg = mix(C["warn"], C["card"], 0.86)
        fg = C["warn"]
        return dict(bg=bg, fg=fg, hover=mix(C["warn"], C["card"], 0.78),
                    active=mix(C["warn"], C["card"], 0.92),
                    border=mix(C["warn"], C["card"], 0.55), disabled_bg=bg,
                    disabled_fg=C["muted"])
    if variant == "outline":
        bg = C["card"]
        return dict(bg=bg, fg=C["text"], hover=C["card2"], active=shade(C["card2"], -0.04),
                    border=C["border_hi"], disabled_bg=bg, disabled_fg=C["muted"])
    if variant == "ghost":
        bg = C["card"]
        return dict(bg=bg, fg=C["text_dim"], hover=C["card2"], active=C["card2"],
                    border=bg, disabled_bg=bg, disabled_fg=C["muted"])
    bg = C["card2"]
    return dict(bg=bg, fg=C["text"], hover=C["card_hover"], active=shade(C["card2"], -0.05),
                border=C["border"], disabled_bg=bg, disabled_fg=C["muted"])


class Btn(tk.Canvas):
    """圆角扁平按钮，支持 hover / 按下 / 禁用。"""

    def __init__(self, master, text: str, command: Callable[[], None] | None = None,
                 variant: str = "default", size: str = "md", width: int | None = None,
                 bg: str | None = None, **kw):
        self._font = FONT["small_bold"] if size == "sm" else FONT["body_bold"]
        self._padx = 13 if size == "sm" else 17
        self._pady = 6 if size == "sm" else 8
        self._variant = variant
        self._st = btn_style(variant)
        self._enabled = True
        self._command = command
        self.text = text
        self._fixed_width = width
        w, h = self._measure(text)
        super().__init__(master, width=w, height=h, bg=bg or outside_bg(master),
                         bd=0, highlightthickness=0, cursor=CURSOR_HAND, **kw)
        self._last_size = (0, 0)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    # -------------------------------------------------- 绘制
    def _measure(self, text: str) -> tuple[int, int]:
        if self._fixed_width:
            return self._fixed_width, self._font.metrics("linespace") + 2 * self._pady
        return (self._font.measure(text) + 2 * self._padx,
                self._font.metrics("linespace") + 2 * self._pady)

    def _on_configure(self, event) -> None:
        size = (event.width, event.height)
        if size != self._last_size:
            self._last_size = size
            self._draw()

    def _size(self) -> tuple[int, int]:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1:
            w = int(self.cget("width"))
        if h <= 1:
            h = int(self.cget("height"))
        return w, h

    def _paint(self, fill: str, fg: str) -> None:
        w, h = self._size()
        self.delete("all")
        # 内缩 0.5px，避免 1px 描边被画布边缘裁掉（否则圆角看起来像被切平）
        round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5,
                   min(9, (h - 1) / 2), fill, self._st["border"], 1)
        self.create_text(w / 2, h / 2 + 0.5, text=self.text, fill=fg,
                         font=self._font, anchor="center")

    def _draw(self) -> None:
        st = self._st
        fill = st["bg"] if self._enabled else st["disabled_bg"]
        fg = st["fg"] if self._enabled else st["disabled_fg"]
        self._paint(fill, fg)

    # -------------------------------------------------- 状态
    def _on_enter(self, _e=None):
        if self._enabled:
            self._paint(self._st["hover"], self._st["fg"])

    def _on_leave(self, _e=None):
        if self._enabled:
            self._draw()

    def _on_press(self, _e=None):
        if self._enabled:
            self._paint(self._st["active"], self._st["fg"])

    def _on_release(self, _e=None):
        if not self._enabled:
            return
        self._on_enter()
        if self._command:
            self._command()

    # -------------------------------------------------- API
    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self.configure(cursor=CURSOR_HAND if flag else "arrow")
        self._draw()

    def set_text(self, text: str) -> None:
        self.text = text
        if not self._fixed_width:
            w, h = self._measure(text)
            self.configure(width=w, height=h)
        self._draw()

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self._st = btn_style(variant)
        self._draw()

    def configure_command(self, cmd: Callable[[], None]) -> None:
        self._command = cmd


class Pill(tk.Canvas):
    """圆角状态胶囊：小圆点 + 文本。"""

    KIND_COLORS = {
        "ok": "accent", "idle": "border_hi", "warn": "warn",
        "err": "danger", "info": "blue",
    }

    def __init__(self, master, text: str = "", kind: str = "idle", bg: str | None = None):
        self._font = FONT["tiny"]
        self._text = text
        self._kind = kind
        w, h = self._measure(text)
        super().__init__(master, width=w, height=h, bg=bg or outside_bg(master),
                         bd=0, highlightthickness=0)
        self._draw()

    def _measure(self, text: str) -> tuple[int, int]:
        return self._font.measure(text) + 34, 22

    def _draw(self) -> None:
        w, h = int(self.cget("width")), int(self.cget("height"))
        color = C[self.KIND_COLORS.get(self._kind, "border_hi")]
        self.delete("all")
        round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, (h - 1) / 2,
                   C["card2"], C["border"], 1)
        cy = h / 2
        self.create_oval(10, cy - 3.5, 17, cy + 3.5, fill=color, outline="")
        fg = C["text_dim"] if self._kind == "idle" else C["text"]
        self.create_text(23, cy + 0.5, text=self._text, fill=fg, font=self._font,
                         anchor="w")

    def set(self, text: str, kind: str = "idle") -> None:
        self._text = text
        self._kind = kind
        w, _ = self._measure(text)
        self.configure(width=w)
        self._draw()


# ------------------------------------------------------------------ 输入框


class RoundedInput(tk.Frame):
    """圆角输入框：Canvas 画边框，内嵌无边框 Entry。"""

    def __init__(self, master, textvariable: tk.StringVar | None = None,
                 font: str | tk.Font = "small", height: int = 34, radius: int = 9,
                 chars: int | None = None, width: int | None = None,
                 show: str | None = None, bg: str | None = None,
                 mono: bool = False, **kw):
        if width and not chars:
            chars = int(width)
        font_obj = font if hasattr(font, "measure") else FONT[str(font)]
        if mono:
            font_obj = FONT["mono"]
        outer = bg or outside_bg(master)
        px_width = chars * font_obj.measure("0") + 26 if chars else 1
        super().__init__(master, bg=outer, height=height, width=px_width, **kw)
        self._height = height
        self._radius = radius
        self._focused = False
        self._bg_key = "card2"
        self.canvas = tk.Canvas(self, bg=outer, bd=0, highlightthickness=0,
                                height=height, width=px_width)
        self.canvas.pack(fill="both", expand=True)
        self.entry = ttk.Entry(self.canvas, textvariable=textvariable,
                               style="M.Flat.TEntry", font=font_obj,
                               show=show or "")
        self._win = self.canvas.create_window(11, height // 2, window=self.entry,
                                              anchor="w")
        self.canvas.bind("<Configure>", self._on_resize)
        self.entry.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._set_focus(False))
        self._draw()

    def _on_resize(self, event=None) -> None:
        width = self.canvas.winfo_width()
        self.canvas.itemconfigure(self._win, width=max(10, width - 22))
        self._draw()

    def _set_focus(self, flag: bool) -> None:
        self._focused = flag
        self._draw()

    def _draw(self) -> None:
        w = self.canvas.winfo_width()
        h = self._height
        if w <= 2:
            w = max(int(self.cget("width")), 24)
        self.canvas.delete("box")
        border = C["border_hi"] if self._focused else C["border"]
        round_rect(self.canvas, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                   C[self._bg_key], border, 1, tags="box")
        self.canvas.tag_lower("box", self._win)

    # -------------------------------------------------- 便捷转发
    def get(self) -> str:
        return self.entry.get()

    def set(self, value: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, value)

    def focus_set(self) -> None:
        self.entry.focus_set()

    def bind_entry(self, sequence: str, func) -> None:
        self.entry.bind(sequence, func)

    def configure(self, **kw):  # type: ignore[override]
        entry_keys = {"foreground", "background", "state", "show", "justify"}
        entry_kw = {k: v for k, v in kw.items() if k in entry_keys}
        if entry_kw:
            self.entry.configure(**entry_kw)
        rest = {k: v for k, v in kw.items() if k not in entry_keys}
        if rest:
            super().configure(**rest)


class RoundedCombo(tk.Frame):
    """圆角下拉框：无边框 Combobox + 自绘箭头。"""

    def __init__(self, master, textvariable: tk.StringVar | None = None,
                 values: Sequence[str] = (), readonly: bool = True,
                 chars: int = 10, font: str | tk.Font = "small",
                 height: int = 34, radius: int = 9,
                 bg: str | None = None, **kw):
        font_obj = font if hasattr(font, "measure") else FONT[str(font)]
        outer = bg or outside_bg(master)
        px_width = chars * font_obj.measure("0") + 40
        super().__init__(master, bg=outer, height=height, width=px_width, **kw)
        self._height = height
        self._radius = radius
        self._focused = False
        self.canvas = tk.Canvas(self, bg=outer, bd=0, highlightthickness=0,
                                height=height, width=px_width)
        self.canvas.pack(fill="both", expand=True)
        self.combo = ttk.Combobox(self.canvas, textvariable=textvariable,
                                  values=list(values),
                                  state="readonly" if readonly else "normal",
                                  style="M.Bare.TCombobox", font=font_obj)
        self._win = self.canvas.create_window(11, height // 2, window=self.combo,
                                              anchor="w")
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Button-1>", self._post)
        self.combo.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.combo.bind("<FocusOut>", lambda e: self._set_focus(False))
        self._draw()

    def _on_resize(self, event=None) -> None:
        width = self.canvas.winfo_width()
        self.canvas.itemconfigure(self._win, width=max(20, width - 40))
        self._draw()

    def _set_focus(self, flag: bool) -> None:
        self._focused = flag
        self._draw()

    def _post(self, _event=None) -> None:
        try:
            self.combo.tk.call("ttk::combobox::Post", self.combo._w)
        except Exception:
            pass

    def _draw(self) -> None:
        w = self.canvas.winfo_width()
        h = self._height
        if w <= 2:
            w = max(int(self.cget("width")), 60)
        self.canvas.delete("box")
        border = C["border_hi"] if self._focused else C["border"]
        round_rect(self.canvas, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                   C["card2"], border, 1, tags="box")
        cx, cy = w - 15, h / 2
        self.canvas.create_line(cx - 4, cy - 2, cx, cy + 2.5, cx + 4, cy - 2,
                                fill=C["text_dim"], width=1.6,
                                capstyle="round", joinstyle="round", tags="box")
        self.canvas.tag_lower("box", self._win)

    def get(self) -> str:
        return self.combo.get()

    def set(self, value: str) -> None:
        self.combo.set(value)

    def bind_combo(self, sequence: str, func) -> None:
        self.combo.bind(sequence, func)

    def configure(self, **kw):  # type: ignore[override]
        combo_keys = {"values", "state", "foreground", "background", "width"}
        combo_kw = {k: v for k, v in kw.items() if k in combo_keys}
        if combo_kw:
            self.combo.configure(**combo_kw)
        rest = {k: v for k, v in kw.items() if k not in combo_keys}
        if rest:
            super().configure(**rest)


# ------------------------------------------------------------------ 表格


class DataTable(tk.Frame):
    """带空状态提示的 Treeview。"""

    def __init__(self, master, columns: Sequence[tuple[str, str, int]],
                 height: int = 4, bg: str = "card", select_cb: Callable | None = None):
        super().__init__(master, bg=C[bg])
        self._bg = bg
        self._max_rows = height
        self.columns = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings",
                                 height=height, style="M.Treeview", selectmode="browse")
        for key, title, width in columns:
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, minwidth=60, anchor="w", stretch=True)
        self.tree.tag_configure("dim", foreground=C["muted"])
        self.tree.tag_configure("good", foreground=C["accent_dim"])
        self.tree.tag_configure("bad", foreground=C["danger"])
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview,
                                 style="M.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=self.vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = txt(self, "暂无可显示的数据", "small", "muted", bg=bg)
        self._show_empty(True)
        self._suppress_select = False
        self._select_cb = select_cb
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _on_select(self, _event=None) -> None:
        if self._suppress_select or not self._select_cb:
            return
        self._select_cb(self.selected())

    def _show_empty(self, flag: bool) -> None:
        if flag:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.empty.place_forget()

    def set_rows(self, rows: Iterable[tuple[Sequence[str], str]]) -> None:
        previous = self.selected()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        count = 0
        for values, tag in rows:
            self.tree.insert("", "end", values=tuple(values), tags=(tag,) if tag else ())
            count += 1
        self._show_empty(count == 0)
        self.tree.configure(height=max(2, min(self._max_rows, count)))
        if previous:
            self._suppress_select = True
            for iid in self.tree.get_children():
                values = self.tree.item(iid, "values")
                if values and str(values[0]) == str(previous[0]):
                    self.tree.selection_set(iid)
                    self.tree.focus(iid)
                    break
            self._suppress_select = False
        self.after(20, self._sync_scrollbar)

    def _sync_scrollbar(self) -> None:
        try:
            first, last = self.tree.yview()
        except Exception:
            return
        if first <= 0.0 and last >= 1.0:
            self.vsb.pack_forget()
        elif not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y")

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return self.tree.item(sel[0], "values")

    def select_first(self) -> None:
        kids = self.tree.get_children()
        if kids:
            self.tree.selection_set(kids[0])
            self.tree.focus(kids[0])


# ------------------------------------------------------------------ 滚动区

_SCROLL_AREAS: list["ScrollArea"] = []


class ScrollArea(tk.Frame):
    def __init__(self, master, bg: str = "bg", padx: int = 22, pady: int = 18):
        super().__init__(master, bg=C[bg])
        self._bg = bg
        self._padx, self._pady = padx, pady
        self.canvas = tk.Canvas(self, bg=C[bg], highlightthickness=0, bd=0,
                                yscrollincrement=18)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                 style="M.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner = tk.Frame(self.canvas, bg=C[bg])
        self._win = self.canvas.create_window((padx, pady), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._sync_region)
        self.canvas.bind("<Configure>", self._sync_width)
        _SCROLL_AREAS.append(self)

    def _on_scroll(self, first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.vsb.pack_forget()
        else:
            if not self.vsb.winfo_ismapped():
                self.vsb.pack(side="right", fill="y")
        self.vsb.set(first, last)

    def _sync_region(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _sync_width(self, event):
        self.canvas.itemconfigure(self._win, width=max(200, event.width - 2 * self._padx))
        self._sync_region()

    def scroll(self, units: int):
        self.canvas.yview_scroll(units, "units")


def _find_area(widget) -> ScrollArea | None:
    cur = widget
    while cur is not None:
        if isinstance(cur, ScrollArea):
            return cur
        cur = getattr(cur, "master", None)
    return None


def handle_mousewheel(event, x11_step: int = 0):
    """全局滚轮分发：只滚动指针所在的滚动区，文本框/表格自己处理。"""
    try:
        w = event.widget.winfo_containing(event.x_root, event.y_root)
    except Exception:
        return None
    cur = w
    while cur is not None:
        if isinstance(cur, (tk.Text, tk.Listbox, ttk.Treeview)):
            return None
        cur = getattr(cur, "master", None)
    area = _find_area(w) if w is not None else None
    if area is None:
        return None
    if x11_step:
        area.scroll(x11_step)
    else:
        delta = event.delta
        if sys.platform == "darwin":
            step = -delta
        else:
            step = -int(delta / 120) if abs(delta) >= 120 else -delta
        area.scroll(step)
    return "break"


# ------------------------------------------------------------------ 控制台


class Console(RoundPanel):
    """底部命令控制台：命令高亮、错误着色、可复制/保存/清空/停止。"""

    def __init__(self, master, app, height: int = 7):
        super().__init__(master, bg="card", radius=14, padx=10, pady=7)
        self.app = app
        self._queue: queue.Queue = queue.Queue()
        self._autoscroll = True
        self._collapsed = True
        self._height = height
        self._alive = True

        head = tk.Frame(self.content, bg=C["card"], height=32)
        head.pack(fill="x")
        head.pack_propagate(False)
        self.status_dot = dot(head, "muted", 7)
        self.status_dot.pack(side="left", pady=(1, 0))
        txt(head, "控制台", "small_bold", "text_dim").pack(side="left", padx=(7, 8))
        self.status = txt(head, "就绪", "tiny", "muted")
        self.status.pack(side="left")

        self.btn_toggle = Btn(head, "展开", self.toggle, variant="ghost", size="sm")
        self.btn_toggle.pack(side="right")
        self.btn_clear = Btn(head, "清空", self.clear, variant="ghost", size="sm")
        self.btn_clear.pack(side="right", padx=2)
        self.btn_save = Btn(head, "保存日志", self.save, variant="ghost", size="sm")
        self.btn_save.pack(side="right", padx=2)
        self.btn_copy = Btn(head, "复制", self.copy, variant="ghost", size="sm")
        self.btn_copy.pack(side="right", padx=2)
        self.btn_stop = Btn(head, "停止", self.stop, variant="danger", size="sm")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_stop.set_enabled(False)

        self.text_wrap = tk.Frame(self.content, bg=C["console"])
        self.text = tk.Text(self.text_wrap, bg=C["console"], fg=C["text"], bd=0,
                            highlightthickness=0, insertbackground=C["text"],
                            font=FONT["mono_sm"], wrap="word", height=height,
                            padx=10, pady=8, spacing1=1, spacing3=1,
                            selectbackground=C["border_hi"], selectforeground=C["text"])
        self.vsb = ttk.Scrollbar(self.text_wrap, orient="vertical", command=self.text.yview,
                                 style="M.Vertical.TScrollbar")
        self.text.configure(yscrollcommand=self.vsb.set)
        self.text.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")

        self.text.tag_configure("cmd", foreground=C["blue"], spacing1=6)
        self.text.tag_configure("out", foreground=C["text_dim"])
        self.text.tag_configure("ok", foreground=C["accent"])
        self.text.tag_configure("err", foreground=C["danger"])
        self.text.tag_configure("warn", foreground=C["warn"])
        self.text.tag_configure("dim", foreground=C["muted"])
        self.text.tag_configure("time", foreground=C["muted"])
        self.text.configure(state="disabled")
        self.after(40, self._drain)

    # -------------------------------------------------- 写入
    def _append(self, lines: list[tuple[str, str]]) -> None:
        if not self._alive:
            return
        at_bottom = self.text.yview()[1] >= 0.999
        self.text.configure(state="normal")
        for text, tag in lines:
            self.text.insert("end", text + "\n", tag)
        total = int(self.text.index("end-1c").split(".")[0])
        if total > 4000:
            self.text.delete("1.0", f"{total - 3000}.0")
        self.text.configure(state="disabled")
        if self._autoscroll and at_bottom:
            self.text.see("end")

    def _drain(self) -> None:
        if not self._alive:
            return
        try:
            if not self.winfo_exists():
                self._alive = False
                return
            batch = []
            while len(batch) < 400:
                try:
                    batch.append(self._queue.get_nowait())
                except queue.Empty:
                    break
            if batch:
                self._append(batch)
            self.after(40, self._drain)
        except tk.TclError:
            self._alive = False

    def log(self, text: str, tag: str = "out") -> None:
        self._queue.put((str(text), tag))

    def command(self, text: str) -> None:
        self._queue.put((f"❯ {text}", "cmd"))
        if self._collapsed:
            self.app.post(self.expand)

    def expand(self) -> None:
        if self._collapsed:
            self._collapsed = False
            self._apply_collapse()

    def _apply_collapse(self) -> None:
        if self._collapsed:
            self.text_wrap.pack_forget()
            self.btn_toggle.set_text("展开")
        else:
            self.text_wrap.pack(fill="both", expand=True, pady=(6, 2))
            self.btn_toggle.set_text("折叠")
            self.text.see("end")

    def set_status(self, text: str, kind: str = "muted") -> None:
        self.status.configure(text=text, fg=C.get(kind, C["muted"]))
        try:
            self.status_dot.itemconfigure(1, fill=C.get(kind, C["muted"]))
        except Exception:
            pass

    # -------------------------------------------------- 工具栏
    def copy(self) -> None:
        content = self.text.get("1.0", "end-1c")
        self.clipboard_clear()
        self.clipboard_append(content)
        self.app.toast("控制台内容已复制", "ok")

    def save(self) -> None:
        default = os.path.expanduser("~/Desktop/matb-log.txt")
        path = filedialog.asksaveasfilename(
            parent=self, title="保存控制台日志", defaultextension=".txt",
            initialfile=os.path.basename(default), initialdir=os.path.dirname(default),
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.text.get("1.0", "end-1c"))
            self.app.toast(f"日志已保存到 {ellipsize(path, 40)}", "ok")
        except OSError as exc:
            self.app.toast(f"保存失败：{exc}", "danger")

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.set_status("就绪", "muted")

    def toggle(self) -> None:
        self._collapsed = not self._collapsed
        self._apply_collapse()

    def stop(self) -> None:
        self.app.runner.cancel()

    def set_running(self, running: bool, label: str = "") -> None:
        self.app.post(lambda: self._set_running_ui(running, label))

    def _set_running_ui(self, running: bool, label: str) -> None:
        if not self._alive:
            return
        self.btn_stop.set_enabled(running)
        if running:
            self.expand()
            self.set_status(label or "正在执行…", "accent")
        else:
            self.set_status("就绪", "muted")


# ------------------------------------------------------------------ 对话框


class Confirm(tk.Toplevel):
    """模态确认框，用于危险操作。"""

    def __init__(self, parent, title: str, message: str, detail: str | None = None,
                 confirm_text: str = "确认执行", danger: bool = True,
                 only_ok: bool = False):
        super().__init__(parent, bg=C["bg"])
        self.result = False
        self.title(title)
        self.resizable(False, False)
        try:
            self.transient(parent.winfo_toplevel())
        except Exception:
            pass

        panel = RoundPanel(self, bg="card", radius=16, padx=26, pady=22,
                           fit_content=True)
        panel.pack(fill="both", expand=True, padx=8, pady=8)
        wrap = panel.content
        self.minsize(580, 0)

        tk.Frame(wrap, bg=C["card"], width=520, height=1).pack()
        head = tk.Frame(wrap, bg=C["card"])
        head.pack(fill="x")
        dot(head, "danger" if danger else "accent", 9).pack(side="left", pady=(3, 0))
        txt(head, title, "h1").pack(side="left", padx=(9, 0))

        tk.Label(wrap, text=wrap_cjk(message, 56), font=FONT["body"],
                 fg=C["text_dim"], bg=C["card"], justify="left", anchor="w",
                 wraplength=500).pack(fill="x", pady=(14, 0))
        if detail:
            box = tk.Frame(wrap, bg=C["console"], highlightthickness=1,
                           highlightbackground=C["border"])
            box.pack(fill="x", pady=(12, 0))
            tk.Label(box, text=wrap_cjk(detail, 60), font=FONT["mono_sm"],
                     fg=C["text_dim"], bg=C["console"], justify="left", anchor="w",
                     wraplength=470, padx=10, pady=8).pack(fill="x")

        btns = tk.Frame(wrap, bg=C["card"])
        btns.pack(fill="x", pady=(20, 0))
        ok = Btn(btns, confirm_text, self._ok,
                 variant="danger" if danger else "primary")
        ok.pack(side="right")
        if not only_ok:
            Btn(btns, "取消", self._cancel, variant="ghost").pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda e: self._cancel())
        self.bind("<Return>", lambda e: self._ok())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.update_idletasks()
        self.update_idletasks()
        self._center(parent)
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _center(self, parent) -> None:
        try:
            pw, ph = parent.winfo_toplevel().winfo_width(), parent.winfo_toplevel().winfo_height()
            px, py = parent.winfo_toplevel().winfo_rootx(), parent.winfo_toplevel().winfo_rooty()
            w, h = self.winfo_width(), self.winfo_height()
            self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 3)}")
        except Exception:
            pass

    def _ok(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()

    @classmethod
    def ask(cls, parent, title: str, message: str, detail: str | None = None,
            confirm_text: str = "确认执行", danger: bool = True) -> bool:
        dlg = cls(parent, title, message, detail, confirm_text, danger)
        parent.wait_window(dlg)
        return dlg.result

    @classmethod
    def notice(cls, parent, title: str, message: str, detail: str | None = None,
               ok_text: str = "知道了") -> None:
        """信息提示框：只有一个按钮，不返回结果。"""
        dlg = cls(parent, title, message, detail, ok_text, danger=False, only_ok=True)
        parent.wait_window(dlg)
