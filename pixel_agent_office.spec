# -*- mode: python ; coding: utf-8 -*-
"""Pixel Agent Office — Windows onefile EXE (PyInstaller)."""
import os
from PyInstaller.utils.hooks import collect_submodules

hidden = [
    "server", "ai_config", "prompts", "tools_extra", "external_assets", "assets",
] + collect_submodules("core")

datas = [
    ("web", "web"),
    ("data/layout.json", "data"),
    ("data/character_profiles.json", "data"),
    ("data/layouts", "data/layouts"),
]

a = Analysis(
    ["exe_main.py"],
    pathex=[os.path.abspath(".")],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pygame", "matplotlib", "numpy", "pandas", "PyQt5", "PySide6", "tkinter.test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="pixel_agent_office",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
