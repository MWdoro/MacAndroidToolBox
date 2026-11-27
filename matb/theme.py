"""macAndroidToolBox —— 配色、字体与 ttk 样式。

同时支持深色 / 浅色两套调色板。所有控件颜色都在构建时从 C 读取，
切换主题时由 App 重建整个界面，并把 C 原地更新（模块级引用因此保持一致）。
"""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# ---------------------------------------------------------------- 调色板
DARK = {
    "bg": "#12141a",
    "sidebar": "#0d0f14",
    "card": "#1a1d24",
    "card2": "#22262f",
    "card_hover": "#262b35",
    "border": "#2a2f3a",
    "border_hi": "#3a4150",
    "text": "#e9ebf0",
    "text_dim": "#9aa3b2",
    "muted": "#6f7787",
    "accent": "#3ddc84",
    "accent_dim": "#25a866",
    "accent_ink": "#04240f",
    "blue": "#5b9dff",
    "warn": "#f5a623",
    "danger": "#ff6159",
    "console": "#0a0c10",
    "white": "#ffffff",
    "black": "#000000",
}

LIGHT = {
    "bg": "#f2f4f7",
    "sidebar": "#ffffff",
    "card": "#ffffff",
    "card2": "#eff2f6",
    "card_hover": "#e5eaf0",
    "border": "#e2e7ee",
    "border_hi": "#c9d2de",
    "text": "#161a20",
    "text_dim": "#4d5562",
    "muted": "#8b95a3",
    "accent": "#0b9d63",
    "accent_dim": "#087a4c",
    "accent_ink": "#ffffff",
    "blue": "#2563eb",
    "warn": "#a86000",
    "danger": "#d0342c",
    "console": "#f8f9fb",
    "white": "#ffffff",
    "black": "#000000",
}

PALETTES = {"dark": DARK, "light": LIGHT}
C: dict[str, str] = dict(DARK)
CURRENT = "dark"

CURSOR_HAND = "pointinghand" if sys.platform == "darwin" else "hand2"

FONT: dict[str, tkfont.Font] = {}


def set_palette(name: str) -> None:
    """原地更新调色板，保证各模块持有的 C 引用同步生效。"""
    global CURRENT
    palette = PALETTES.get(name, DARK)
    C.clear()
    C.update(palette)
    CURRENT = name if name in PALETTES else "dark"


def is_light() -> bool:
    return CURRENT == "light"


def current_theme() -> str:
    return CURRENT


# ---------------------------------------------------------------- 颜色计算
def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def mix(color_a: str, color_b: str, t: float) -> str:
    """向 color_b 混合 t（0 = a，1 = b）。"""
    a, b = hex_to_rgb(color_a), hex_to_rgb(color_b)
    return rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def shade(color: str, amount: float) -> str:
    """amount > 0 向白色提亮，< 0 向黑色压暗。"""
    target = "#ffffff" if amount > 0 else "#000000"
    return mix(color, target, abs(amount))


