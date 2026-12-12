#!/usr/bin/env bash
# 将 macAndroidToolBox 打包为 .app（可选同时生成 .dmg）
#
#   ./build/build_app.sh          仅生成 dist/macAndroidToolBox.app
#   ./build/build_app.sh --dmg    额外生成 dist/macAndroidToolBox-<版本>.dmg
#
# 依赖：macOS + Xcode Command Line Tools（提供 sips / iconutil / codesign）

set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
VERSION="1.2.3"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "✗ 该脚本需要在 macOS 上运行（PyInstaller 不能跨平台打包 .app）。"
    exit 1
fi

echo "==> 检查 Python"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! "$PYTHON_BIN" -c "import tkinter" >/dev/null 2>&1; then
    echo "✗ $PYTHON_BIN 缺少 tkinter，请先执行：brew install python-tk"
    exit 1
fi

echo "==> 检查 PyInstaller"
if ! "$PYTHON_BIN" -c "import PyInstaller" >/dev/null 2>&1; then
    "$PYTHON_BIN" -m pip install --upgrade pyinstaller
fi

echo "==> 生成 icon.icns"
if [[ ! -f build/icon.icns || assets/icon.png -nt build/icon.icns ]]; then
    rm -rf build/icon.iconset
    mkdir -p build/icon.iconset
    while read -r size name; do
        sips -z "$size" "$size" assets/icon.png --out "build/icon.iconset/$name" >/dev/null
    done <<'SIZES'
16 icon_16x16.png
32 icon_16x16@2x.png
32 icon_32x32.png
64 icon_32x32@2x.png
128 icon_128x128.png
256 icon_128x128@2x.png
256 icon_256x256.png
512 icon_256x256@2x.png
512 icon_512x512.png
1024 icon_512x512@2x.png
SIZES
    iconutil -c icns build/icon.iconset -o build/icon.icns
fi

echo "==> PyInstaller 打包"
rm -rf dist/macAndroidToolBox.app build/work
"$PYTHON_BIN" -m PyInstaller --noconfirm --clean \
    --distpath dist --workpath build/work \
    build/macAndroidToolBox.spec

echo "==> 临时签名（ad-hoc）"
codesign --force --deep --sign - "dist/macAndroidToolBox.app" >/dev/null 2>&1 \
    && echo "    已签名" || echo "    跳过签名"

if [[ "${1:-}" == "--dmg" ]]; then
    echo "==> 生成 DMG"
    rm -f "dist/macAndroidToolBox-${VERSION}.dmg"
    hdiutil create -volname "macAndroidToolBox" \
        -srcfolder "dist/macAndroidToolBox.app" \
        -ov -format UDZO "dist/macAndroidToolBox-${VERSION}.dmg" >/dev/null
    echo "    dist/macAndroidToolBox-${VERSION}.dmg"
fi

echo
echo "✓ 完成：dist/macAndroidToolBox.app"
echo "  首次打开若被 Gatekeeper 拦截，请右键 → 打开，或执行："
echo "  xattr -dr com.apple.quarantine dist/macAndroidToolBox.app"
