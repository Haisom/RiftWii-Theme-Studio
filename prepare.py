# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare artwork, converter and notices before packaging."""
import sys
from pathlib import Path
import shutil
import filecmp
import importlib.metadata as metadata
import imageio_ffmpeg
from PIL import Image
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).resolve().parent
folder = root/"data"
canvas = QImage(256, 256, QImage.Format_RGBA8888)
canvas.fill(0)
painter = QPainter(canvas)
QSvgRenderer(str(folder/"studio.svg")).render(painter)
painter.end()
icon = Image.frombytes("RGBA", (256, 256), bytes(canvas.constBits()))
icon.save(folder/"studio.ico", sizes=[(v,v) for v in (16,24,32,48,64,128,256)])
converter = Path(imageio_ffmpeg.get_ffmpeg_exe())
target = folder/"ffmpeg.exe"
if not target.exists() or not filecmp.cmp(converter, target, shallow=False):
    shutil.copy2(converter, target)
notices = folder/"licenses"
notices.mkdir(exist_ok=True)
for name in ("Pillow", "PySide6-Essentials", "shiboken6", "imageio-ffmpeg", "PyInstaller"):
    package = metadata.distribution(name)
    for file in package.files or []:
        if "license" in file.name.lower() or "copying" in file.name.lower():
            if str(file).endswith((".txt", ".md", "LICENSE", "COPYING")):
                shutil.copyfile(file.locate(), notices/(name+"-"+file.name))
for name in ("LICENSE", "NOTICE.md", "README.md", "ADDONS.md", "INTEGRATIONS.md"):
    if (root/name).exists():
        shutil.copyfile(root/name, notices/name)
shutil.copy2(Path(sys.base_prefix)/"LICENSE.txt", notices/"Python-LICENSE.txt")
print("Prepared", converter.name, len(list(notices.iterdir())), "license files")
