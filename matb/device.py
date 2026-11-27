"""设备探测：ADB / Fastboot / Qualcomm EDL(9008)。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field

from .tools import ToolChain, query

QUALCOMM_VID = "05c6"
EDL_PIDS = {
    "9008": "9008 · EDL",
    "900e": "900e · EDL",
    "901d": "901d · EDL",
    "9091": "9091 · QDL",
    "9025": "9025 · QDL",
}


@dataclass
class AdbDevice:
    serial: str
    state: str = "device"
    model: str = ""
    product: str = ""
    device: str = ""
    android: str = ""
    sdk: str = ""

    @property
    def title(self) -> str:
        if self.model:
            return self.model.replace("_", " ")
        return self.serial

    @property
    def authorized(self) -> bool:
        return self.state == "device"


@dataclass
class QualcommDevice:
    name: str
    vid: str
    pid: str
    serial: str = ""

    @property
    def mode(self) -> str:
        return EDL_PIDS.get(self.pid.lower(), self.pid)


@dataclass
class Snapshot:
    adb: list[AdbDevice] = field(default_factory=list)
    fastboot: list[str] = field(default_factory=list)
    qualcomm: list[QualcommDevice] = field(default_factory=list)
    adb_error: str = ""
    fastboot_error: str = ""
    at: float = 0.0

    @property
    def adb_count(self) -> int:
        return len(self.adb)

    @property
    def any_device(self) -> bool:
        return bool(self.adb or self.fastboot or self.qualcomm)


# ------------------------------------------------------------------ ADB


def parse_adb_devices(text: str) -> list[AdbDevice]:
    devices: list[AdbDevice] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        dev = AdbDevice(serial=serial, state=state)
        for token in parts[2:]:
            if ":" in token:
                key, _, value = token.partition(":")
                if key == "model":
                    dev.model = value
                elif key == "product":
                    dev.product = value
                elif key == "device":
                    dev.device = value
        devices.append(dev)
    return devices


def adb_devices(tools: ToolChain) -> tuple[list[AdbDevice], str]:
    if not tools.adb.ok:
        return [], "未安装 adb"
    code, out = query(tools.adb.argv() + ["devices", "-l"], timeout=8)
    if code != 0 and "daemon" not in out.lower():
        return [], out.splitlines()[0] if out else "adb 执行失败"
    devices = parse_adb_devices(out)
    # 只为在线设备补充型号 / 系统版本，避免拖慢轮询
    for dev in devices[:6]:
        if dev.state != "device":
            continue
        code, props = query(
            tools.adb.argv() + ["-s", dev.serial, "shell",
                                "getprop ro.product.model; getprop ro.build.version.release;"
                                " getprop ro.build.version.sdk"], timeout=5)
        if code == 0:
            lines = [ln.strip() for ln in props.splitlines() if ln.strip()]
            if lines:
                dev.model = dev.model or lines[0]
            if len(lines) > 1:
                dev.android = lines[1]
            if len(lines) > 2:
                dev.sdk = lines[2]
    return devices, ""


def fastboot_devices(tools: ToolChain) -> tuple[list[str], str]:
    if not tools.fastboot.ok:
        return [], "未安装 fastboot"
    code, out = query(tools.fastboot.argv() + ["devices"], timeout=8)
    if code != 0:
        return [], out.splitlines()[0] if out else "fastboot 执行失败"
    serials = []
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0] and not parts[0].lower().startswith(("<", "list")):
            serials.append(parts[0])
    return serials, ""


# ------------------------------------------------------------------ Qualcomm


def _parse_system_profiler(payload: dict) -> list[QualcommDevice]:
    found: list[QualcommDevice] = []

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        vid = str(node.get("vendor_id", ""))
        pid = str(node.get("product_id", ""))
        if QUALCOMM_VID in vid.lower() and pid.lower().endswith(tuple(EDL_PIDS)):
            found.append(QualcommDevice(
                name=str(node.get("_name", "Qualcomm 设备")),
                vid=vid.split()[0] if vid else "0x05c6",
                pid=pid.split()[0] if pid else "",
                serial=str(node.get("serial_num", "")),
            ))
        for key in ("_items", "items"):
            if key in node:
                walk(node[key])

    for key, value in payload.items():
        walk(value)
    return found


def _qualcomm_macos() -> list[QualcommDevice]:
    try:
        proc = subprocess.run(["system_profiler", "SPUSBDataType", "-json"],
                              capture_output=True, text=True, timeout=20)
        if proc.returncode == 0 and proc.stdout:
            return _parse_system_profiler(json.loads(proc.stdout))
    except Exception:
        pass
    return []


def _qualcomm_linux() -> list[QualcommDevice]:
    found: list[QualcommDevice] = []
    try:
        proc = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=6)
        for line in proc.stdout.splitlines():
            low = line.lower()
            if f"{QUALCOMM_VID}:" in low:
                pid = low.split(f"{QUALCOMM_VID}:")[1][:4]
                if pid in EDL_PIDS:
                    name = line.split("ID ")[-1]
                    found.append(QualcommDevice(name=name, vid="0x05c6", pid=pid))
    except Exception:
        pass
    return found


_QC_CACHE: tuple[float, list[QualcommDevice]] = (0.0, [])


def qualcomm_devices(force: bool = False, ttl: float = 10.0) -> list[QualcommDevice]:
    """EDL 设备扫描较重（system_profiler 需数百毫秒），做 10 秒缓存。"""
    global _QC_CACHE
    now = time.time()
    if not force and now - _QC_CACHE[0] < ttl:
        return _QC_CACHE[1]
    if sys.platform == "darwin":
        devices = _qualcomm_macos()
    elif os.name != "nt":
        devices = _qualcomm_linux()
    else:
        devices = []
    _QC_CACHE = (now, devices)
    return devices


def collect(tools: ToolChain) -> Snapshot:
    adb, adb_err = adb_devices(tools)
    fb, fb_err = fastboot_devices(tools)
    qc = qualcomm_devices()
    return Snapshot(adb=adb, fastboot=fb, qualcomm=qc, adb_error=adb_err,
                    fastboot_error=fb_err, at=time.time())
