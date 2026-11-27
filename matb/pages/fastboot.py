"""Fastboot 刷写页。"""

from __future__ import annotations

import os
import tkinter as tk

from ..device import Snapshot
from ..theme import C, FONT
from ..widgets import Banner, Btn, DataTable, RoundedCombo, RoundedInput, txt
from .base import BasePage, button_grid, hint, section_label

PARTITIONS = [
    "boot", "init_boot", "vendor_boot", "recovery", "dtbo", "vbmeta",
    "vbmeta_system", "super", "system", "vendor", "product", "odm", "cust",
    "userdata", "cache", "metadata", "misc", "modem", "abl", "xbl", "persist",
    "logo", "boot_a", "boot_b", "system_a", "system_b",
]

IMAGE_TYPES = [("镜像文件", "*.img"), ("所有文件", "*.*")]


class FastbootPage(BasePage):
    key = "fastboot"
    title = "Fastboot 刷写"
    subtitle = "分区刷写、临时引导、槽位切换与解锁操作"

    def build(self) -> None:
        self.part_var = tk.StringVar(value="boot")
        self.img_var = tk.StringVar()
        self.slot_var = tk.StringVar(value="默认槽位")
        self.erase_var = tk.StringVar(value="userdata")
        self._flash_queue: list[tuple[str, str]] = []

        Banner(self.root, "Fastboot 只能看到处于 bootloader / fastbootd 模式的设备。"
                          "从 ADB 页“重启到 Bootloader”即可切换；刷写前请确认镜像与机型完全匹配。",
               "info").pack(fill="x", pady=(0, 14))

        self._build_devices()
        self._build_flash()
        self._build_batch()
        self._build_ops()
        self._build_vars()

    # ---------------------------------------------------------- 设备
    def _build_devices(self) -> None:
        card = self.card("Fastboot 设备", "同一时间通常只有一台设备处于 Fastboot 模式")
        self.table = DataTable(card.body, columns=[("serial", "序列号", 260),
                                                   ("state", "状态", 120)], height=2)
        self.table.pack(fill="x")
        self.dev_hint = hint(card.body, "未检测到 Fastboot 设备。")
        self.dev_hint.pack(fill="x", pady=(8, 0))
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "刷新", self.app.refresh_devices, variant="outline", size="sm").pack(side="left")
        Btn(row, "重启到系统", lambda: self.app.fastboot(["reboot"]),
            variant="ghost", size="sm").pack(side="left", padx=(8, 0))
        Btn(row, "重启到 Fastbootd", lambda: self.app.fastboot(["reboot", "fastboot"]),
            variant="ghost", size="sm").pack(side="left", padx=(8, 0))

    # ---------------------------------------------------------- 刷写
    def _build_flash(self) -> None:
        card = self.card("刷写镜像", "选择分区与镜像文件，命令会先显示在控制台再执行")
        grid = tk.Frame(card.body, bg=C["card"])
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)

        txt(grid, "分区", "small", "text_dim").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        self.part_combo = RoundedCombo(grid, textvariable=self.part_var,
                                       values=PARTITIONS, readonly=False, chars=12)
        self.part_combo.grid(row=0, column=1, sticky="ew", pady=5)

        txt(grid, "槽位", "small", "text_dim").grid(row=0, column=2, sticky="w", padx=(14, 10), pady=5)
        RoundedCombo(grid, textvariable=self.slot_var,
                     values=["默认槽位", "slot a", "slot b", "所有槽位"],
                     readonly=True, chars=8).grid(row=0, column=3, sticky="w", pady=5)

        txt(grid, "镜像", "small", "text_dim").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        RoundedInput(grid, textvariable=self.img_var,
                  font=FONT["mono_sm"]).grid(row=1, column=1, columnspan=2, sticky="ew", pady=5)
        Btn(grid, "浏览…", self._pick_image, variant="outline", size="sm").grid(
            row=1, column=3, sticky="w", padx=(10, 0), pady=5)

        buttons = tk.Frame(card.body, bg=C["card"])
        buttons.pack(fill="x", pady=(14, 0))
        Btn(buttons, "刷入分区", self.flash, variant="primary").pack(side="left")
        Btn(buttons, "临时启动 (boot)", self.temp_boot, variant="outline").pack(
            side="left", padx=(8, 0))
        Btn(buttons, "仅校验镜像", self.check_image, variant="ghost").pack(
            side="left", padx=(8, 0))
        hint(card.body, "“临时启动”只把镜像加载到内存，不写入闪存，适合测试 recovery / boot。",
             color="muted").pack(fill="x", pady=(10, 0))

    def _pick_image(self) -> None:
        path = self.app.pick_file("选择镜像文件", IMAGE_TYPES)
        if path:
            self.img_var.set(path)
            base = os.path.basename(path).lower()
            for part in PARTITIONS:
                if base.startswith(part):
                    self.part_var.set(part)
                    break

    def _slot_args(self) -> list[str]:
        slot = self.slot_var.get()
        if slot == "slot a":
            return ["--slot", "a"]
        if slot == "slot b":
            return ["--slot", "b"]
        if slot == "所有槽位":
            return ["--slot=all"]
        return []

    def flash(self) -> None:
        part = self.part_var.get().strip()
        img = self.img_var.get().strip()
        if not part or not img:
            self.app.toast("请填写分区名并选择镜像文件", "warn")
            return
        if not os.path.exists(img):
            self.app.toast("镜像文件不存在", "danger")
            return
        if not self.app.confirm("刷写分区",
                                f"即将把 {os.path.basename(img)} 写入分区 {part}。"
                                "写入错误的分区可能导致设备无法开机，请确认镜像与机型匹配。",
                                f"fastboot flash {part} {os.path.basename(img)}", "开始刷写"):
            return
        self.app.fastboot(self._slot_args() + ["flash", part, img])

    def temp_boot(self) -> None:
        img = self.img_var.get().strip()
        if not img or not os.path.exists(img):
            self.app.toast("请先选择要临时启动的镜像", "warn")
            return
        self.app.fastboot(["boot", img])

    def check_image(self) -> None:
        img = self.img_var.get().strip()
        if not img or not os.path.exists(img):
            self.app.toast("请先选择镜像文件", "warn")
            return
        size = os.path.getsize(img) / (1024 * 1024)
        with open(img, "rb") as fh:
            head = fh.read(8)
        magic = head[:8].hex()
        self.app.console.log(f"{os.path.basename(img)} · {size:.2f} MB · 头部 {magic}", "dim")
        if b"ANDROID" in head:
            self.app.console.log("检测到 Android boot image 魔数。", "ok")
        else:
            self.app.console.log("未检测到 Android boot image 魔数，可能是稀疏镜像或 raw 镜像。", "warn")

    # ---------------------------------------------------------- 批量
    def _build_batch(self) -> None:
        card = self.card("目录批量刷写", "扫描目录中按分区命名的 .img 文件（boot.img → boot）")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        Btn(row, "选择镜像目录…", self.batch_scan, variant="outline").pack(side="left")
        hint(card.body, "只识别文件名与分区名完全匹配的镜像；执行前会列出刷写计划供确认。",
             color="muted").pack(fill="x", pady=(8, 0))

    def batch_scan(self) -> None:
        directory = self.app.pick_dir("选择包含镜像文件的目录")
        if not directory:
            return
        plan: list[tuple[str, str]] = []
        unknown: list[str] = []
        for name in sorted(os.listdir(directory)):
            if not name.lower().endswith(".img"):
                continue
            part = name[:-4].lower()
            path = os.path.join(directory, name)
            if part in PARTITIONS:
                plan.append((part, path))
            else:
                unknown.append(name)
        if not plan:
            self.app.toast("目录中没有可识别的分区镜像", "warn")
            return
        detail = "\n".join(f"flash {p:<12} {os.path.basename(f)}" for p, f in plan[:10])
        if len(plan) > 10:
            detail += f"\n… 其余 {len(plan) - 10} 个"
        if unknown:
            detail += "\n\n已忽略：" + "、".join(unknown[:6])
        if not self.app.confirm("批量刷写确认",
                                f"将依次刷写 {len(plan)} 个分区，过程中请勿断开数据线。",
                                detail, "开始批量刷写"):
            return
        self._flash_queue = plan
        self._batch_next()

    def _batch_next(self) -> None:
        if not self._flash_queue:
            self.app.console.log("批量刷写流程结束。", "ok")
            self.app.refresh_devices()
            return
        part, path = self._flash_queue.pop(0)

        def done(code, out):
            if code != 0:
                self.app.console.log("批量刷写已中止：当前分区失败。", "err")
                self._flash_queue.clear()
                return
            self._batch_next()

        self.app.fastboot(["flash", part, path], on_done=done)

    # ---------------------------------------------------------- 操作
    def _build_ops(self) -> None:
        card = self.card("常用操作", "槽位切换与解锁操作会影响设备安全状态")
        section_label(card.body, "重启")
        button_grid(card.body, [
            ("重启到系统", lambda: self.app.fastboot(["reboot"]), "primary"),
            ("重启到 Recovery", lambda: self.app.fastboot(["reboot", "recovery"])),
            ("重启到 Bootloader", lambda: self.app.fastboot(["reboot", "bootloader"])),
        ], cols=3).pack(fill="x")

        section_label(card.body, "擦除")
        row = tk.Frame(card.body, bg=C["card"])
        row.pack(fill="x")
        RoundedCombo(row, textvariable=self.erase_var, values=PARTITIONS,
                     readonly=False, chars=16).pack(side="left")
        Btn(row, "擦除分区", self.erase, variant="danger", size="sm").pack(side="left", padx=(8, 0))
        Btn(row, "清除所有用户数据 (-w)", self.wipe, variant="danger", size="sm").pack(
            side="left", padx=(8, 0))

        section_label(card.body, "Bootloader 解锁")
        button_grid(card.body, [
            ("解锁 (unlock)", self.unlock, "warn"),
            ("重新上锁 (lock)", self.lock, "warn"),
            ("查看解锁状态", lambda: self.app.fastboot(["getvar", "unlocked"]), "ghost"),
        ], cols=3).pack(fill="x")
        hint(card.body, "解锁会清除全部数据并使保修失效；部分机型需要先在开发者选项里"
                        "开启“OEM 解锁”。", color="muted").pack(fill="x", pady=(8, 0))

    def erase(self) -> None:
        part = self.erase_var.get().strip()
        if not part:
            return
        if not self.app.confirm("擦除分区", f"将擦除分区 {part}，该分区中的数据会丢失。",
                                f"fastboot erase {part}", "擦除"):
            return
        self.app.fastboot(["erase", part])

    def wipe(self) -> None:
        if not self.app.confirm("清除用户数据",
                                "fastboot -w 会格式化 userdata 与 metadata，"
                                "所有应用与个人数据将被删除。", "fastboot -w", "清除数据"):
            return
        self.app.fastboot(["-w"])

    def unlock(self) -> None:
        if not self.app.confirm("解锁 Bootloader",
                                "解锁后设备每次开机都会提示“设备已解锁”，"
                                "并可能触发 Google 服务与支付类应用的限制。此操作通常不可逆地清除数据。",
                                "fastboot flashing unlock", "确认解锁"):
            return
        self.app.fastboot(["flashing", "unlock"])

    def lock(self) -> None:
        if not self.app.confirm("重新上锁 Bootloader",
                                "仅当系统与所有分区均为官方签名镜像时才可上锁，"
                                "否则设备可能无法启动。",
                                "fastboot flashing lock", "确认上锁"):
            return
        self.app.fastboot(["flashing", "lock"])

    # ---------------------------------------------------------- 变量
    def _build_vars(self) -> None:
        card = self.card("槽位与变量", "读取分区表、当前槽位与设备信息")
        button_grid(card.body, [
            ("当前槽位", lambda: self.app.fastboot(["getvar", "current-slot"]), "outline"),
            ("切换到 A", lambda: self.app.fastboot(["set_active", "a"]), "default"),
            ("切换到 B", lambda: self.app.fastboot(["set_active", "b"]), "default"),
            ("全部变量", lambda: self.app.fastboot(["getvar", "all"]), "ghost"),
            ("设备信息", lambda: self.app.fastboot(["oem", "device-info"]), "ghost"),
            ("分区表", lambda: self.app.fastboot(["getvar", "partition-type:userdata"]), "ghost"),
        ], cols=3).pack(fill="x")

    # ---------------------------------------------------------- 刷新
    def on_snapshot(self, snap: Snapshot) -> None:
        rows = [((serial, "fastboot"), "good") for serial in snap.fastboot]
        self.table.set_rows(rows)
        if snap.fastboot:
            self.dev_hint.configure(text=f"已连接：{snap.fastboot[0]}", fg=C["accent"])
        elif snap.adb:
            self.dev_hint.configure(text="检测到 ADB 设备，可先在 ADB 页重启到 Bootloader。",
                                    fg=C["warn"])
        else:
            self.dev_hint.configure(text="未检测到 Fastboot 设备。", fg=C["muted"])
