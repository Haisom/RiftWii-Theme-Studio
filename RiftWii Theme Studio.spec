# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# One analysis feeds both distributions. Keep Qt files separate in the
# quick-start build so they don't need extraction every time it opens.
a = Analysis(
    ["studio.py"], pathex=[], binaries=[], datas=[("data", "data")],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "tkinter", "imageio_ffmpeg"],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
settings = dict(name="RiftWii Theme Studio", debug=False, bootloader_ignore_signals=False,
                strip=False, upx=False, console=False, icon=["data/studio.ico"])
quick = EXE(pyz, a.scripts, [], exclude_binaries=True, **settings)
app = COLLECT(quick, a.binaries, a.datas, strip=False, upx=False, name="Studio")
portable = EXE(pyz, a.scripts, a.binaries, a.datas, [], **settings)
