# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 빌드 스펙 -- Pixel Agent Office
사용법:
    pip install -r requirements.txt
    pyinstaller pixel_agent_office.spec
결과물:
    Windows -> dist/pixel_agent_office.exe  (단일 실행 파일, 콘솔 창 없음)
    Linux   -> dist/pixel_agent_office
    macOS   -> dist/pixel_agent_office
"""

import os

SEP = ";" if os.name == "nt" else ":"

datas = [
    (os.path.join("web", "index.html"), "web"),
    (os.path.join("assets", "icon.png"), "assets"),
]
if os.name == "nt":
    datas.append((os.path.join("assets", "icon.ico"), "assets"))

icon_file = os.path.join("assets", "icon.ico") if os.name == "nt" else None

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["ai_client", "office", "agents", "ui", "custom", "settings", "sprite",
                    "gallery", "tools", "tool_agent", "local_llm"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc_data", "test"],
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
    console=False,          # 콘솔 창 없이 게임 창만 뜬다
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,
)
