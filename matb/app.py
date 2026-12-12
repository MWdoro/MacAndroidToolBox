"""主窗口：侧边栏 + 页头 + 页面栈 + 底部控制台。"""

from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk

from . import device as dev
from .brand import draw_logo
from .config import VERSION, Config
from .theme import C, CURSOR_HAND, FONT, Theme, mix, set_palette
from .tools import Runner, ToolChain
from .widgets import Btn, Console, Pill, dot, handle_mousewheel, txt


# ------------------------------------------------------------------ 图标

def draw_icon(canvas: tk.Canvas, name: str, color: str, size: int = 18) -> None:
    canvas.delete("all")
    s = size
    w = max(1.4, s / 12)
    if name == "home":
        canvas.create_polygon(s * 0.5, s * 0.1, s * 0.08, s * 0.44, s * 0.2, s * 0.44,
                              s * 0.2, s * 0.9, s * 0.44, s * 0.9, s * 0.44, s * 0.62,
                              s * 0.56, s * 0.62, s * 0.56, s * 0.9, s * 0.8, s * 0.9,
                              s * 0.8, s * 0.44, s * 0.92, s * 0.44,
                              fill="", outline=color, width=w)
    elif name == "phone":
        canvas.create_rectangle(s * 0.28, s * 0.08, s * 0.72, s * 0.92,
                                outline=color, width=w)
        canvas.create_line(s * 0.4, s * 0.82, s * 0.6, s * 0.82, fill=color, width=w)
        canvas.create_line(s * 0.42, s * 0.18, s * 0.58, s * 0.18, fill=color, width=w)
    elif name == "bolt":
        canvas.create_polygon(s * 0.56, s * 0.06, s * 0.24, s * 0.56, s * 0.46, s * 0.56,
                              s * 0.4, s * 0.94, s * 0.74, s * 0.44, s * 0.52, s * 0.44,
                              fill="", outline=color, width=w)
    elif name == "chip":
        canvas.create_rectangle(s * 0.26, s * 0.26, s * 0.74, s * 0.74,
                                outline=color, width=w)
        canvas.create_rectangle(s * 0.42, s * 0.42, s * 0.58, s * 0.58,
                                outline=color, width=w)
        for i in (0.36, 0.5, 0.64):
            canvas.create_line(s * i, s * 0.1, s * i, s * 0.26, fill=color, width=w)
            canvas.create_line(s * i, s * 0.74, s * i, s * 0.9, fill=color, width=w)
            canvas.create_line(s * 0.1, s * i, s * 0.26, s * i, fill=color, width=w)
            canvas.create_line(s * 0.74, s * i, s * 0.9, s * i, fill=color, width=w)
    elif name == "sliders":
        for i, (y, knob) in enumerate(((0.24, 0.36), (0.5, 0.66), (0.76, 0.46))):
            canvas.create_line(s * 0.12, s * y, s * 0.88, s * y, fill=color, width=w)
            canvas.create_oval(s * knob - 2.4, s * y - 2.4, s * knob + 2.4, s * y + 2.4,
                               fill=C["sidebar"], outline=color, width=w)
    elif name == "logo":
        canvas.create_rectangle(2, 2, s - 2, s - 2, fill="", outline=color, width=1.6)
        canvas.create_line(s * 0.3, s * 0.62, s * 0.45, s * 0.38, fill=color, width=1.8)
        canvas.create_line(s * 0.45, s * 0.38, s * 0.6, s * 0.62, fill=color, width=1.8)


# ------------------------------------------------------------------ 侧边栏

