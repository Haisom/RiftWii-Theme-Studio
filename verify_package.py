# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the packaged applications without accessing the editor's saved session."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parent
DIST = ROOT/"dist"
APP = "RiftWii Theme Studio.exe"
SAMPLE = ROOT/"examples"/"Studio Aurora.rws"


def execute(exe, args, cwd, expected=0):
    # Simulate an ordinary machine with no devkit or Python on PATH.
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.pop("VIRTUAL_ENV", None)
    env["PATH"] = str(Path(os.environ["SystemRoot"])/"System32")
    started = time.monotonic()
    result = subprocess.run([exe, *args], cwd=cwd, env=env, timeout=600,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    print(exe.parent.name, args[0], result.returncode, round(time.monotonic()-started, 1), "s", flush=True)
    if result.returncode != expected:
        raise RuntimeError(f"{exe.name} returned {result.returncode}, expected {expected}.")


def check(quick, single):
    with tempfile.TemporaryDirectory(dir=ROOT/".run") as td:
        parent = Path(td)
        if quick:
            exe = DIST/"Studio"/APP
            assets = exe.parent/"_internal"/"data"
            for name in ("riftpaint.dll", "ffmpeg.exe", "studio.ico", "menu.ttf",
                         "addons/Lagoon.json", "addons/Sunrise.json", "addons/Blackberry.json"):
                assert (assets/name).read_bytes() == (ROOT/"data"/name).read_bytes()
            execute(exe, ["--self-test"], parent)
            job = parent/"agent workspace"
            execute(exe, ["--agent-workspace", SAMPLE, job], parent)
            snapshot = json.loads((job/"snapshot.json").read_bytes())
            assert len(snapshot["image_sizes"]) == 105 and snapshot["settings"]["frames"] == 12
            proposal = job/"proposal.json"
            data = json.loads(proposal.read_bytes())
            data["settings"] = {"ink": "#11AABB"}
            proposal.write_text(json.dumps(data), encoding="utf8")
            report = parent/"review"
            execute(exe, ["--check-addon", SAMPLE, proposal, report], parent)
            evidence = json.loads((report/"report.json").read_bytes())
            assert evidence["valid"] and len(evidence["changes"]) == 1
            assert "#11AABB" in evidence["changes"][0]
            assert (report/"preview.png").read_bytes().startswith(b"\x89PNG")
            data["settings"]["ink"] = "bad"
            proposal.write_text(json.dumps(data), encoding="utf8")
            rejected = parent/"invalid"
            execute(exe, ["--check-addon", SAMPLE, proposal, rejected], parent, 1)
            assert not json.loads((rejected/"report.json").read_bytes())["valid"]
        if single:
            execute(DIST/APP, ["--self-test"], parent)
    print("PASS", flush=True)


def bundle():
    assert (DIST/SAMPLE.name).read_bytes() == SAMPLE.read_bytes()
    archive = DIST/"RiftWii Theme Studio - Windows x64.zip"
    package = DIST/"Studio"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for path in package.rglob("*"):
            if path.is_file():
                z.write(path, path.relative_to(DIST).as_posix())
        z.writestr("START-HERE.txt", "Local developer build. Open Studio/RiftWii Theme Studio.exe. "
                   "Keep the _internal folder next to it. See NOTICE.md before sharing.\n")
        for name in ["TESTING.md", "README.md", "ADDONS.md", "INTEGRATIONS.md", "studio_client.py", "docs/controller.png", "docs/integrations.png", "NOTICE.md", "LICENSE", "examples/Studio Aurora.rws",
                     "docs/editor.png", "docs/design-tools.png", "docs/review.png"]:
            z.write(ROOT/name, name)
    with zipfile.ZipFile(archive, "r") as z:
        assert z.testzip() is None
        for path in package.rglob("*"):
            if path.is_file():
                assert z.read(path.relative_to(DIST).as_posix()) == path.read_bytes(), path.name
        assert z.read("examples/"+SAMPLE.name) == SAMPLE.read_bytes()
        assert z.read("studio_client.py") == (ROOT/"studio_client.py").read_bytes()
        print(len(z.infolist()), "items verified in ZIP")
    paths = [DIST/APP, DIST/"Studio"/APP, DIST/SAMPLE.name, archive]
    lines = [hashlib.sha256(item.read_bytes()).hexdigest()+"  "+item.relative_to(DIST).as_posix() for item in paths]
    (DIST/"SHA256SUMS.txt").write_text("\n".join(lines)+"\n", encoding="utf8")
    print("\n".join(lines))


if __name__ == "__main__":
    import sys
    (ROOT/".run").mkdir(exist_ok=True)
    if sys.argv[1:] == ["--bundle"]:
        bundle()
    else:
        check("--single" not in sys.argv, "--folder" not in sys.argv)
