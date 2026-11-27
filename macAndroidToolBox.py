#!/usr/bin/env python3
"""macAndroidToolBox —— macOS 上的 ADB / Fastboot / EDL 一体化图形工具。

用法：
    python3 macAndroidToolBox.py            启动图形界面
    python3 macAndroidToolBox.py --check    仅检测工具链与设备（命令行输出）
    python3 macAndroidToolBox.py --version  查看版本
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _cli_check() -> int:
    from matb import device, tools
    from matb.config import Config

    cfg = Config()
    chain = tools.ToolChain()
    chain.refresh(cfg.get("adb_path", ""), cfg.get("fastboot_path", ""),
                  cfg.get("edl_path", ""))
    print(f"macAndroidToolBox {_version()}")
    for name in ("adb", "fastboot", "edl"):
        tool = getattr(chain, name)
        state = tool.path if tool.ok else "未找到"
        print(f"  {name:<9} {state}")
        if tool.version:
            print(f"  {'':<9} {tool.version}")
    snap = device.collect(chain)
    print(f"\nADB 设备：{len(snap.adb)}")
    for dev in snap.adb:
        print(f"  {dev.serial}  {dev.state}  {dev.model}  Android {dev.android or '?'}")
    print(f"Fastboot 设备：{len(snap.fastboot)} {', '.join(snap.fastboot)}")
    print(f"EDL(9008)：{len(snap.qualcomm)}")
    for qc in snap.qualcomm:
        print(f"  {qc.name}  {qc.vid}:{qc.pid}")
    return 0


def _version() -> str:
    from matb.config import VERSION
    return VERSION


def main() -> int:
    args = sys.argv[1:]
    if "--version" in args or "-v" in args:
        print(_version())
        return 0
    if "--check" in args:
        return _cli_check()

    try:
        from matb.app import App
    except ImportError as exc:
        print("缺少 tkinter，请安装带 Tk 支持的 Python：\n"
              "  brew install python-tk\n"
              f"原始错误：{exc}", file=sys.stderr)
        return 1

    app = App()

    def on_error(exc_type, exc_value, exc_tb):
        import traceback
        traceback.print_exception(exc_type, exc_value, exc_tb)
        try:
            from tkinter import messagebox
            messagebox.showerror("macAndroidToolBox 出错",
                                 f"{exc_type.__name__}: {exc_value}\n\n"
                                 "详细信息已输出到终端。")
        except Exception:
            pass

    sys.excepthook = on_error
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
