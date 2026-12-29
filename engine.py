# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Windows bridge with the pinned, unmodified RiftWii sources."""
from pathlib import Path
import os
import subprocess
import sys
import io
import zipfile

ROOT = Path(__file__).resolve().parent
REF = "3d2251839b5109fc2b16b27d9f9632894f8b2ccd"
ART = "theme skinpaint storeicons inputicons inputicons_data disccase_data canvas".split()
HEADERS = "theme skinpaint storeicons inputicons artmath canvas textlines".split()
SOURCES = ["src/art/" + f + ".cpp" for f in ART] + ["src/data/textlines.cpp"]


def import_sources(repo):
    files = SOURCES + ["include/riftwii/" + f + ".hpp" for f in HEADERS]
    files += ["src/art/inputicons_data.hpp", "src/art/disccase_data.hpp", "LICENSE", "vendor-lucide/LICENSE",
              "themes/Midnight", "themes/Bookshelf", "themes/Indigo", "themes/kit/MyTheme/theme.ini",
              "themes/kit/sounds", "wii/font/menu.ttf", "wii/font/OFL.txt"]
    bundle = subprocess.check_output(["git", "-C", str(repo), "archive", "--format=zip", REF, *files])
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        for name in archive.namelist():
            if name.endswith("/"):
                continue
            dest = ROOT / "upstream" / name
            if name.startswith("themes/"):
                dest = ROOT / "data" / name
            elif name.startswith("wii/font/") or name == "vendor-lucide/LICENSE":
                dest = ROOT / "data" / ("Lucide-LICENSE" if name.endswith("LICENSE") else Path(name).name)
            elif name == "LICENSE":
                dest = ROOT / "LICENSE"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(name))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        import_sources(Path(sys.argv[1]).resolve())
    cmd = [os.environ.get("CXX", "clang++"), "-std=c++17", "-O2", "-shared", "-static",
           "-Iupstream/include", "bridge.cpp", *["upstream/" + s for s in SOURCES],
           "-o", "data/riftpaint.dll", "-s"]
    subprocess.run(cmd, cwd=ROOT, check=True)
