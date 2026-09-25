# -*- mode: python ; coding: utf-8 -*-
# Build with:  pyinstaller DadJokeOfTheDay.spec
#
# Replaces the four earlier spec files. Two differences that matter:
#   * icon.ico and icon.png are bundled as data, so the window and the
#     Saved-jokes dialog show the icon at runtime, not just the .exe in
#     Explorer.
#   * console=False, so no black terminal flashes behind the window.
#
# The app now uses only the standard library, so `requests` no longer needs
# to be installed for the build to succeed.

a = Analysis(
    ['dad-joke-generator.pyw'],
    pathex=[],
    binaries=[],
    datas=[('icon.ico', '.'), ('icon.png', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['requests', 'urllib3', 'certifi', 'charset_normalizer', 'idna'],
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
    name='Dad Joke of the Day',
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
    icon=['icon.ico'],
)
