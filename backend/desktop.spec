# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 桌面版打包配置（onedir，Windows）。

用法：先运行 build_desktop.py 完成前端构建与资源准备，
再执行  .venv/Scripts/pyinstaller desktop.spec --noconfirm
产物：dist/极客矩阵/极客矩阵.exe（整目录拷贝即可分发）
"""

import os
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

datas = []
binaries = []
hiddenimports = []

# 重型依赖：完整收集（模型数据/二进制/动态库）
for pkg in (
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "rapidocr",
    "onnxruntime",
    "jieba",
    "imageio_ffmpeg",
    "pywebview",
    "pydantic",
    "pydantic_core",
    "sqlalchemy",
    "aiosqlite",
    "greenlet",
    "uvicorn",
):
    attrs = collect_all(pkg)
    datas += attrs[0]
    binaries += attrs[1]
    hiddenimports += attrs[2]

# uvicorn 关键子模块（运行时动态导入）
hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("app")

# 前端构建产物（build_desktop.py 已复制到 backend/frontend_dist）
if os.path.isdir("frontend_dist"):
    datas += [("frontend_dist", "frontend_dist")]

a = Analysis(
    ["desktop_app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "torch", "PyQt5", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="极客矩阵",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon="desktop-icon.ico" if os.path.exists("desktop-icon.ico") else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="极客矩阵",
)
