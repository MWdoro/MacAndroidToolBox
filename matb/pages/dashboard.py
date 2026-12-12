"""概览页：工具链状态、设备概况、快捷入口、准备清单。"""

from __future__ import annotations

import os
import tkinter as tk

from ..device import Snapshot
from ..theme import C, FONT
from ..tools import Tool
from ..widgets import (Banner, Btn, Card, DataTable, Pill, dot, ellipsize, txt)
from .base import BasePage, button_grid, hint, mono_path

TOOL_META = {
    "adb": ("ADB", "Android Debug Bridge · 设备调试与文件传输",
            "brew install android-platform-tools"),
    "fastboot": ("Fastboot", "引导模式刷写 · 分区与镜像操作",
                 "brew install android-platform-tools"),
    "edl": ("EDL", "Qualcomm 9008 深度刷写 · Firehose 协议",
            "pip3 install edl"),
}


class ToolCard(tk.Frame):
    def __init__(self, master, page: "DashboardPage", key: str):
        super().__init__(master, bg=C["card"], bd=0, highlightthickness=1,
                         highlightbackground=C["border"])
        self.page = page
        self.key = key
        label, role, install_cmd = TOOL_META[key]
        wrap = tk.Frame(self, bg=C["card"])
        wrap.pack(fill="both", expand=True, padx=16, pady=14)

        head = tk.Frame(wrap, bg=C["card"])
        head.pack(fill="x")
        self.dot = dot(head, "muted", 7)
        self.dot.pack(side="left", pady=(4, 0))
        txt(head, label, "h1").pack(side="left", padx=(8, 0))
        self.pill = Pill(head, "检测中", "idle")
        self.pill.pack(side="right")

        txt(wrap, role, "tiny", "muted").pack(anchor="w", pady=(8, 6))
        self.path = mono_path(wrap, "—", limit=34)
        self.version = txt(wrap, "版本：—", "tiny", "text_dim")
        self.version.pack(anchor="w", pady=(2, 10))

        btns = tk.Frame(wrap, bg=C["card"])
        btns.pack(fill="x", side="bottom")
        Btn(btns, "更换路径", lambda: page.app.show_page("settings"),
            variant="outline", size="sm").pack(side="left")
        self.install_btn = Btn(btns, "安装指引", lambda: page.copy_install(key, install_cmd),
                               variant="ghost", size="sm")
        self.install_btn.pack(side="left", padx=(6, 0))

    def sync(self, tool: Tool) -> None:
        if tool.ok:
            self.dot.itemconfigure(1, fill=C["accent"])
            self.pill.set("就绪", "ok")
            self.path.configure(text=ellipsize(tool.path or "", 40), fg=C["text_dim"])
            self.version.configure(text=tool.version or "版本未知", fg=C["muted"])
            self.install_btn.set_text("复制路径")
        else:
            self.dot.itemconfigure(1, fill=C["danger"])
            self.pill.set("未安装", "err")
            self.path.configure(text="未在 PATH 中找到可执行文件", fg=C["danger"])
            self.version.configure(text="点击“安装指引”查看安装方式", fg=C["muted"])
            self.install_btn.set_text("安装指引")