class Theme:
    """初始化字体与 ttk 样式，切换主题后重新调用一次。"""

    def __init__(self, root: tk.Misc):
        self.root = root
        self.family = self._pick([
            "SF Pro Text", "SF Pro Display", "Helvetica Neue",
            "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC",
            "Microsoft YaHei UI", "DejaVu Sans", "Arial",
        ])
        self.mono_family = self._pick([
            "SF Mono", "Menlo", "JetBrains Mono", "Cascadia Mono",
            "Consolas", "Noto Sans Mono", "DejaVu Sans Mono", "Courier New",
        ], mono=True)
        self._build_fonts()
        self._build_ttk()

    # ------------------------------------------------------------ 内部
    def _pick(self, candidates: list[str], mono: bool = False) -> str:
        try:
            families = set(tkfont.families(self.root))
        except Exception:
            families = set()
        for name in candidates:
            if name in families:
                return name
        return "Courier" if mono else "Helvetica"

    def _build_fonts(self) -> None:
        F = FONT
        fam, mono = self.family, self.mono_family
        F["title"] = tkfont.Font(root=self.root, family=fam, size=20, weight="bold")
        F["h1"] = tkfont.Font(root=self.root, family=fam, size=15, weight="bold")
        F["h2"] = tkfont.Font(root=self.root, family=fam, size=12, weight="bold")
        F["body"] = tkfont.Font(root=self.root, family=fam, size=12)
        F["body_bold"] = tkfont.Font(root=self.root, family=fam, size=12, weight="bold")
        F["small"] = tkfont.Font(root=self.root, family=fam, size=11)
        F["small_bold"] = tkfont.Font(root=self.root, family=fam, size=11, weight="bold")
        F["tiny"] = tkfont.Font(root=self.root, family=fam, size=10)
        F["brand"] = tkfont.Font(root=self.root, family=fam, size=14, weight="bold")
        F["mono"] = tkfont.Font(root=self.root, family=mono, size=11)
        F["mono_sm"] = tkfont.Font(root=self.root, family=mono, size=10)
        F["mono_bold"] = tkfont.Font(root=self.root, family=mono, size=11, weight="bold")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name, root=self.root).configure(family=fam, size=12)
            except Exception:
                pass

    def _build_ttk(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        field = C["card2"]
        style.configure(
            "M.TEntry",
            fieldbackground=field, background=field,
            foreground=C["text"], insertcolor=C["accent"],
            bordercolor=C["border"], lightcolor=C["border"], darkcolor=C["border"],
            borderwidth=1, relief="flat", padding=(9, 6),
        )
        style.map(
            "M.TEntry",
            bordercolor=[("focus", C["border_hi"])],
            lightcolor=[("focus", C["border_hi"])],
            darkcolor=[("focus", C["border_hi"])],
            foreground=[("disabled", C["muted"])],
            fieldbackground=[("disabled", C["card"])],
        )

        # 圆角输入框内嵌的无边框输入
        style.configure(
            "M.Flat.TEntry",
            fieldbackground=field, background=field,
            foreground=C["text"], insertcolor=C["text"],
            bordercolor=field, lightcolor=field, darkcolor=field,
            borderwidth=0, relief="flat", padding=(0, 0),
        )
        style.map(
            "M.Flat.TEntry",
            fieldbackground=[("disabled", C["card2"]), ("readonly", field)],
            foreground=[("disabled", C["muted"])],
            bordercolor=[("focus", field)],
            lightcolor=[("focus", field)],
            darkcolor=[("focus", field)],
        )

        style.configure(
            "M.TCombobox",
            fieldbackground=field, background=field,
            foreground=C["text"], arrowcolor=C["text_dim"],
            bordercolor=C["border"], lightcolor=C["border"], darkcolor=C["border"],
            borderwidth=1, relief="flat", padding=(8, 5),
        )
        style.map(
            "M.TCombobox",
            fieldbackground=[("readonly", field), ("disabled", C["card"])],
            foreground=[("disabled", C["muted"])],
            bordercolor=[("focus", C["border_hi"])],
            lightcolor=[("focus", C["border_hi"])],
            darkcolor=[("focus", C["border_hi"])],
            arrowcolor=[("disabled", C["muted"]), ("active", C["accent"])],
            background=[("active", C["card_hover"])],
        )
        style.configure(
            "M.Bare.TCombobox",
            fieldbackground=field, background=field,
            foreground=C["text"], arrowcolor=field,
            bordercolor=field, lightcolor=field, darkcolor=field,
            borderwidth=0, relief="flat", padding=(2, 0),
        )
        style.map(
            "M.Bare.TCombobox",
            fieldbackground=[("readonly", field), ("disabled", field)],
            foreground=[("disabled", C["muted"])],
            bordercolor=[("focus", field)],
            lightcolor=[("focus", field)],
            darkcolor=[("focus", field)],
            selectbackground=[("readonly", field)],
            selectforeground=[("readonly", C["text"])],
        )
        style.layout("M.Bare.TCombobox", [
            ("Combobox.field", {"sticky": "nswe", "children": [
                ("Combobox.padding", {"expand": "1", "sticky": "nswe", "children": [
                    ("Combobox.textarea", {"sticky": "nswe"})]})]}),
        ])
        self.root.option_add("*TCombobox*Listbox.background", field)
        self.root.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", C["accent_ink"])
        self.root.option_add("*TCombobox*Listbox.font", FONT["body"])

        style.configure(
            "M.Treeview",
            background=C["card"], fieldbackground=C["card"],
            foreground=C["text"], rowheight=30, borderwidth=0,
            font=FONT["small"],
        )
        style.map(
            "M.Treeview",
            background=[("selected", C["card2"])],
            foreground=[("selected", C["accent_dim"] if is_light() else C["accent"])],
        )
        style.configure(
            "M.Treeview.Heading",
            background=C["card"], foreground=C["muted"],
            relief="flat", borderwidth=0, padding=(8, 6),
            font=FONT["tiny"],
        )
        style.map(
            "M.Treeview.Heading",
            background=[("active", C["card"])],
            foreground=[("active", C["text_dim"])],
        )
        style.layout("M.Treeview", [
            ("M.Treeview.treearea", {"sticky": "nswe"}),
        ])

        style.configure(
            "M.Vertical.TScrollbar",
            background=C["border_hi"], troughcolor=C["bg"],
            bordercolor=C["bg"], arrowcolor=C["muted"],
            lightcolor=C["border_hi"], darkcolor=C["border_hi"],
            width=9, borderwidth=0, relief="flat",
        )
        style.map("M.Vertical.TScrollbar", background=[("active", C["muted"])])

        style.configure(
            "M.Horizontal.TScrollbar",
            background=C["border_hi"], troughcolor=C["bg"],
            bordercolor=C["bg"], arrowcolor=C["muted"],
            lightcolor=C["border_hi"], darkcolor=C["border_hi"],
            width=9, borderwidth=0, relief="flat",
        )

        style.configure(
            "M.TCheckbutton",
            background=C["card"], foreground=C["text"],
            indicatorbackground=C["card2"], indicatorforeground=C["accent_ink"],
            bordercolor=C["border_hi"], focuscolor=C["card"],
            font=FONT["small"], padding=2,
        )
        style.map(
            "M.TCheckbutton",
            background=[("active", C["card"])],
            foreground=[("disabled", C["muted"])],
            indicatorbackground=[("selected", C["accent"]), ("active", C["card_hover"])],
            indicatorforeground=[("selected", C["accent_ink"])],
        )

        style.configure("M.TSeparator", background=C["border"])
