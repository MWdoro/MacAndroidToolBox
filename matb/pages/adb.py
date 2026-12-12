"""ADB 调试页。"""

from __future__ import annotations

import os
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, ttk

from ..device import Snapshot
from ..theme import C, FONT
from ..tools import base_env, fmt_cmd
from ..widgets import Btn, DataTable, RoundedInput, txt
from .base import BasePage, button_grid, hint, section_label

REBOOT_TARGETS = [
    ("重启到系统", "system", "primary"),
    ("重启到 Recovery", "recovery", "default"),
    ("重启到 Bootloader", "bootloader", "default"),
    ("重启到 Fastbootd", "fastboot", "default"),
    ("重启到 EDL (9008)", "edl", "warn"),
    ("关机", "shutdown", "danger"),
]


class PackageDialog(tk.Toplevel):
    """应用列表弹窗：搜索 + 双击回填包名。"""

    def __init__(self, parent, packages: list[str], on_pick):
        super().__init__(parent, bg=C["card"])
        self.title("已安装的第三方应用")
        self.configure(padx=0, pady=0)
        self.geometry("460x520")
        self.on_pick = on_pick
        self.packages = sorted(packages)
        wrap = tk.Frame(self, bg=C["card"], padx=16, pady=14)
        wrap.pack(fill="both", expand=True)
        head = tk.Frame(wrap, bg=C["card"])
        head.pack(fill="x")
        txt(head, f"共 {len(self.packages)} 个应用", "h2").pack(side="left")
        Btn(head, "关闭", self.destroy, variant="ghost", size="sm").pack(side="right")

        self.var = tk.StringVar()
        entry = RoundedInput(wrap, textvariable=self.var,
                          font=FONT["small"])
        entry.pack(fill="x", pady=(12, 8))
        entry.bind_entry("<KeyRelease>", lambda e: self._filter())
        entry.focus_set()

        body = tk.Frame(wrap, bg=C["card"])
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("pkg",), show="headings",
                                 style="M.Treeview", selectmode="browse")
        self.tree.heading("pkg", text="包名", anchor="w")
        self.tree.column("pkg", anchor="w", width=400)
        vsb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview,
                            style="M.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._pick())

        btns = tk.Frame(wrap, bg=C["card"])
        btns.pack(fill="x", pady=(10, 0))
        Btn(btns, "填入包名", self._pick, variant="primary", size="sm").pack(side="right")
        Btn(btns, "复制", self._copy, variant="outline", size="sm").pack(side="right", padx=(0, 8))
        self._fill(self.packages)
        self.transient(parent.winfo_toplevel())
        try:
            self.grab_set()
        except Exception:
            pass

    def _fill(self, items: list[str]) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for pkg in items:
            self.tree.insert("", "end", values=(pkg,))

    def _filter(self) -> None:
        key = self.var.get().strip().lower()
        self._fill([p for p in self.packages if key in p.lower()])

    def _current(self):
        sel = self.tree.selection()
        return self.tree.item(sel[0], "values")[0] if sel else None

    def _pick(self) -> None:
        pkg = self._current()
        if pkg:
            self.on_pick(pkg)
            self.destroy()

    def _copy(self) -> None:
        pkg = self._current()
        if pkg:
            self.clipboard_clear()
            self.clipboard_append(pkg)
            self.bell()


