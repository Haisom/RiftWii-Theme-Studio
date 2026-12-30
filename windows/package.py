# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the tracked source, native painter and first-run Windows launcher."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BINARY = "RiftWii Theme Studio.exe"
NAME = "RiftWii-Theme-Studio-0.1.0-windows-x64"
OUT = ROOT / "dist"


def package():
    os.chdir(ROOT)
    OUT.mkdir(exist_ok=True)
    if not (ROOT / "data/riftpaint.dll").is_file():
        raise FileNotFoundError("Build the painter with python engine.py first.")
    source = subprocess.check_output(["git", "ls-files", "-z"]).decode().rstrip("\0").split("\0")
    if any(Path(f).suffix.lower() in (".exe", ".dll", ".zip", ".log") for f in source):
        raise ValueError("Review tracked binary files before packaging.")
    if "windows/Launcher.cs" not in source or "studio.py" not in source:
        raise ValueError("Build from the Git checkout.")
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    parts = json.loads(Path("windows/runtime.json").read_bytes())
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        work = Path(temp)
        manifest = work / "downloads"
        manifest.write_text("".join("|".join(map(str, part)) + "\n" for part in parts), encoding="ascii")
        subprocess.run([compiler, "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
                        "/win32icon:" + str(ROOT / "data/studio.ico"), "/r:System.IO.Compression.FileSystem.dll",
                        "/resource:" + str(manifest) + ",downloads", "/out:" + str(work / BINARY),
                        ROOT / "windows/Launcher.cs"], check=True)
        entries = {f: Path(f) for f in source}
        entries.update({BINARY: work / BINARY, "data/riftpaint.dll": Path("data/riftpaint.dll")})
        target = OUT / (NAME + ".zip")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
            for name, path in entries.items():
                bundle.write(path, name)
        with zipfile.ZipFile(target) as bundle:
            if set(bundle.namelist()) != set(entries) or any(
                    bundle.read(name) != path.read_bytes() for name, path in entries.items()):
                raise ValueError("Package contents changed.")
    checksum = hashlib.sha256(target.read_bytes()).hexdigest()
    (OUT / (NAME + ".sha256")).write_text(checksum + "  " + target.name + "\n", encoding="ascii")
    print(target, len(entries), "files verified", checksum)


if __name__ == "__main__":
    package()