class NavItem(tk.Frame):
    def __init__(self, master, app: "App", key: str, label: str, icon: str):
        super().__init__(master, bg=C["sidebar"], cursor=CURSOR_HAND)
        self.app = app
        self.key = key
        self.icon_name = icon
        self.active = False
        self.bar = tk.Frame(self, width=3, bg=C["sidebar"])
        self.bar.pack(side="left", fill="y")
        self.body = tk.Frame(self, bg=C["sidebar"])
        self.body.pack(side="left", fill="both", expand=True, padx=(15, 12), pady=9)
        self.canvas = tk.Canvas(self.body, width=18, height=18, bg=C["sidebar"],
                                highlightthickness=0, bd=0)
        self.canvas.pack(side="left")
        draw_icon(self.canvas, icon, C["text_dim"])
        self.label = tk.Label(self.body, text=label, font=FONT["body"],
                              fg=C["text_dim"], bg=C["sidebar"], anchor="w")
        self.label.pack(side="left", padx=(11, 0))
        for w in (self, self.body, self.canvas, self.label):
            w.bind("<Button-1>", lambda e: self.app.show_page(self.key))
            w.bind("<Enter>", self._hover_on)
            w.bind("<Leave>", self._hover_off)

    def _paint(self, bg: str, fg: str) -> None:
        self.body.configure(bg=bg)
        self.canvas.configure(bg=bg)
        self.label.configure(bg=bg, fg=fg)
        draw_icon(self.canvas, self.icon_name, fg)

    def _hover_on(self, _e=None):
        if not self.active:
            self._paint(mix(C["text"], C["sidebar"], 0.93), C["text"])

    def _hover_off(self, _e=None):
        if not self.active:
            self._paint(C["sidebar"], C["text_dim"])

    def set_active(self, flag: bool) -> None:
        self.active = flag
        if flag:
            self.bar.configure(bg=C["accent"])
            self._paint(mix(C["accent"], C["sidebar"], 0.88), C["text"])
            self.label.configure(font=FONT["body_bold"])
        else:
            self.bar.configure(bg=C["sidebar"])
            self._paint(C["sidebar"], C["text_dim"])
            self.label.configure(font=FONT["body"])


class Sidebar(tk.Frame):
    NAV = [
        ("home", "概览", "home"),
        ("adb", "ADB 调试", "phone"),
        ("fastboot", "Fastboot 刷写", "bolt"),
        ("edl", "EDL 深度刷写", "chip"),
        ("settings", "设置", "sliders"),
    ]

    def __init__(self, master, app: "App"):
        super().__init__(master, bg=C["sidebar"], width=228)
        self.pack_propagate(False)
        self.app = app

        brand = tk.Frame(self, bg=C["sidebar"])
        brand.pack(fill="x", padx=(18, 12), pady=(22, 18))
        mark = tk.Canvas(brand, width=34, height=34, bg=C["sidebar"],
                         highlightthickness=0, bd=0)
        mark.pack(side="left")
        draw_logo(mark, 34)
        names = tk.Frame(brand, bg=C["sidebar"])
        names.pack(side="left", padx=(10, 0))
        txt(names, "macAndroid", "h2", bg="sidebar").pack(anchor="w")
        txt(names, "ToolBox", "h2", bg="sidebar").pack(anchor="w")
        txt(names, f"v{VERSION}", "tiny", "muted", bg="sidebar").pack(anchor="w", pady=(1, 0))

        txt(self, "工具", "tiny", "muted", bg="sidebar").pack(anchor="w", padx=20, pady=(2, 6))
        self.items: dict[str, NavItem] = {}
        for key, label, icon in self.NAV:
            item = NavItem(self, app, key, label, icon)
            item.pack(fill="x", pady=1)
            self.items[key] = item

        footer = tk.Frame(self, bg=C["sidebar"])
        footer.pack(side="bottom", fill="x", padx=18, pady=16)
        tk.Frame(footer, bg=C["border"], height=1).pack(fill="x", pady=(0, 12))
        txt(footer, "工具链", "tiny", "muted", bg="sidebar").pack(anchor="w", pady=(0, 6))
        self.tool_rows = {}
        for name in ("adb", "fastboot", "edl"):
            row = tk.Frame(footer, bg=C["sidebar"])
            row.pack(fill="x", pady=2)
            d = dot(row, "muted", 6, "sidebar")
            d.pack(side="left", pady=(2, 0))
            txt(row, name, "tiny", "text_dim", bg="sidebar").pack(side="left", padx=(7, 0))
            value = txt(row, "未检测", "tiny", "muted", bg="sidebar")
            value.pack(side="right")
            self.tool_rows[name] = (d, value)

    def update_tools(self, tools: ToolChain) -> None:
        for name, (d, value) in self.tool_rows.items():
            tool = getattr(tools, name)
            ok = bool(tool.path)
            d.itemconfigure(1, fill=C["accent"] if ok else "#4a5262")
            value.configure(text="就绪" if ok else "缺失",
                            fg=C["text_dim"] if ok else C["danger"])


# ------------------------------------------------------------------ 页头