class AdbPage(BasePage):
    key = "adb"
    title = "ADB 调试"
    subtitle = "设备重启、应用管理、文件传输、无线调试与 Shell"

    def build(self) -> None:
        self.pkg_var = tk.StringVar()
        self.remote_var = tk.StringVar(value="/sdcard/Download/")
        self.ip_var = tk.StringVar(value="192.168.1.100:5555")
        self.pair_var = tk.StringVar(value="")
        self.pair_code = tk.StringVar(value="")
        self.shell_var = tk.StringVar()
        self._install_queue: list[str] = []
        self._logcat_on = False
        self._record_proc = None
        self._record_remote = "/sdcard/matb_record.mp4"

        self._build_devices()
        self._build_power()
        self._build_apps()
        self._build_files()
        self._build_sideload()
        self._build_wireless()
        self._build_shell()

    # ---------------------------------------------------------- 设备
    def _build_devices(self) -> None:
        card = self.card("目标设备", "点击列表中的设备将其设为后续命令的目标")
        self.table = DataTable(
            card.body,
            columns=[("serial", "序列号", 170), ("state", "状态", 100),
                     ("model", "型号", 170), ("android", "Android", 80)],
            height=3, select_cb=self._select_device)
        self.table.pack(fill="x")
        self.dev_hint = hint(card.body, "尚未检测到设备。请连接数据线并在手机上允许 USB 调试。")
        self.dev_hint.pack(fill="x", pady=(8, 0))
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "刷新列表", self.app.refresh_devices, variant="outline", size="sm").pack(side="left")
        Btn(row, "重启 ADB 服务", self._restart_server, variant="ghost", size="sm").pack(
            side="left", padx=(8, 0))
        Btn(row, "设备信息", self._device_info, variant="ghost", size="sm").pack(
            side="left", padx=(8, 0))

    def _select_device(self, values) -> None:
        if values and self.app.selected.get("adb") != values[0]:
            self.app.selected["adb"] = values[0]
            self.app.console.log(f"已选择设备：{values[0]}", "dim")

    def _restart_server(self) -> None:
        if self.app.tools.adb.ok:
            self.app.runner.run(self.app.tools.adb.argv() + ["kill-server"])
            self.app.after(600, lambda: self.app.runner.run(
                self.app.tools.adb.argv() + ["start-server"]))

    def _device_info(self) -> None:
        self.app.adb(["shell", "getprop ro.product.model; getprop ro.build.version.release;"
                               " getprop ro.build.version.sdk; getprop ro.product.cpu.abi"])

    # ---------------------------------------------------------- 电源
    def _build_power(self) -> None:
        card = self.card("重启与模式切换", "重启不会清除数据；EDL / Bootloader 用于后续刷写")
        items = [(text, (lambda t=target: self._reboot(t)), variant)
                 for text, target, variant in REBOOT_TARGETS]
        button_grid(card.body, items, cols=3, gap=8).pack(fill="x")

    def _reboot(self, target: str) -> None:
        serial = self.app.require_serial()
        if not serial:
            return
        if target in ("edl", "shutdown"):
            label = "进入 EDL 模式" if target == "edl" else "关机"
            if not self.app.confirm(
                    f"确认{label}",
                    "设备将立即断开当前会话。" + (
                        "部分机型进入 EDL 后需要用 Firehose loader 才能退出。"
                        if target == "edl" else ""),
                    f"adb -s {serial} reboot {target}", label):
                return
        self.app.adb(["reboot"] if target == "system" else ["reboot", target], serial=serial)
        self.app.after(4000, self.app.refresh_devices)

    # ---------------------------------------------------------- 应用
    def _build_apps(self) -> None:
        card = self.card("应用管理", "安装 / 卸载 / 停用系统应用（停用可逆，卸载请谨慎）")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        Btn(row, "安装 APK…", self.install_apk, variant="primary").pack(side="left")
        Btn(row, "列出第三方应用", self._list_packages, variant="outline").pack(
            side="left", padx=(8, 0))

        pkg_row = tk.Frame(card.body, bg=C["card"])
        pkg_row.pack(fill="x", pady=(12, 0))
        txt(pkg_row, "包名", "small", "text_dim").pack(side="left", padx=(0, 8))
        RoundedInput(pkg_row, textvariable=self.pkg_var,
                  font=FONT["small"]).pack(side="left", fill="x", expand=True)
        Btn(pkg_row, "卸载", self._uninstall, variant="danger", size="sm").pack(
            side="left", padx=(8, 0))
        Btn(pkg_row, "停用", lambda: self._pkg_action("pm disable-user --user 0"),
            variant="warn", size="sm").pack(side="left", padx=(6, 0))
        Btn(pkg_row, "启用", lambda: self._pkg_action("pm enable"),
            variant="default", size="sm").pack(side="left", padx=(6, 0))
        Btn(pkg_row, "清除数据", lambda: self._pkg_action("pm clear", danger=True),
            variant="ghost", size="sm").pack(side="left", padx=(6, 0))
        hint(card.body, "小技巧：长按应用信息可以看到包名；停用后应用会从桌面消失，"
                        "用“启用”可恢复。", color="muted").pack(fill="x", pady=(8, 0))

    def install_apk(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self, title="选择 APK 文件",
            initialdir=self.app.cfg.get("last_dir"),
            filetypes=[("Android 应用", "*.apk"), ("所有文件", "*.*")])
        if not paths:
            return
        self.app.cfg.set("last_dir", os.path.dirname(paths[0]))
        self._install_queue = list(paths)
        total = len(paths)
        self.app.console.log(f"准备安装 {total} 个 APK…", "dim")
        self._install_next(total)

    def _install_next(self, total: int) -> None:
        if not self._install_queue:
            return
        path = self._install_queue.pop(0)
        self.app.adb(["install", "-r", path],
                     on_done=lambda code, out: self._install_next(total))
        self.app.console.log(f"正在安装：{os.path.basename(path)}"
                             f"（队列剩余 {len(self._install_queue)}）", "dim")

    def _require_pkg(self) -> str | None:
        pkg = self.pkg_var.get().strip()
        if not pkg:
            self.app.toast("请先填写或从列表中选择包名", "warn")
            return None
        return pkg

    def _uninstall(self) -> None:
        pkg = self._require_pkg()
        if not pkg:
            return
        if not self.app.confirm("卸载应用", f"将从设备卸载 {pkg}，应用数据一并删除。",
                                f"adb shell pm uninstall {pkg}", "卸载"):
            return
        self.app.adb(["uninstall", pkg])

    def _pkg_action(self, command: str, danger: bool = False) -> None:
        pkg = self._require_pkg()
        if not pkg:
            return
        if danger and not self.app.confirm("清除应用数据", f"将清除 {pkg} 的全部本地数据。",
                                           f"adb shell {command} {pkg}", "清除"):
            return
        self.app.adb(["shell", f"{command} {pkg}"])

    def _list_packages(self) -> None:
        if not self.app.tools.adb.ok:
            self.app.toast("未找到 adb", "danger")
            return

        def done(code, out):
            pkgs = [line.split(":", 1)[1].strip() for line in out.splitlines()
                    if line.startswith("package:")]
            if not pkgs:
                self.app.toast("未获取到应用列表，请确认设备已授权", "warn")
                return
            PackageDialog(self, pkgs, lambda pkg: self.pkg_var.set(pkg))

        self.app.adb(["shell", "pm list packages -3"], on_done=done)

    # ---------------------------------------------------------- 文件
    def _build_files(self) -> None:
        card = self.card("文件传输与屏幕", "推送到 Download 目录，或从设备拉取文件")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        Btn(row, "推送文件到设备…", self.push_file, variant="default").pack(side="left")
        Btn(row, "从设备拉取…", self.pull_file, variant="default").pack(side="left", padx=(8, 0))
        Btn(row, "截取屏幕…", self.screenshot, variant="default").pack(side="left", padx=(8, 0))
        self.btn_record = Btn(row, "开始录屏", self.toggle_record, variant="outline")
        self.btn_record.pack(side="left", padx=(8, 0))

        row2 = tk.Frame(card.body, bg=C["card"])
        row2.pack(fill="x", pady=(12, 0))
        txt(row2, "拉取路径", "small", "text_dim").pack(side="left", padx=(0, 8))
        RoundedInput(row2, textvariable=self.remote_var,
                  font=FONT["mono_sm"]).pack(side="left", fill="x", expand=True)
        hint(card.body, "截图保存为 PNG；录屏最长 180 秒，停止后自动拉取到本地。",
             color="muted").pack(fill="x", pady=(8, 0))

    # ---------------------------------------------------------- Sideload
    def _build_sideload(self) -> None:
        card = self.card("Sideload 刷入",
                         "在 Recovery 里通过 ADB 侧载 OTA 包或整包固件，不依赖系统是否可启动")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        Btn(row, "选择 ZIP 并刷入…", self.sideload_zip,
            variant="primary").pack(side="left")
        Btn(row, "重启到 Recovery", lambda: self._reboot("recovery"),
            variant="outline").pack(side="left", padx=(8, 0))
        Btn(row, "查看步骤", self._sideload_help,
            variant="ghost").pack(side="left", padx=(8, 0))

        self.sideload_hint = hint(card.body, "", color="muted")
        self.sideload_hint.pack(fill="x", pady=(10, 0))
        self._sideload_idle_text()

    def _sideload_idle_text(self) -> None:
        self.sideload_hint.configure(
            text="步骤：进入 Recovery → Apply update from ADB → 屏幕出现 "
                 "“Now send the package…” → 点左侧按钮选择 zip。",
            fg=C["muted"])

    def _sideload_help(self) -> None:
        self.app.alert(
            "Sideload 使用方法",
            "1. 手机关机，按住 电源 + 音量加 进入 Recovery（部分机型为 电源 + 音量减）；\n"
            "2. 用音量键选择 Apply update from ADB（Android 9 以后在 Apply update → "
            "Apply from ADB），电源键确认；\n"
            "3. 屏幕底部出现 “Now send the package you want to apply…” 时，"
            "回到本页选择 zip；\n"
            "4. 传输期间不要拔线、不要锁屏，完成后设备会自动重启。")

    def sideload_zip(self) -> None:
        if not self.app.tools.adb.ok:
            self.app.toast("未找到 adb，请在“设置”中指定路径", "danger")
            return
        path = filedialog.askopenfilename(
            parent=self, title="选择要 sideload 的 ZIP 包",
            initialdir=self.app.cfg.get("last_dir"),
            filetypes=[("OTA / 固件包", "*.zip"), ("所有文件", "*.*")])
        if not path:
            return
        self.app.cfg.set("last_dir", os.path.dirname(path))
        try:
            size = os.path.getsize(path) / (1024 * 1024)
        except OSError:
            self.app.toast("无法读取该文件", "danger")
            return

        serial = self._sideload_serial()
        in_mode = any(d.state == "sideload" for d in self.app.snapshot.adb)
        detail = f"adb -s {serial} sideload {os.path.basename(path)}" if serial \
            else f"adb sideload {os.path.basename(path)}"
        if not in_mode:
            detail += "\n\n注意：当前没有检测到处于 sideload 模式的设备。"
        if not self.app.confirm(
                "确认 Sideload",
                f"将把 {os.path.basename(path)}（{size:.0f} MB）推送到设备并立即安装。"
                "过程中请勿拔线或锁屏。",
                detail, "开始刷入"):
            return

        self.app.console.log(
            f"Sideload：{os.path.basename(path)} · {size:.1f} MB"
            f"{' · ' + serial if serial else ''}", "dim")
        self.app.adb(["sideload", path], serial=serial, on_done=self._sideload_done)

    def _sideload_serial(self) -> str | None:
        for dev in self.app.snapshot.adb:
            if dev.state == "sideload":
                return dev.serial
        return self.app.selected.get("adb") or (
            self.app.snapshot.adb[0].serial if self.app.snapshot.adb else None)

    def _sideload_done(self, code: int, output: str) -> None:
        low = output.lower()
        if code == 0 or "total xfer" in low:
            self.app.toast("Sideload 完成，设备将自动重启", "ok")
            self.app.console.log("Sideload 成功：安装完成后设备会自行重启。", "ok")
            self.app.after(1500, self.app.refresh_devices)
            return
        if "signature" in low or "verification" in low:
            reason = "签名校验失败：包与机型不匹配，或该包需要先关闭签名校验"
        elif "no devices" in low or "not found" in low or "device offline" in low:
            reason = "未找到处于 sideload 模式的设备，请确认屏幕停在 “Now send the package…”"
        elif "closed" in low or "failed to read command" in low:
            reason = "连接中断：设备可能已退出 sideload 界面，或数据线接触不良"
        else:
            reason = "Sideload 未成功，请查看下方控制台输出"
        self.app.toast(reason, "danger")
        self.app.console.log(f"Sideload 失败：{reason}", "err")

    def push_file(self) -> None:
        serial = self.app.require_serial()
        if not serial:
            return
        path = filedialog.askopenfilename(
            parent=self, title="选择要推送的文件",
            initialdir=self.app.cfg.get("last_dir"),
            filetypes=[("所有文件", "*.*")])
        if not path:
            return
        self.app.cfg.set("last_dir", os.path.dirname(path))
        self.app.adb(["push", path, "/sdcard/Download/"], serial=serial)

    def pull_file(self) -> None:
        serial = self.app.require_serial()
        if not serial:
            return
        remote = self.remote_var.get().strip()
        if not remote:
            self.app.toast("请填写设备上的文件或目录路径", "warn")
            return
        local = filedialog.askdirectory(parent=self, title="选择保存位置",
                                        initialdir=os.path.expanduser("~/Downloads"))
        if not local:
            return
        self.app.adb(["pull", remote, local], serial=serial)

    def screenshot(self) -> None:
        serial = self.app.require_serial()
        if not serial or not self.app.tools.adb.ok:
            return
        default = time.strftime("screenshot-%Y%m%d-%H%M%S.png")
        path = self.app.save_file("保存截图", default, [("PNG 图片", "*.png")])
        if not path:
            return
        adb = self.app.tools.adb.argv()
        self.app.console.command(fmt_cmd(adb + ["-s", serial, "exec-out", "screencap", "-p"])
                                 + f" > {path}")

        def work():
            try:
                with open(path, "wb") as fh:
                    proc = subprocess.run(adb + ["-s", serial, "exec-out", "screencap", "-p"],
                                          stdout=fh, stderr=subprocess.PIPE, timeout=40,
                                          env=base_env())
                ok = proc.returncode == 0 and os.path.getsize(path) > 0
                msg = (f"截图已保存：{os.path.basename(path)}" if ok
                       else f"截图失败：{proc.stderr.decode('utf-8', 'ignore')[:80]}")
                self.app.post(lambda: (self.app.toast(msg, "ok" if ok else "danger"),
                                       self.app.console.log(msg, "ok" if ok else "err")))
            except Exception as exc:  # noqa: BLE001
                message = f"截图失败：{exc}"
                self.app.post(lambda m=message: self.app.toast(m, "danger"))

        threading.Thread(target=work, daemon=True).start()

    def toggle_record(self) -> None:
        if self._record_proc is None:
            self._start_record()
        else:
            self._stop_record()

    def _start_record(self) -> None:
        serial = self.app.require_serial()
        if not serial or not self.app.tools.adb.ok:
            return
        adb = self.app.tools.adb.argv()
        argv = adb + ["-s", serial, "shell", "screenrecord",
                      "--bit-rate", "8000000", "--time-limit", "180", self._record_remote]
        self.app.console.command(fmt_cmd(argv))
        try:
            self._record_proc = subprocess.Popen(
                argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, text=True, env=base_env(),
                preexec_fn=os.setsid if os.name != "nt" else None)
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"无法启动录屏：{exc}", "danger")
            return
        self.btn_record.set_text("停止并保存")
        self.btn_record.set_variant("danger")
        self.app.toast("录屏已开始，最长 180 秒", "ok")
        threading.Thread(target=self._wait_record, daemon=True).start()

    def _wait_record(self) -> None:
        proc = self._record_proc
        if proc is None:
            return
        try:
            proc.wait()
        except Exception:
            pass

    def _stop_record(self) -> None:
        proc, self._record_proc = self._record_proc, None
        serial = self.app.selected.get("adb") or (
            self.app.snapshot.adb[0].serial if self.app.snapshot.adb else None)
        try:
            if proc and proc.poll() is None:
                if proc.stdin:
                    proc.stdin.write("\x03")
                    proc.stdin.flush()
                proc.wait(timeout=6)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        self.btn_record.set_text("开始录屏")
        self.btn_record.set_variant("outline")
        if not serial:
            return
        target = self.app.save_file("保存录屏", time.strftime("screenrecord-%Y%m%d-%H%M%S.mp4"),
                                    [("MP4 视频", "*.mp4")])
        if target:
            self.app.adb(["pull", self._record_remote, target], serial=serial)

    # ---------------------------------------------------------- 无线
    def _build_wireless(self) -> None:
        card = self.card("无线调试", "同一 Wi-Fi 下可脱离数据线，Android 11+ 支持配对码配对")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        txt(row, "地址", "small", "text_dim").pack(side="left", padx=(0, 8))
        RoundedInput(row, textvariable=self.ip_var,
                  font=FONT["mono_sm"], width=24).pack(side="left")
        Btn(row, "连接", self._wifi_connect, variant="primary", size="sm").pack(
            side="left", padx=(8, 0))
        Btn(row, "断开所有", lambda: self.app.adb(["disconnect"]),
            variant="ghost", size="sm").pack(side="left", padx=(6, 0))
        Btn(row, "开启 tcpip 5555", lambda: self.app.adb(["tcpip", "5555"]),
            variant="outline", size="sm").pack(side="left", padx=(14, 0))

        pair = tk.Frame(card.body, bg=C["card"])
        pair.pack(fill="x", pady=(10, 0))
        txt(pair, "配对", "small", "text_dim").pack(side="left", padx=(0, 8))
        RoundedInput(pair, textvariable=self.pair_var,
                  font=FONT["mono_sm"], width=18).pack(side="left")
        RoundedInput(pair, textvariable=self.pair_code,
                  font=FONT["mono_sm"], width=8).pack(side="left", padx=(6, 0))
        Btn(pair, "配对", self._wifi_pair, variant="outline", size="sm").pack(
            side="left", padx=(8, 0))
        hint(card.body, "格式：配对地址填 IP:端口（如 192.168.1.8:37123），"
                        "配对码为手机显示的 6 位数字。", color="muted").pack(fill="x", pady=(8, 0))

    def _wifi_connect(self) -> None:
        addr = self.ip_var.get().strip()
        if ":" not in addr:
            addr = addr + ":5555"
        self.app.adb(["connect", addr])
        self.app.after(1500, self.app.refresh_devices)

    def _wifi_pair(self) -> None:
        addr = self.pair_var.get().strip()
        code = self.pair_code.get().strip()
        if not addr or not code:
            self.app.toast("请填写配对地址与配对码", "warn")
            return
        self.app.adb(["pair", addr, code])

    # ---------------------------------------------------------- Shell
    def _build_shell(self) -> None:
        card = self.card("Shell", "命令在设备端执行，输出显示在底部控制台")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        entry = RoundedInput(row, textvariable=self.shell_var,
                          font=FONT["mono"])
        entry.pack(side="left", fill="x", expand=True)
        entry.bind_entry("<Return>", lambda e: self.run_shell())
        Btn(row, "执行", self.run_shell, variant="primary").pack(side="left", padx=(8, 0))

        section_label(card.body, "常用命令")
        chips = tk.Frame(card.body, bg=C["card"])
        chips.pack(fill="x")
        quick = [
            ("型号", "getprop ro.product.model"),
            ("系统版本", "getprop ro.build.version.release"),
            ("电池", "dumpsys battery"),
            ("存储", "df -h /data"),
            ("分辨率", "wm size"),
            ("第三方应用", "pm list packages -3"),
            ("Kernel", "uname -a"),
        ]
        for idx, (label, cmd) in enumerate(quick):
            btn = Btn(chips, label, lambda c=cmd: self._quick_shell(c),
                      variant="ghost", size="sm")
            btn.grid(row=idx // 4, column=idx % 4, sticky="w", padx=(0, 6), pady=(0, 6))

        log_row = tk.Frame(card.body, bg=C["card"])
        log_row.pack(fill="x", pady=(6, 0))
        self.btn_logcat = Btn(log_row, "开始实时日志", self.toggle_logcat, variant="outline")
        self.btn_logcat.pack(side="left")
        Btn(log_row, "清空日志缓存", lambda: self.app.adb(["logcat", "-c"]),
            variant="ghost", size="sm").pack(side="left", padx=(8, 0))

    def _quick_shell(self, cmd: str) -> None:
        self.shell_var.set(cmd)
        self.run_shell()

    def run_shell(self) -> None:
        cmd = self.shell_var.get().strip()
        if not cmd:
            return
        serial = self.app.require_serial()
        if not serial:
            return
        self.app.adb(["shell", cmd], serial=serial)

    def start_logcat(self) -> None:
        if not self._logcat_on:
            self.toggle_logcat()

    def toggle_logcat(self) -> None:
        if self._logcat_on:
            self.app.runner.cancel_background()
            self._logcat_on = False
            self.btn_logcat.set_text("开始实时日志")
            self.btn_logcat.set_variant("outline")
            return
        self._logcat_on = True
        self.btn_logcat.set_text("停止日志")
        self.btn_logcat.set_variant("danger")
        self.app.adb(["logcat", "-v", "time"], background=True,
                     on_done=lambda code, out: self._logcat_done())

    def _logcat_done(self) -> None:
        self._logcat_on = False
        try:
            self.btn_logcat.set_text("开始实时日志")
            self.btn_logcat.set_variant("outline")
        except Exception:
            pass

    # ---------------------------------------------------------- 刷新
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

        sd = next((d for d in snap.adb if d.state == "sideload"), None)
        if getattr(self, "sideload_hint", None) is not None:
            if sd is not None:
                self.sideload_hint.configure(
                    text=f"Sideload 模式就绪：{sd.serial} · 选择 zip 即可开始推送。",
                    fg=C["accent"])
            else:
                self._sideload_idle_text()
        if not snap.adb:
            self.dev_hint.configure(text="尚未检测到设备。请连接数据线并在手机上允许 USB 调试。",
                                    fg=C["muted"])
        elif any(d.state == "unauthorized" for d in snap.adb):
            self.dev_hint.configure(text="设备未授权：请在手机弹窗中点击“允许 USB 调试”。",
                                    fg=C["warn"])
        else:
            target = self.app.selected.get("adb") or (snap.adb[0].serial if snap.adb else None)
            self.dev_hint.configure(text=f"当前目标：{target or '未选择'}"
                                         " · 命令会带上 -s 参数指定该设备", fg=C["text_dim"])
