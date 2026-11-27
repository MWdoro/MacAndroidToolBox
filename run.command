#!/bin/bash
# 双击即可启动 macAndroidToolBox（无需安装）
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
    echo "未找到 python3，请先安装：https://www.python.org/downloads/macos/"
    read -r -p "按回车键退出..."
    exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo "当前 Python 缺少 Tk 支持，请执行：brew install python-tk"
    read -r -p "按回车键退出..."
    exit 1
fi

exec python3 macAndroidToolBox.py "$@"
