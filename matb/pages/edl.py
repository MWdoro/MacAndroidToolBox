"""EDL（Qualcomm 9008）深度刷写页。"""

from __future__ import annotations

import os
import shlex
import time
import tkinter as tk
from tkinter import ttk

from ..device import Snapshot
from ..edl_session import SESSION_SAFE, EdlSession, STATE_TEXT
from ..theme import C, FONT
from ..widgets import (Banner, Btn, DataTable, Pill, RoundedCombo,
                       RoundedInput, dot, txt)
from .base import BasePage, hint, section_label


class EdlPage(BasePage):
    key = "edl"
    title = "EDL 深度刷写"
    subtitle = "Qualcomm 9008 · Firehose 协议 · 分区读写与 GPT 操作"

    def build(self) -> None:
        self.loader_var = tk.StringVar()
        self.memory_var = tk.StringVar(value="自动")
        self.read_part = tk.StringVar(value="boot")
        self.write_part = tk.StringVar(value="boot")
        self.write_img = tk.StringVar()
        self.erase_part = tk.StringVar(value="userdata")
        self.custom_cmd = tk.StringVar(value="printgpt")
        self.auto_gpt = tk.BooleanVar(value=True)
        self.session = EdlSession(self.app, self._on_session_state)

        Banner(self.root, "EDL 直接与闪存控制器通信，写入错误的分区或使用不匹配的 loader "
                          "可能让设备彻底无法启动。请确认已备份 GPT 与关键分区，并保证电量充足。",
               "danger", "高风险操作").pack(fill="x", pady=(0, 14))

        self._build_env()
        self._build_session()
        self._build_ops()
        self._build_custom()
        self._build_prep()

    # ---------------------------------------------------------- 环境
    def _build_env(self) -> None:
        card = self.card("9008 连接", "设备需进入 EDL 模式；macOS 无需额外驱动")
        head = tk.Frame(card.body, bg=C["card"])
        head.pack(fill="x")
        self.tool_pill = Pill(head, "edl 未安装", "err")
        self.tool_pill.pack(side="right")
        txt(head, "edl 工具链", "small_bold").pack(side="left")

        self.table = DataTable(card.body,
                               columns=[("name", "USB 设备", 250), ("vid", "VID", 70),
                                        ("pid", "PID", 70), ("sn", "序列号", 140)],
                               height=2)
        self.table.empty.configure(text="")

        self.dev_hint = hint(card.body, "未检测到 Qualcomm 9008 端口。")
        self.dev_hint.pack(fill="x", pady=(8, 0))

        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        Btn(row, "重新扫描", self._rescan, variant="outline", size="sm").pack(side="left")
        Btn(row, "如何进入 EDL", self._show_enter_help, variant="ghost", size="sm").pack(
            side="left", padx=(8, 0))

        self.tool_hint = hint(card.body, "")
        self.tool_hint.pack(fill="x", pady=(8, 0))

    def _pick_loader(self) -> None:
        path = self.app.pick_file(
            "选择 Firehose loader",
            [("Firehose loader", "*.mbn *.elf *.bin"), ("所有文件", "*.*")])
        if path:
            self.loader_var.set(path)

    def _rescan(self) -> None:
        self.app.refresh_devices()

    def _show_enter_help(self) -> None:
        self.app.alert(
            "进入 EDL (9008) 的常见方式",
            "1. 已开启 ADB：在 ADB 页点击“重启到 EDL (9008)”，或执行 adb reboot edl。\n"
            "2. 关机后按住音量上+音量下再插入 USB（多数高通机型）。\n"
            "3. 部分机型需要短接主板测试点或使用深度刷机线。\n\n"
            "进入后设备管理器 / 系统信息中会出现 QDLoader 9008 端口，屏幕保持黑屏。")

    # ---------------------------------------------------------- 持久会话
    def _build_session(self) -> None:
        card = self.card("持久会话", "常驻 edl server 持有 Firehose 连接，读写分区不再重复握手")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        self.ses_dot = dot(row, "#4a5262", 9)
        self.ses_dot.pack(side="left", pady=(2, 0))
        self.ses_text = txt(row, "未连接", "h1")
        self.ses_text.pack(side="left", padx=(9, 10))
        self.ses_pill = Pill(row, "idle", "idle")
        self.ses_pill.pack(side="left")

        self.btn_session_off = Btn(row, "断开", self._stop_session,
                                   variant="ghost", size="sm")
        self.btn_session_off.pack(side="right")
        self.btn_session_on = Btn(row, "建立会话", self._start_session,
                                  variant="primary", size="sm")
        self.btn_session_on.pack(side="right", padx=(0, 8))

        loader_row = tk.Frame(card.body, bg=C["card"])
        loader_row.pack(fill="x", pady=(12, 0))
        txt(loader_row, "Loader", "small", "text_dim", width=7, anchor="w").pack(side="left")
        RoundedInput(loader_row, textvariable=self.loader_var,
                  font=FONT["mono_sm"]).pack(side="left", fill="x", expand=True, padx=(4, 0))
        Btn(loader_row, "浏览…", self._pick_loader, variant="outline", size="sm").pack(
            side="left", padx=(8, 0))
        txt(loader_row, "存储", "small", "muted").pack(side="left", padx=(12, 6))
        RoundedCombo(loader_row, textvariable=self.memory_var,
                     values=["自动", "ufs", "emmc", "sdcard"],
                     readonly=True, chars=6).pack(side="left")

        info = tk.Frame(card.body, bg=C["card"])
        info.pack(fill="x", pady=(12, 0))
        self.ses_port = self._info_cell(info, "端口", "—", 0)
        self.ses_loader = self._info_cell(info, "Loader", "—", 1)
        self.ses_uptime = self._info_cell(info, "已保持", "—", 2)
        self.ses_mode = self._info_cell(info, "执行方式", "一次性命令", 3)

        opt = tk.Frame(card.body, bg=C["card"])
        opt.pack(fill="x", pady=(12, 0))
        ttk.Checkbutton(opt, text="连接成功后自动读取 GPT（分区表输出到控制台）",
                        variable=self.auto_gpt, style="M.TCheckbutton").pack(side="left")
        hint(card.body, "会话期间“读取 / 写入 / 擦除 / 重置”都复用这条连接；"
                        "写分区失败或超时后程序会主动断开会话，避免状态不同步。",
             color="muted").pack(fill="x", pady=(8, 0))
        self.app.after(1000, self._tick_uptime)

    def _info_cell(self, parent, title: str, value: str, col: int) -> tk.Label:
        cell = tk.Frame(parent, bg=C["card"])
        cell.grid(row=0, column=col, sticky="w", padx=(0, 26))
        parent.columnconfigure(col, weight=1, uniform="ses")
        txt(cell, title, "tiny", "muted").pack(anchor="w")
        lb = txt(cell, value, "small", "text_dim")
        lb.pack(anchor="w", pady=(3, 0))
        return lb

    def _tick_uptime(self) -> None:
        try:
            if self.session.connected and self.session.started_at:
                seconds = int(time.time() - self.session.started_at)
                self.ses_uptime.configure(text=f"{seconds // 60:02d}:{seconds % 60:02d}")
            self.app.after(1000, self._tick_uptime)
        except Exception:
            pass

    def _start_session(self) -> None:
        if not self.app.tools.edl.ok:
            self.app.toast("未找到 edl，请先在“设置”或上方安装指引中配置", "danger")
            return
        loader = self.loader_var.get().strip()
        options: list[str] = []
        if loader:
            if not os.path.exists(loader):
                self.app.toast("loader 文件不存在", "danger")
                return
            options.append(f"--loader={loader}")
        memory = self.memory_var.get()
        if memory in ("ufs", "emmc", "sdcard"):
            options.append(f"--memory={memory}")
        self.session.start(self.app.tools.edl.argv(), options,
                           loader_name=os.path.basename(loader) if loader else "自动识别",
                           memory=memory)
        self._sync_session()

    def _stop_session(self) -> None:
        if self.session.state == "idle":
            return
        self.session.stop("已手动断开")
        self._sync_session()

    def _on_session_state(self, state: str, message: str) -> None:
        self._sync_session()
        if state == "connected":
            self.app.toast("持久会话已建立，读写分区将复用该连接", "ok")
            if self.auto_gpt.get():
                self.session.run(["printgpt"], "读取 GPT")
        elif state == "error":
            self.app.toast(message or "会话建立失败", "danger")
        elif state == "lost":
            self.app.toast(message or "会话已断开", "warn")

    def _sync_session(self) -> None:
        state = self.session.state
        colors = {"idle": "#4a5262", "starting": C["warn"],
                  "connected": C["accent"], "error": C["danger"], "lost": C["danger"]}
        self.ses_dot.itemconfigure(1, fill=colors.get(state, "#4a5262"))
        self.ses_text.configure(text=STATE_TEXT.get(state, state))
        if state == "connected":
            self.ses_pill.set("Firehose 在线", "ok")
        elif state == "starting":
            self.ses_pill.set("启动中", "warn")
        elif state in ("error", "lost"):
            self.ses_pill.set("不可用", "err")
        else:
            self.ses_pill.set("空闲", "idle")
        self.btn_session_on.set_enabled(state == "idle")
        self.btn_session_off.set_enabled(state in ("starting", "connected"))
        self.ses_port.configure(text=f"127.0.0.1:{self.session.port}" if self.session.port else "—")
        self.ses_loader.configure(text=self.session.loader_name or "—")
        self.ses_mode.configure(
            text="持久会话（复用连接）" if state == "connected" else "一次性命令",
            fg=C["accent"] if state == "connected" else C["text_dim"])
        if state != "connected":
            self.ses_uptime.configure(text="—")

    def shutdown(self) -> None:
        self.session.stop("应用退出")

    # ---------------------------------------------------------- 操作
    def _build_ops(self) -> None:
        card = self.card("分区操作", "所有命令都会显示在控制台，便于核对")

        row1 = tk.Frame(card.body, bg=C["card"])
        row1.pack(fill="x")
        Btn(row1, "读取 GPT 分区表", lambda: self._run("printgpt"),
            variant="primary").pack(side="left")
        Btn(row1, "重置设备 (reset)", self._reset, variant="outline").pack(
            side="left", padx=(8, 0))
        hint(card.body, "首次连接建议先执行“读取 GPT”，确认分区名后再进行读写。",
             color="muted").pack(fill="x", pady=(8, 12))

        section_label(card.body, "读取分区 → 本地镜像")
        read_row = tk.Frame(card.body, bg=C["card"])
        read_row.pack(fill="x")
        RoundedInput(read_row, textvariable=self.read_part,
                  font=FONT["mono_sm"], width=22).pack(side="left", fill="x", expand=True)
        Btn(read_row, "读取并保存…", self._read_partition, variant="outline").pack(
            side="left", padx=(8, 0))

        section_label(card.body, "写入镜像 → 设备分区")
        write_row = tk.Frame(card.body, bg=C["card"])
        write_row.pack(fill="x")
        RoundedInput(write_row, textvariable=self.write_part,
                  font=FONT["mono_sm"], width=16).pack(side="left")
        RoundedInput(write_row, textvariable=self.write_img,
                  font=FONT["mono_sm"]).pack(side="left", fill="x", expand=True, padx=(8, 0))
        Btn(write_row, "选择…", self._pick_write_img, variant="outline", size="sm").pack(
            side="left", padx=(8, 0))
        Btn(write_row, "写入", self._write_partition, variant="danger").pack(
            side="left", padx=(8, 0))

        section_label(card.body, "擦除分区")
        erase_row = tk.Frame(card.body, bg=C["card"])
        erase_row.pack(fill="x")
        RoundedInput(erase_row, textvariable=self.erase_part,
                  font=FONT["mono_sm"], width=22).pack(side="left", fill="x", expand=True)
        Btn(erase_row, "擦除", self._erase_partition, variant="danger").pack(
            side="left", padx=(8, 0))

    def _pick_write_img(self) -> None:
        path = self.app.pick_file("选择要写入的镜像", [("镜像文件", "*.img *.bin"),
                                                     ("所有文件", "*.*")])
        if path:
            self.write_img.set(path)

    def _base_args(self) -> list[str] | None:
        args: list[str] = []
        loader = self.loader_var.get().strip()
        if loader:
            if not os.path.exists(loader):
                self.app.toast("loader 文件不存在", "danger")
                return None
            args.append(f"--loader={loader}")
        mem = self.memory_var.get()
        if mem in ("ufs", "emmc", "sdcard"):
            args.append(f"--memory={mem}")
        return args

    def _run(self, *args: str) -> None:
        if self.session.connected and args and args[0] in SESSION_SAFE:
            if self.session.run(list(args), title=args[0]):
                return
        base = self._base_args()
        if base is None:
            return
        self.app.edl(base + list(args))

    def _reset(self) -> None:
        if not self.app.confirm("重置设备", "执行 edl reset 后设备会退出 9008 并尝试正常启动。",
                                "edl reset", "重置"):
            return
        self._run("reset")

    def _read_partition(self) -> None:
        part = self.read_part.get().strip()
        if not part:
            self.app.toast("请填写分区名", "warn")
            return
        path = self.app.save_file("保存分区镜像", f"{part}.img",
                                  [("镜像文件", "*.img"), ("所有文件", "*.*")])
        if not path:
            return
        self._run("r", part, path)

    def _write_partition(self) -> None:
        part = self.write_part.get().strip()
        img = self.write_img.get().strip()
        if not part or not img:
            self.app.toast("请填写分区名并选择镜像", "warn")
            return
        if not os.path.exists(img):
            self.app.toast("镜像文件不存在", "danger")
            return
        size = os.path.getsize(img) / (1024 * 1024)
        if not self.app.confirm("写入分区",
                                f"即将把 {os.path.basename(img)}（{size:.1f} MB）写入分区 {part}。"
                                "写入过程不可中断，错误的分区或镜像会导致设备无法启动。",
                                f"edl w {part} {os.path.basename(img)}", "确认写入"):
            return
        self._run("w", part, img)

    def _erase_partition(self) -> None:
        part = self.erase_part.get().strip()
        if not part:
            return
        if not self.app.confirm("擦除分区", f"将擦除 {part} 分区，数据无法恢复。",
                                f"edl e {part}", "擦除"):
            return
        self._run("e", part)

    # ---------------------------------------------------------- 自定义
    def _build_custom(self) -> None:
        card = self.card("自定义 edl 命令", "高级用法：参数会原样传给 edl")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        txt(row, "edl", "mono", "muted").pack(side="left", padx=(0, 8))
        entry = RoundedInput(row, textvariable=self.custom_cmd,
                          font=FONT["mono_sm"])
        entry.pack(side="left", fill="x", expand=True)
        entry.bind_entry("<Return>", lambda e: self._run_custom())
        Btn(row, "执行", self._run_custom, variant="primary").pack(side="left", padx=(8, 0))
        hint(card.body, "示例：printgpt  /  r boot boot.img  /  w boot boot.img  /  "
                        "e cache  /  reset", color="muted").pack(fill="x", pady=(8, 0))

    def _run_custom(self) -> None:
        raw = self.custom_cmd.get().strip()
        if not raw:
            return
        try:
            parts = shlex.split(raw)
        except ValueError as exc:
            self.app.toast(f"参数解析失败：{exc}", "danger")
            return
        if parts and parts[0] == "edl":
            parts = parts[1:]
        if self.session.connected:
            if not self.app.confirm(
                    "持久会话正在占用设备",
                    "自定义命令会以一次性方式执行，需要先断开当前会话。是否断开会话并继续？",
                    f"edl {' '.join(parts)}", "断开会话并执行", danger=False):
                return
            self.session.stop("为执行一次性命令而断开")
            self._sync_session()
        base = self._base_args()
        if base is None:
            return
        self.app.edl(base + list(parts))

    # ---------------------------------------------------------- 说明
    def _build_prep(self) -> None:
        card = self.card("工具与驱动准备", "macOS 上使用 libusb 直接访问 9008 端口")
        steps = [
            ("安装 libusb", "brew install libusb"),
            ("获取 edl 源码", "git clone https://github.com/bkerler/edl.git ~/.edl"),
            ("拉取 loader", "cd ~/.edl && git submodule update --init --recursive"),
            ("创建虚拟环境", "python3 -m venv ~/.edl-venv"),
            ("安装依赖", "~/.edl-venv/bin/pip install -r ~/.edl/requirements.txt"),
            ("安装命令", "~/.edl-venv/bin/pip install ~/.edl"),
            ("验证安装", "~/.edl-venv/bin/edl --help"),
        ]
        for title, cmd in steps:
            row = tk.Frame(card.body, bg=C["card"])
            row.pack(fill="x", pady=3)
            txt(row, title, "small", "text_dim", width=16, anchor="w").pack(side="left")
            box = tk.Frame(row, bg=C["console"], highlightthickness=1,
                           highlightbackground=C["border"])
            box.pack(side="left", fill="x", expand=True)
            txt(box, cmd, "mono_sm", "text_dim", bg="console").pack(
                side="left", padx=8, pady=4)
            Btn(row, "复制", lambda c=cmd: self._copy(c), variant="ghost", size="sm").pack(
                side="left", padx=(6, 0))
        hint(card.body, "装好后在“设置 → 工具路径”里把 edl 指向 ~/.edl-venv/bin/edl。"
                        "PyPI 上的 edl 是另一个同名库（EDL 阅读器），不能用于 9008；"
                        "macOS 的 Homebrew Python 禁止全局 pip 安装，所以用 venv。",
             color="muted").pack(fill="x", pady=(10, 0))
        hint(card.body, "若 edl 报错 “no devices found”，请确认设备确实处于 9008 模式，"
                        "并检查 USB 线材与端口；Linux 下还需要配置 udev 规则。",
             color="muted").pack(fill="x", pady=(4, 0))

    def _copy(self, text: str) -> None:
        self.app.clipboard_clear()
        self.app.clipboard_append(text)
        self.app.toast(f"已复制：{text}", "ok")

    # ---------------------------------------------------------- 刷新
    def on_show(self) -> None:
        self.on_snapshot(self.app.snapshot)
        self._sync_session()

    def on_snapshot(self, snap: Snapshot) -> None:
        rows = [((q.name, q.vid, q.pid, q.serial or "—"), "warn") for q in snap.qualcomm]
        self.table.set_rows(rows)
        if rows:
            self.table.tree.configure(height=min(2, len(rows)))
            if not self.table.winfo_ismapped():
                self.table.pack(fill="x", pady=(8, 0), before=self.dev_hint)
        else:
            self.table.pack_forget()
        if snap.qualcomm:
            self.dev_hint.configure(
                text=f"检测到 {len(snap.qualcomm)} 个 Qualcomm 端口，可以开始 Firehose 会话。",
                fg=C["warn"])
        else:
            self.dev_hint.configure(text="未检测到 Qualcomm 9008 端口。", fg=C["muted"])

        tool = self.app.tools.edl
        if tool.ok and not tool.issue:
            self.tool_pill.set("edl 就绪", "ok")
            self.tool_hint.configure(
                text=f"{tool.path} · {tool.version or '版本未知'}", fg=C["muted"])
        elif tool.ok:
            self.tool_pill.set("edl 异常", "warn")
            self.tool_hint.configure(text=f"⚠ {tool.issue}", fg=C["warn"])
        else:
            self.tool_pill.set("edl 未安装", "err")
            self.tool_hint.configure(
                text="未找到 edl：按下方步骤安装后，在“设置 → 工具路径”里指定 "
                     "~/.edl-venv/bin/edl", fg=C["muted"])
