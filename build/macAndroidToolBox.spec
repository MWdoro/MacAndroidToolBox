# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 macAndroidToolBox.app。

用法（在项目根目录）：
    pyinstaller --noconfirm --clean build/macAndroidToolBox.spec
"""

import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(SPECPATH, "icon.icns")
if not os.path.exists(ICON):
    ICON = os.path.join(ROOT, "assets", "icon.png")

a = Analysis(
    [os.path.join(ROOT, "macAndroidToolBox.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "assets", "icon.png"), "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "numpy", "pandas", "matplotlib", "scipy", "PIL", "pytest",
        "setuptools", "pip", "sqlite3", "unittest", "http.server",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="macAndroidToolBox",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="macAndroidToolBox",
)

app = BUNDLE(
    coll,
    name="macAndroidToolBox.app",
    icon=ICON,
    bundle_identifier="com.matb.macandroidtoolbox",
    version="1.2.2",
    info_plist={
        "CFBundleName": "macAndroidToolBox",
        "CFBundleDisplayName": "macAndroidToolBox",
        "CFBundleShortVersionString": "1.2.2",
        "CFBundleVersion": "1.2.2",
        "CFBundlePackageType": "APPL",
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.developer-tools",
        "NSHighResolutionCapable": True,
        # 让标题栏跟随系统深色外观
        "NSRequiresAquaSystemAppearance": False,
        "NSHumanReadableCopyright": "macAndroidToolBox",
    },
)
