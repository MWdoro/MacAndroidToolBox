"""设置页：工具路径、行为偏好、维护与关于。"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from ..brand import draw_logo
from ..config import CONFIG_PATH, VERSION, config_dir, log_dir
from ..theme import C, FONT, current_theme
from ..widgets import Banner, Btn, Pill, RoundedCombo, RoundedInput, txt
from .base import BasePage, hint, section_label


class SettingsPage(BasePage):
    key = "settings"
    title = "设置"
    subtitle = "工具链路径、交互偏好与诊断信息"

    def build(self) -> None:
        self.adb_var = tk.StringVar(value=self.app.cfg.get("adb_path", ""))
        self.fb_var = tk.StringVar(value=self.app.cfg.get("fastboot_path", ""))
        self.edl_var = tk.StringVar(value=self.app.cfg.get("edl_path", ""))
        self.confirm_var = tk.BooleanVar(value=bool(self.app.cfg.get("confirm_destructive", True)))
        self.interval_var = tk.StringVar(value=f"{self.app.cfg.get('refresh_interval', 3)} 秒")

        self._build_appearance()
        self._build_paths()
        self._build_behavior()
        self._build_maintenance()
        self._build_about()

    # ---------------------------------------------------------- 界面
    def _build_appearance(self) -> None:
        card = self.card("界面", "主题切换立即生效，并记录到配置文件")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        txt(row, "主题", "small", "text_dim", width=10, anchor="w").pack(side="left")
        current = current_theme()
        self.btn_dark = Btn(row, "暗色", lambda: self.app.apply_theme("dark"),
                            variant="primary" if current == "dark" else "outline",
                            size="sm")
        self.btn_dark.pack(side="left", padx=(0, 8))
        self.btn_light = Btn(row, "亮色", lambda: self.app.apply_theme("light"),
                             variant="primary" if current == "light" else "outline",
                             size="sm")
        self.btn_light.pack(side="left")
        hint(card.body, "切换主题会重建界面；若 EDL 持久会话正在运行，会被自动断开。",
             color="muted").pack(fill="x", pady=(10, 0))

    # ---------------------------------------------------------- 路径
    def _build_paths(self) -> None:
        card = self.card("工具路径", "留空则自动在 PATH 与常见安装目录中查找")
        self.rows: dict[str, tuple[RoundedInput, Pill]] = {}
        for key, label, var in (("adb", "adb", self.adb_var),
                                ("fastboot", "fastboot", self.fb_var),
                                ("edl", "edl", self.edl_var)):
            row = tk.Frame(card.body, bg=C["card"])
            row.pack(fill="x", pady=4)
            txt(row, label, "mono", "text_dim", width=9, anchor="w").pack(side="left")
            entry = RoundedInput(row, textvariable=var, font=FONT["mono_sm"])
            entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
            pill = Pill(row, "检测中", "idle")
            pill.pack(side="right", padx=(8, 0))
            Btn(row, "浏览…", lambda v=var: self._browse(v), variant="ghost", size="sm").pack(
                side="right")
            self.rows[key] = (entry, pill)

        actions = tk.Frame(card.body, bg=C["card"])
        actions.pack(fill="x", pady=(14, 0))
        Btn(actions, "保存并检测", self.save_tools, variant="primary").pack(side="left")
        Btn(actions, "恢复自动检测", self.auto_detect, variant="outline").pack(
            side="left", padx=(8, 0))
        Btn(actions, "打开工具目录", lambda: self._open_dir(config_dir()),
            variant="ghost").pack(side="left", padx=(8, 0))

        self.path_hint = hint(card.body, "填目录（如 platform-tools）或可执行文件完整路径均可。")
        self.path_hint.pack(fill="x", pady=(10, 0))
        self._sync_pills()

    def _browse(self, var: tk.StringVar) -> None:
        path = self.app.pick_file("选择可执行文件", [("所有文件", "*.*")])
        if path:
            var.set(path)

    def save_tools(self) -> None:
        self.app.cfg.update(adb_path=self.adb_var.get().strip(),
                            fastboot_path=self.fb_var.get().strip(),
                            edl_path=self.edl_var.get().strip())
        self.app.tools.refresh(self.adb_var.get().strip(), self.fb_var.get().strip(),
                               self.edl_var.get().strip())
        self._sync_pills()
        self.app.sidebar.update_tools(self.app.tools)
        page = self.app.pages.get("home")
        if page:
            page._sync_tools()
        ok = sum(1 for t in (self.app.tools.adb, self.app.tools.fastboot, self.app.tools.edl) if t.ok)
        self.app.toast(f"已重新检测工具链，{ok}/3 就绪", "ok" if ok == 3 else "warn")

    def auto_detect(self) -> None:
        self.adb_var.set("")
        self.fb_var.set("")
        self.edl_var.set("")
        self.save_tools()

    def _sync_pills(self) -> None:
        for key, (entry, pill) in self.rows.items():
            tool = getattr(self.app.tools, key)
            if tool.ok:
                pill.set("就绪", "ok")
                entry.configure(foreground=C["text"])
            else:
                pill.set("未找到", "err")

    # ---------------------------------------------------------- 行为
    def _build_behavior(self) -> None:
        card = self.card("行为偏好", "设置会立即保存到本地配置文件")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x", pady=4)
        txt(row, "设备刷新间隔", "small", "text_dim", width=14, anchor="w").pack(side="left")
        combo = RoundedCombo(row, textvariable=self.interval_var,
                             values=["1 秒", "2 秒", "3 秒", "5 秒", "10 秒"],
                             readonly=True, chars=5)
        combo.pack(side="left")
        combo.bind_combo("<<ComboboxSelected>>", self._on_interval)
        hint(card.body, "自动轮询 adb devices / fastboot devices，用于实时更新设备状态。",
             color="muted").pack(fill="x", pady=(2, 10))

        check = ttk.Checkbutton(card.body, text="危险操作（刷写、擦除、解锁、写入分区）前二次确认",
                                variable=self.confirm_var, style="M.TCheckbutton",
                                command=self._on_confirm)
        check.pack(anchor="w", pady=2)

        Banner(card.body, "关闭二次确认后，点击按钮会立即执行对应命令。仅在明确知道后果时关闭。",
               "warn").pack(fill="x", pady=(12, 0))

    def _on_interval(self, _e=None) -> None:
        value = int(self.interval_var.get().split()[0])
        self.app.cfg.set("refresh_interval", value)
        self.app.toast(f"刷新间隔已设为 {value} 秒", "ok", 1600)

    def _on_confirm(self) -> None:
        self.app.cfg.set("confirm_destructive", bool(self.confirm_var.get()))

    # ---------------------------------------------------------- 维护
    def _build_maintenance(self) -> None:
        card = self.card("维护", "配置文件、日志与诊断")
        grid = tk.Frame(card.body, bg=C["card"])
        grid.pack(fill="x")
        for idx, (label, cmd) in enumerate((
                ("打开配置目录", lambda: self._open_dir(config_dir())),
                ("打开日志目录", lambda: self._open_dir(log_dir())),
                ("复制诊断信息", self._copy_diagnostic),
                ("查看配置文件", lambda: self._open_dir(CONFIG_PATH)),
                ("重置界面设置", self._reset_settings),
        )):
            Btn(grid, label, cmd, variant="outline").grid(
                row=idx // 3, column=idx % 3, sticky="ew", padx=(0, 8), pady=4)
        for col in range(3):
            grid.columnconfigure(col, weight=1, uniform="m")

        hint(card.body, f"配置文件：{CONFIG_PATH}", color="muted").pack(fill="x", pady=(10, 0))

    def _open_dir(self, path: str) -> None:
        target = path if os.path.isdir(path) else os.path.dirname(path)
        if not os.path.exists(target):
            self.app.toast("目录不存在", "warn")
            return
        try:
            if sys.platform == "darwin":
                subprocess.run(["open", target], check=False)
            elif os.name == "nt":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.run(["xdg-open", target], check=False)
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"无法打开：{exc}", "danger")

    def _copy_diagnostic(self) -> None:
        tools = self.app.tools
        lines = [
            f"macAndroidToolBox {VERSION}",
            f"系统：{platform.platform()}",
            f"Python：{sys.version.split()[0]}",
            f"Tk：{self.tk.call('info', 'patchlevel')}",
            f"adb：{tools.adb.path or '未找到'} ({tools.adb.version or '-'})",
            f"fastboot：{tools.fastboot.path or '未找到'} ({tools.fastboot.version or '-'})",
            f"edl：{tools.edl.path or '未找到'} ({tools.edl.version or '-'})"
            + (f" ⚠ {tools.edl.issue}" if tools.edl.issue else ""),
            f"配置：{CONFIG_PATH}",
        ]
        text = "\n".join(lines)
        self.app.clipboard_clear()
        self.app.clipboard_append(text)
        self.app.toast("诊断信息已复制到剪贴板", "ok")

    def _reset_settings(self) -> None:
        if not self.app.confirm("重置界面设置",
                                "将清空自定义工具路径与行为偏好，并恢复默认值。",
                                "config.json 会被重置", "重置"):
            return
        defaults = {"adb_path": "", "fastboot_path": "", "edl_path": "",
                    "confirm_destructive": True, "refresh_interval": 3}
        self.app.cfg.update(**defaults)
        self.adb_var.set("")
        self.fb_var.set("")
        self.edl_var.set("")
        self.confirm_var.set(True)
        self.interval_var.set("3 秒")
        self.save_tools()

    # ---------------------------------------------------------- 关于
    def _build_about(self) -> None:
        card = self.card("关于", None)
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        mark = tk.Canvas(row, width=44, height=44, bg=C["card"], highlightthickness=0)
        mark.pack(side="left")
        draw_logo(mark, 44)
        info = tk.Frame(row, bg=C["card"])
        info.pack(side="left", padx=(12, 0))
        txt(info, "macAndroidToolBox by冻肉", "h1").pack(anchor="w")
        txt(info, f"版本 {VERSION} · 为 macOS 打造的一体化 Android 工具箱", "small", "muted").pack(
            anchor="w", pady=(2, 0))

        section_label(card.body, "快捷键")
        shortcuts = [
            ("⌘1 / ⌘2 / ⌘3 / ⌘4 / ⌘5", "切换概览 / ADB / Fastboot / EDL / 设置"),
            ("⌘R", "立即刷新设备"),
            ("⌘Q", "退出应用"),
        ]
        for keys, desc in shortcuts:
            line = tk.Frame(card.body, bg=C["card"])
            line.pack(fill="x", pady=2)
            txt(line, keys, "mono_sm", "accent", width=26, anchor="w").pack(side="left")
            txt(line, desc, "small", "text_dim").pack(side="left")

        hint(card.body, "本工具只是 adb / fastboot / edl 的图形前端，不包含任何二进制文件；"
                        "请遵守设备厂商的服务条款与当地法律，刷机风险由使用者自行承担。",
             color="muted").pack(fill="x", pady=(12, 0))

    def on_show(self) -> None:
        self._sync_pills()
