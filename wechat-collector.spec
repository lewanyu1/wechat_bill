# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'loguru',
        'pydantic_settings',
        'httpx',
        'watchdog',
        'pystray',
        'PIL',
        'Crypto',
        'fastapi',
        'uvicorn',
        'sqlite3',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='wechat-collector',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

if sys.platform == 'darwin':
    app = BUNDLE(
        exe,
        name='wechat-collector.app',
        icon=None,
        bundle_identifier='com.rulerwxe.wechat-collector',
        info_plist={
            'NSHighResolutionCapable': 'True',
            'LSUIElement': 'True',
        },
    )
