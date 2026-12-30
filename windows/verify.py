# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the public Windows preview in a fresh folder with no developer tools."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from package import NAME, OUT, BINARY, ROOT


def verify(folder):
    zip_path = OUT / (NAME + ".zip")
    expected = (OUT / (NAME + ".sha256")).read_text().split()[0]
    assert hashlib.sha256(zip_path.read_bytes()).hexdigest() == expected
    with zipfile.ZipFile(zip_path) as archive:
        assert archive.testzip() is None
        archive.extractall(folder)

    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
        env.pop(key, None)
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")

    def run(*args, expected_code=0):
        result = subprocess.run([folder / BINARY, *args], cwd=folder.parent, env=env,
                                creationflags=subprocess.CREATE_NO_WINDOW, timeout=650)
        if result.returncode != expected_code:
            raise RuntimeError(f"{args[0]} returned {result.returncode} instead of {expected_code}")
        print("Passed", args[0], "exit", result.returncode, flush=True)

    run("--self-test")
    sample = folder / "examples" / "Studio Aurora.rws"
    work = folder / "agent workspace"
    run("--agent-workspace", sample, work)
    snapshot = json.loads((work / "snapshot.json").read_bytes())
    assert len(snapshot["image_sizes"]) == 105 and snapshot["settings"]["frames"] == 12
    proposal = work / "proposal.json"
    for ink, code in (("#11AABB", 0), ("bad", 1)):
        data = json.loads(proposal.read_bytes())
        data["settings"]["ink"] = ink
        proposal.write_text(json.dumps(data), encoding="utf8")
        report = folder / ("review " + str(code))
        run("--check-addon", sample, proposal, report, expected_code=code)
        result = json.loads((report / "report.json").read_bytes())
        assert result["valid"] == (code == 0)
        if not code:
            assert ink in result["changes"][0] and (report / "preview.png").is_file()
    print("Public ZIP verified", expected, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so all checks are active.")
    (ROOT / ".run").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".run", prefix="Windows test ") as tmp:
        verify(Path(tmp))
