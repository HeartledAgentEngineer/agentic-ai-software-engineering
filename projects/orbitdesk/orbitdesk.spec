# -*- mode: python ; coding: utf-8 -*-
# PyInstaller Build-Rezept für OrbitDesk (Standalone Windows EXE)
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

# Basisverzeichnis
src_dir = os.path.join(SPECPATH, 'src')
sys.path.insert(0, src_dir)

a = Analysis(
    ['src/orbitdesk/orbitdesk_starter.py'],
    pathex=[src_dir],
    binaries=[],
    datas=[(os.path.join(src_dir, 'orbitdesk', 'vendor'), os.path.join('orbitdesk', 'vendor')),
           (os.path.join(src_dir, 'orbitdesk', 'prompts'), os.path.join('orbitdesk', 'prompts'))],
    hiddenimports=[
        *collect_submodules('orbitdesk'),      # viele Module werden erst beim Gebrauch geladen
        'pystray',
        'PIL',
        'PIL.Image',
        'PIL.ImageDraw',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pandas', 'scipy', 'sympy', 'sklearn', 'tensorflow', 'torch',
        'matplotlib', 'cv2', 'flask', 'django', 'fastapi',
        'pytest', 'unittest',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='orbitdesk',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,   # Windows GUI Application (kein störendes Terminalfenster)
    disable_windowed_traceback=False,
    icon=os.path.join(src_dir, 'orbitdesk', 'vendor', 'orbitdesk.ico'),
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