class DashboardPage(BasePage):
    key = "home"
    title = "概览"
    subtitle = "工具链状态、设备连接情况与常用操作入口"

    def build(self) -> None:
        self._build_tools()
        mid = tk.Frame(self.root, bg=C["bg"])
        mid.pack(fill="x", pady=(16, 0))
        mid.columnconfigure(0, weight=3, uniform="mid")
        mid.columnconfigure(1, weight=2, uniform="mid")
        self._build_devices(mid)
        self._build_quick(mid)
        self._build_prep()

    # ---------------------------------------------------------- 工具
    def _build_tools(self) -> None:
        row = tk.Frame(self.root, bg=C["bg"])
        row.pack(fill="x")
        self.tool_cards: dict[str, ToolCard] = {}
        for idx, key in enumerate(("adb", "fastboot", "edl")):
            row.columnconfigure(idx, weight=1, uniform="tool")
            card = ToolCard(row, self, key)
            card.grid(row=0, column=idx, sticky="nsew",
                      padx=(0 if idx == 0 else 12, 0))
            self.tool_cards[key] = card
        self.app.after(100, self._sync_tools)

    def _sync_tools(self) -> None:
        for key, card in self.tool_cards.items():
            card.sync(getattr(self.app.tools, key))

    def copy_install(self, key: str, cmd: str) -> None:
        tool = getattr(self.app.tools, key)
        if tool.ok:
            payload = f"export PATH=\"{os.path.dirname(tool.path)}:$PATH\""
            self.app.clipboard_clear()
            self.app.clipboard_append(payload)
            self.app.toast("已复制工具所在目录的 PATH 片段", "ok")
            return
        self.app.clipboard_clear()
        self.app.clipboard_append(cmd)
        self.app.toast(f"已复制：{cmd}", "ok")

    # ---------------------------------------------------------- 设备
    def _build_devices(self, parent) -> None:
        card = Card(parent, "设备概况", "ADB / Fastboot / EDL 三种连接状态")
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.table = DataTable(
            card.body,
            columns=[("serial", "序列号", 150), ("state", "状态", 92),
                     ("model", "型号", 140), ("android", "Android", 70)],
            height=5, select_cb=self._on_select)
        self.table.pack(fill="x")
        self.meta = tk.Frame(card.body, bg=C["card"])
        self.meta.pack(fill="x", pady=(10, 0))
        self.lb_fb = hint(self.meta, "Fastboot：—")
        self.lb_qc = hint(self.meta, "EDL (9008)：—")

        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "刷新设备", self.app.refresh_devices, variant="outline", size="sm").pack(side="left")
        Btn(row, "ADB 工具页", lambda: self.app.show_page("adb"),
            variant="ghost", size="sm").pack(side="left", padx=(8, 0))

    def _on_select(self, values) -> None:
        if values:
            self.app.selected["adb"] = values[0]

    # ---------------------------------------------------------- 快捷
    def _build_quick(self, parent) -> None:
        card = Card(parent, "快捷操作", "常用动作一键直达")
        card.grid(row=0, column=1, sticky="nsew")
        grid = button_grid(card.body, [
            ("重启到 Bootloader", lambda: self.reboot("bootloader")),
            ("重启到 EDL 模式", lambda: self.reboot("edl"), "warn"),
            ("截取屏幕", lambda: self._goto("adb", "screenshot")),
            ("安装 APK", lambda: self._goto("adb", "install_apk")),
            ("实时日志", lambda: self._goto("adb", "start_logcat")),
            ("Fastboot 刷写", lambda: self.app.show_page("fastboot")),
        ], cols=2, gap=8)
        grid.pack(fill="x")
        hint(card.body, "提示：EDL 模式会让设备进入 9008 端口，"
                        "请确认已准备 Firehose loader。", color="muted").pack(
            fill="x", pady=(10, 0))

    def _goto(self, page_key: str, action: str | None = None) -> None:
        self.app.show_page(page_key)
        if action:
            page = self.app.pages[page_key]
            self.app.after(60, lambda: getattr(page, action, lambda: None)())

    def reboot(self, mode: str) -> None:
        serial = self.app.require_serial()
        if not serial:
            return
        if mode == "edl":
            if not self.app.confirm(
                    "重启到 EDL 模式",
                    "设备将断开系统并进入 Qualcomm 9008 刷写模式。若缺少 Firehose "
                    "loader，设备会停留在该模式，需要长按电源键退出。",
                    "adb -s %s reboot edl" % serial, "进入 EDL"):
                return
        self.app.adb(["reboot", mode] if mode != "system" else ["reboot"], serial=serial)
        self.app.after(3500, self.app.refresh_devices)

    # ---------------------------------------------------------- 准备
    def _build_prep(self) -> None:
        card = Card(self.root, "开始之前", "首次使用建议按顺序检查")
        card.pack(fill="x", pady=(14, 4))
        steps = [
            ("1", "安装工具链", "在“设置”中确认 adb / fastboot 已被识别，EDL 需要额外安装 Python 包 edl。"),
            ("2", "打开 USB 调试", "手机设置 → 关于手机 → 连点版本号进入开发者模式 → 开启 USB 调试。"),
            ("3", "授权电脑", "连接后在手机上点击“允许 USB 调试”，勾选“始终允许”。"),
            ("4", "选择目标设备", "在多台设备同时连接时，在列表中点选要操作的那一台。"),
            ("5", "危险操作前备份", "解锁、擦除、刷写分区都可能导致数据丢失，务必先备份。"),
        ]
        for num, title, desc in steps:
            row = tk.Frame(card.body, bg=C["card"])
            row.pack(fill="x", pady=4)
            badge = tk.Canvas(row, width=22, height=22, bg=C["card"],
                              highlightthickness=0, bd=0)
            badge.pack(side="left", anchor="n", pady=(1, 0))
            badge.create_oval(1, 1, 21, 21, fill=C["card2"], outline=C["border"])
            badge.create_text(11, 11, text=num, fill=C["accent"], font=FONT["tiny"])
            body = tk.Frame(row, bg=C["card"])
            body.pack(side="left", fill="x", expand=True, padx=(10, 0))
            txt(body, title, "small_bold").pack(anchor="w")
            hint(body, desc).pack(fill="x")

        Banner(card.body, "所有刷写命令都会原样显示在底部控制台，执行前可以先核对参数；"
                          "危险操作默认需要二次确认，可在“设置”中关闭。", "info").pack(
            fill="x", pady=(12, 0))

    # ---------------------------------------------------------- 刷新
    def on_show(self) -> None:
        self._sync_tools()
        self.on_snapshot(self.app.snapshot)

    def on_snapshot(self, snap: Snapshot) -> None:
        rows = []
        for dev in snap.adb:
            state = {"device": "已授权", "unauthorized": "未授权", "offline": "离线",
                     "sideload": "Sideload", "recovery": "Recovery",
                     "bootloader": "Bootloader"}.get(dev.state, dev.state)
            tag = "" if dev.state in ("device", "sideload", "recovery") else "bad"
            rows.append(((dev.serial, state, (dev.model or "—").replace("_", " "),
                          dev.android or "—"), tag))
        self.table.set_rows(rows)

        if snap.fastboot:
            self.lb_fb.configure(text="Fastboot：" + "、".join(snap.fastboot), fg=C["accent"])
        else:
            self.lb_fb.configure(text="Fastboot：未检测到设备", fg=C["muted"])
        if snap.qualcomm:
            names = "、".join(f"{q.name} ({q.pid})" for q in snap.qualcomm)
            self.lb_qc.configure(text=f"EDL (9008)：{names}", fg=C["warn"])
        else:
            self.lb_qc.configure(text="EDL (9008)：未检测到 9008 端口", fg=C["muted"])
        self._sync_tools()