class Header(tk.Frame):
    def __init__(self, master, app: "App"):
        super().__init__(master, bg=C["bg"], height=92)
        self.grid_propagate(False)
        left = tk.Frame(self, bg=C["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(26, 0), pady=(20, 12))
        self.title = txt(left, "概览", "title", bg="bg")
        self.title.pack(anchor="w")
        self.subtitle = txt(left, "", "small", "muted", bg="bg")
        self.subtitle.pack(anchor="w", pady=(4, 0))

        right = tk.Frame(self, bg=C["bg"])
        right.pack(side="right", padx=(0, 26), pady=(20, 12))
        self.pills: dict[str, Pill] = {}
        for key, label in (("adb", "ADB"), ("fastboot", "Fastboot"), ("edl", "EDL")):
            pill = Pill(right, f"{label} 0", "idle")
            pill.pack(side="left", padx=4)
            self.pills[key] = pill
        self.btn_refresh = Btn(right, "刷新设备", app.refresh_devices, variant="outline", size="sm")
        self.btn_refresh.pack(side="left", padx=(10, 0))

    def set_page(self, title: str, subtitle: str) -> None:
        self.title.configure(text=title)
        self.subtitle.configure(text=subtitle)


# ------------------------------------------------------------------ 主窗口

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = Config()
        set_palette(self.cfg.get("theme", "dark"))
        self.title("macAndroidToolBox")
        self.configure(bg=C["bg"])
        try:
            self.geometry(self.cfg.get("window", "1240x840"))
        except Exception:
            self.geometry("1240x840")
        self.minsize(1080, 720)
        Theme(self)
        self._set_app_icon()

        self.tools = ToolChain()
        self.tools.refresh(self.cfg.get("adb_path", ""), self.cfg.get("fastboot_path", ""),
                           self.cfg.get("edl_path", ""))
        self.snapshot = dev.Snapshot()
        self.selected: dict[str, str] = {}
        self._posts: queue.Queue = queue.Queue()
        self._stop_poll = False
        self._toast = None
        self._rebuilding = False

        self._build_layout()
        self.runner = Runner(self)

        self.bind("<MouseWheel>", handle_mousewheel)
        self.bind("<Button-4>", lambda e: handle_mousewheel(e, -1))
        self.bind("<Button-5>", lambda e: handle_mousewheel(e, 1))
        self.bind("<Command-r>" if sys.platform == "darwin" else "<Control-r>",
                  lambda e: self.refresh_devices())
        for idx, key in enumerate(["home", "adb", "fastboot", "edl", "settings"], start=1):
            self.bind(f"<Command-Key-{idx}>" if sys.platform == "darwin"
                      else f"<Control-Key-{idx}>", lambda e, k=key: self.show_page(k))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_menu()

        self.show_page("home")
        self.sidebar.update_tools(self.tools)
        self.after(60, self._drain_posts)
        self.after(120, lambda: self._start_poll())
        self.console.log("macAndroidToolBox 已启动。选择左侧功能开始操作，"
                         "快捷键 ⌘1–⌘5 可快速切换。", "dim")

    # ---------------------------------------------------------- 构建
    def _set_app_icon(self) -> None:
        from .tools import app_root
        base = getattr(sys, "_MEIPASS", app_root())
        icon = os.path.join(base, "assets", "icon.png")
        if not os.path.exists(icon):
            icon = os.path.join(app_root(), "assets", "icon.png")
        if os.path.exists(icon):
            try:
                self._icon = tk.PhotoImage(file=icon)
                self.iconphoto(True, self._icon)
            except Exception:
                pass

    def _build_layout(self) -> None:
        self.sidebar = Sidebar(self, self)
        self.sidebar.pack(side="left", fill="y")

        right = tk.Frame(self, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        right.rowconfigure(0, minsize=92)
        self.header = Header(right, self)
        self.header.grid(row=0, column=0, sticky="ew")

        self.content = tk.Frame(right, bg=C["bg"])
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)

        self.console = Console(right, self)
        self.console.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 14))

        from .pages.adb import AdbPage
        from .pages.dashboard import DashboardPage
        from .pages.edl import EdlPage
        from .pages.fastboot import FastbootPage
        from .pages.settings import SettingsPage

        self.pages = {}
        for cls in (DashboardPage, AdbPage, FastbootPage, EdlPage, SettingsPage):
            page = cls(self.content, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[page.key] = page
        self.current = "home"

    def _build_menu(self) -> None:
        if sys.platform != "darwin":
            return
        try:
            menu = tk.Menu(self)
            apple = tk.Menu(menu, name="apple", tearoff=0)
            apple.add_command(label="关于 macAndroidToolBox", command=lambda: self.show_page("settings"))
            apple.add_separator()
            apple.add_command(label="退出", command=self._on_close, accelerator="⌘Q")
            menu.add_cascade(menu=apple)
            self.config(menu=menu)
        except Exception:
            pass

    # ---------------------------------------------------------- 导航
    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.current = key
        page.tkraise()
        self.header.set_page(page.title, page.subtitle)
        for k, item in self.sidebar.items.items():
            item.set_active(k == key)
        page.on_show()

    # ---------------------------------------------------------- 事件
    def post(self, fn) -> None:
        self._posts.put(fn)

    def _drain_posts(self) -> None:
        for _ in range(30):
            try:
                fn = self._posts.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                self.console.log(f"[界面错误] {exc}", "err")
        self.after(50, self._drain_posts)

    def toast(self, message: str, kind: str = "info", duration: int = 2600) -> None:
        colors = {"ok": "accent", "warn": "warn", "danger": "danger", "info": "blue"}
        color = C[colors.get(kind, "blue")]
        try:
            if self._toast is not None:
                self._toast.destroy()
        except Exception:
            pass
        rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        ink = "#0b0d11" if luminance > 0.62 else "#ffffff"
        frame = tk.Frame(self, bg=color)
        tk.Label(frame, text=message, bg=color, fg=ink,
                 font=FONT["small_bold"], padx=16, pady=9, justify="left",
                 wraplength=520).pack()
        frame.place(relx=0.985, rely=0.13, anchor="ne")
        frame.lift()
        self._toast = frame

        def dismiss():
            if self._toast is frame:
                try:
                    frame.destroy()
                except Exception:
                    pass
                self._toast = None

        self.after(duration, dismiss)

    # ---------------------------------------------------------- 轮询
    def _start_poll(self) -> None:
        def loop():
            while not self._stop_poll:
                try:
                    if not self.runner.foreground_running:
                        snap = dev.collect(self.tools)
                        self.post(lambda s=snap: self._apply_snapshot(s))
                except Exception:
                    pass
                interval = max(1, int(self.cfg.get("refresh_interval", 3) or 3))
                for _ in range(interval * 10):
                    if self._stop_poll:
                        break
                    time.sleep(0.1)

        threading.Thread(target=loop, name="device-poll", daemon=True).start()

    def refresh_devices(self) -> None:
        self.header.btn_refresh.set_text("刷新中…")
        self.header.btn_refresh.set_enabled(False)
        self.tools.refresh(self.cfg.get("adb_path", ""), self.cfg.get("fastboot_path", ""),
                           self.cfg.get("edl_path", ""))

        def work():
            snap = dev.collect(self.tools)
            qualcomm_devices = dev.qualcomm_devices(force=True)
            snap.qualcomm = qualcomm_devices

            def done():
                self._apply_snapshot(snap)
                self.sidebar.update_tools(self.tools)
                self.header.btn_refresh.set_text("刷新设备")
                self.header.btn_refresh.set_enabled(True)

            self.post(done)

        threading.Thread(target=work, name="refresh", daemon=True).start()

    def _apply_snapshot(self, snap: dev.Snapshot) -> None:
        self.snapshot = snap
        if self._rebuilding:
            return
        counts = {
            "adb": (len(snap.adb), "info"),
            "fastboot": (len(snap.fastboot), "warn"),
            "edl": (len(snap.qualcomm), "err"),
        }
        labels = {"adb": "ADB", "fastboot": "Fastboot", "edl": "EDL"}
        for key, (count, kind) in counts.items():
            if count:
                self.header.pills[key].set(f"{labels[key]} {count}", kind)
            else:
                self.header.pills[key].set(f"{labels[key]} 0", "idle")
        for page in self.pages.values():
            try:
                page.on_snapshot(snap)
            except Exception as exc:  # noqa: BLE001
                self.console.log(f"[页面刷新异常] {exc}", "err")

    # ---------------------------------------------------------- 命令封装
    def require_serial(self) -> str | None:
        serial = self.selected.get("adb")
        if serial:
            return serial
        if self.snapshot.adb:
            return self.snapshot.adb[0].serial
        self.toast("请先连接并授权一台 ADB 设备", "warn")
        return None

    def adb(self, args: list[str], serial: str | None = None,
            on_done=None, background: bool = False, label: str = "") -> bool:
        if not self.tools.adb.ok:
            self.toast("未找到 adb，请在“设置”中指定路径", "danger")
            return False
        serial = serial or self.selected.get("adb") or (
            self.snapshot.adb[0].serial if self.snapshot.adb else None)
        argv = self.tools.adb.argv() + (["-s", serial] if serial else []) + args
        return self.runner.run(argv, on_done=on_done, background=background, label=label)

    def fastboot(self, args: list[str], serial: str | None = None,
                 on_done=None, label: str = "") -> bool:
        if not self.tools.fastboot.ok:
            self.toast("未找到 fastboot，请在“设置”中指定路径", "danger")
            return False
        serial = serial or self.selected.get("fastboot") or (
            self.snapshot.fastboot[0] if self.snapshot.fastboot else None)
        argv = self.tools.fastboot.argv() + (["-s", serial] if serial else []) + args
        return self.runner.run(argv, on_done=on_done, label=label)

    def edl(self, args: list[str], on_done=None, label: str = "") -> bool:
        if not self.tools.edl.ok:
            self.toast("未安装 edl，请参考 EDL 页面的安装指引", "danger")
            return False
        return self.runner.run(self.tools.edl.argv() + args, on_done=on_done, label=label)

    def confirm(self, title: str, message: str, detail: str | None = None,
                confirm_text: str = "确认执行") -> bool:
        if not self.cfg.get("confirm_destructive", True):
            return True
        from .widgets import Confirm
        return Confirm.ask(self, title, message, detail, confirm_text)

    def alert(self, title: str, message: str, detail: str | None = None) -> None:
        """纯提示（无确认语义），用于展示操作步骤等。"""
        from .widgets import Confirm
        Confirm.notice(self, title, message, detail)

    def pick_file(self, title: str, filetypes, initialdir: str | None = None) -> str:
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            parent=self, title=title, filetypes=filetypes,
            initialdir=initialdir or self.cfg.get("last_dir"))
        if path:
            self.cfg.set("last_dir", os.path.dirname(path))
        return path

    def pick_dir(self, title: str) -> str:
        from tkinter import filedialog
        path = filedialog.askdirectory(parent=self, title=title,
                                       initialdir=self.cfg.get("last_dir"))
        if path:
            self.cfg.set("last_dir", path)
        return path

    def save_file(self, title: str, default_name: str, filetypes) -> str:
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            parent=self, title=title, initialfile=default_name,
            initialdir=os.path.expanduser("~/Desktop"), filetypes=filetypes)
        return path

    # ---------------------------------------------------------- 主题
    def apply_theme(self, name: str) -> None:
        if name not in ("light", "dark") or name == self.cfg.get("theme", "dark"):
            return
        session_active = False
        try:
            session_active = self.pages["edl"].session.connected
            self.pages["edl"].shutdown()
        except Exception:
            pass
        self.cfg.set("theme", name)
        set_palette(name)
        self._rebuild_ui()
        if session_active:
            self.toast("主题已切换，EDL 持久会话已断开", "warn")
        else:
            self.toast("已切换到" + ("亮色主题" if name == "light" else "暗色主题"), "ok")

    def _rebuild_ui(self) -> None:
        self._rebuilding = True
        current = getattr(self, "current", "home")
        log_text = ""
        was_expanded = False
        try:
            log_text = self.console.text.get("1.0", "end-1c")
            was_expanded = not self.console._collapsed
        except Exception:
            pass
        # 丢掉切换前排队中的回调，避免操作已销毁的控件
        while True:
            try:
                self._posts.get_nowait()
            except queue.Empty:
                break
        for child in self.winfo_children():
            child.destroy()
        self._toast = None
        Theme(self)
        self._build_layout()
        self.sidebar.update_tools(self.tools)
        self.show_page(current)
        if log_text:
            self.console.text.configure(state="normal")
            self.console.text.insert("1.0", log_text)
            self.console.text.configure(state="disabled")
            self.console.text.see("end")
        if was_expanded:
            self.console.expand()
        self._rebuilding = False
        self._apply_snapshot(self.snapshot)

    # ---------------------------------------------------------- 关闭
    def _on_close(self) -> None:
        self._stop_poll = True
        try:
            self.pages["edl"].shutdown()
        except Exception:
            pass
        try:
            self.cfg.set("window", self.geometry())
        except Exception:
            pass
        if self.runner.running:
            self.runner.cancel()
        self.destroy()
