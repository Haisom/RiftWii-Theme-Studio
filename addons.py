# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Versioned, data-only theme add-ons and local agent exchange folders.

Importing a pack cannot launch programs, read arbitrary paths or install a
theme. Tools supply a proposal and the editor owns the final Apply action.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import zipfile

from PIL import Image
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from theme import AUDIO, COLORS, DEFAULT, FRAME, MIB, PACK_LIMIT, SIZES, limit, load
from scene import Scene

FORMAT = "riftwii-studio/1"
MANIFEST_LIMIT = 65536
KEYS = {"format", "name", "author", "description", "base", "settings", "files", "remove"}
ALL_FILES = set(AUDIO) | {k+".png" for k in SIZES} | {f"backdrop_{i:02}.png" for i in range(60)}


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode("utf8")


def fingerprint(theme):
    digest = hashlib.sha256()
    for key, data in sorted(theme.files().items()):
        digest.update(key.encode("ascii")+b"\0"+hashlib.sha256(data).digest())
    return digest.hexdigest()


def unique(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f"Repeated add-on field: {key}")
        obj[key] = val
    return obj


def read_small(path, cap):
    if path.is_symlink() or path.is_junction() or not path.is_file():
        raise ValueError(f"Choose a regular local file for {path.name}.")
    with path.open("rb") as stream:
        raw = stream.read(cap+1)
    if not raw or len(raw) > cap:
        raise ValueError(f"{path.name} is empty or exceeds its size limit.")
    return raw


def manifest(data):
    if len(data) > MANIFEST_LIMIT:
        raise ValueError("The add-on description exceeds 64 KiB.")
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict) or obj.get("format") != FORMAT or obj.keys()-KEYS:
        raise ValueError("Use the RiftWii Studio v1 format and its documented fields.")
    for key in ("name", "author", "description", "base"):
        text = obj.get(key, "")
        if type(text) is not str or len(text.encode()) > (480 if key == "description" else 80):
            raise ValueError(f"Invalid {key} in the add-on.")
    if not obj.get("name", "").strip():
        raise ValueError("Name the add-on.")
    settings = obj.setdefault("settings", {})
    if type(settings) is not dict or settings.keys()-DEFAULT.keys():
        raise ValueError("Unknown theme setting in this add-on.")
    for k, value in settings.items():
        if k == "corners":
            if type(value) not in (int, float) or not 0 <= value <= 2 or not math.isfinite(value):
                raise ValueError("Use corner roundness from 0 to 2.")
            settings[k] = float(value)
        elif type(value) is not type(DEFAULT[k]):
            raise ValueError(f"Check the value type for {k}.")
        if k in COLORS:
            if not re.fullmatch(r"#[\da-fA-F]{6}([\da-fA-F]{2})?", value, re.ASCII):
                raise ValueError(f"{k} needs a hex color, optionally with alpha.")
            settings[k] = value.upper()[:7] if value[7:].upper() == "FF" else value.upper()
        elif isinstance(value, str):
            if len(value.encode()) > 64 or not value.isprintable():
                raise ValueError(f"Check the length and characters in {k}.")
        if k == "frames" and value not in (0, *range(2, 61)):
            raise ValueError("Use zero or 2–60 frames.")
        if k == "fps" and not 1 <= value <= 30:
            raise ValueError("Use 1–30 frames per second.")
    for key in ("files", "remove"):
        names = obj.setdefault(key, [])
        if (not isinstance(names, list) or len(names) > len(ALL_FILES)
                or any(type(n) is not str or n not in ALL_FILES for n in names)
                or len(names) != len(set(names))):
            raise ValueError("Only unique RiftWii asset names are allowed.")
    if set(obj["files"]) & set(obj["remove"]):
        raise ValueError("An asset cannot be removed and replaced together.")
    return obj


def read_addon(path):
    path = Path(path)
    blobs = {}
    total = 0
    if path.suffix.lower() == ".rwaddon":
        if path.stat().st_size > PACK_LIMIT+MIB:
            raise ValueError("Add-on archives are limited to 25 MiB.")
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            if len(entries) > 193 or any(e.flag_bits & 1 for e in entries):
                raise ValueError("Use a small, unencrypted pack.")
            if not any(e.filename == "addon.json" for e in entries):
                raise ValueError("Missing addon.json.")
            with z.open("addon.json") as stream:
                obj = manifest(stream.read(MANIFEST_LIMIT+1))
            expected = {"addon.json"} | {"assets/"+n for n in obj["files"]}
            if len(entries) != len(expected) or set(z.namelist()) != expected:
                raise ValueError("The add-on and its asset list must match exactly.")
            for k in obj["files"]:
                with z.open("assets/"+k) as stream:
                    blobs[k] = stream.read(limit(k)+1)
                total += len(blobs[k])
                if len(blobs[k]) > limit(k) or total > PACK_LIMIT:
                    raise ValueError("The add-on exceeds the Wii file limits.")
    else:
        obj = manifest(read_small(path, MANIFEST_LIMIT))
        base = path.resolve().parent
        folder = base/"assets"
        if obj["files"] and (folder.is_symlink() or folder.is_junction() or folder.resolve().parent != base):
            raise ValueError("Use a local assets folder beside the proposal.")
        for k in obj["files"]:
            blobs[k] = read_small(folder/k, limit(k))
            total += len(blobs[k])
            if total > PACK_LIMIT:
                raise ValueError("The add-on exceeds 24 MiB.")
    return obj, blobs


def propose(current, path):
    obj, files = read_addon(path)
    if obj.get("base") and fingerprint(current) != obj["base"]:
        raise ValueError("This project changed after the handoff. Export a fresh workspace and review a new proposal.")
    candidate = current.copy()
    candidate.values.update(obj["settings"])
    for k in obj["remove"]:
        candidate.assets.pop(k, None)
    candidate.assets.update(files)
    for k in candidate.assets:
        if FRAME.fullmatch(k) and int(k[9:11]) >= candidate.values["frames"]:
            raise ValueError("Remove old frames outside the new loop before applying.")
    candidate.verified()
    return obj, candidate, differences(current, candidate)


def differences(current, candidate):
    changes = [f"{k}   {v}  →  {candidate.values[k]}" for k, v in current.values.items()
               if v != candidate.values[k]]
    for key in sorted(set(candidate.assets) | set(current.assets)):
        if candidate.assets.get(key) != current.assets.get(key):
            action = "Remove" if key not in candidate.assets else "Replace" if key in current.assets else "Add"
            changes.append(action+"   "+key)
    return changes


def publish(theme, file, palette=False):
    theme.verified()
    file = Path(file)
    obj = {"format": FORMAT, "name": theme.values["name"]+(" colors" if palette else " style"),
           "author": theme.values["author"],
           "settings": {k: v for k, v in theme.values.items()
                        if (k in COLORS if palette else k not in ("name", "author"))},
           "files": [] if palette else sorted(k for k in theme.assets if k in ALL_FILES)}
    if not palette:
        obj["remove"] = sorted(ALL_FILES-set(obj["files"]))
    desc = encode(obj)
    manifest(desc)
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        out = Path(tmp.name)
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("addon.json", desc)
            for k in obj["files"]:
                z.writestr("assets/"+k, theme.assets[k])
        with zipfile.ZipFile(out) as z:
            if z.testzip():
                raise OSError("Could not verify the add-on.")
        os.replace(out, file)
    finally:
        out.unlink(missing_ok=True)


AGENT_GUIDE = """# Design handoff

Read snapshot.json for the current theme values, available PNG sizes and file names.
Use the preview PNG as a visual reference. Leave the original snapshot untouched.
Edit proposal.json in this folder. Preserve format and base. Put only desired theme
key changes in settings. Use JSON booleans and numbers, and #RRGGBB or #RRGGBBAA
for colors. Place changed assets under assets using exact slot names and dimensions,
then list their bare file names in files. Unlisted files are ignored. List any
overrides to restore to defaults in remove. Never include paths, code or credentials.
Respect the creators' rights. Only use artwork and audio you may work with.

The user reviews the proposal via Add-ons in Studio and can undo it as a single change.
Do not install, transmit, publish or execute anything as part of a proposal.
"""


def workspace(theme, folder, scene="Covers", wide=True):
    theme.verified()
    folder = Path(folder)
    folder.mkdir(exist_ok=False)
    (folder/"assets").mkdir()
    snapshot = {"settings": theme.values, "image_sizes": SIZES, "audio": AUDIO,
                "overrides": sorted(k for k in theme.assets if k in ALL_FILES),
                "loop_bytes_limit": 4*MIB, "frames_limit": 60, "fps_limit": 30}
    proposal = {"format": FORMAT, "base": fingerprint(theme), "name": "Design proposal",
                "settings": {}, "files": [], "remove": []}
    (folder/"snapshot.json").write_bytes(encode(snapshot))
    (folder/"proposal.json").write_bytes(encode(proposal))
    (folder/"AGENTS.md").write_text(AGENT_GUIDE, encoding="utf8")
    Scene(theme).render(scene, wide).save(folder/"preview.png")
    return folder


def from_qimage(image):
    if image.isNull() or image.width()*image.height() > 32_000_000:
        raise ValueError("Use a smaller image, up to 32 megapixels.")
    rgba = image.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes("RGBA", (rgba.width(), rgba.height()), bytes(rgba.constBits()))


def vector(raw, size):
    # Restrict pasted artwork to a self-contained, static drawing.
    if len(raw) > 2*MIB or b"\0" in raw or re.search(
            rb"<!doctype|<!entity|<\s*(?:script|animate\w*|foreignObject|image|style)\b|@import|href\s*=\s*['\"](?!#)|url\(\s*[^#]",
            raw, re.I):
        raise ValueError("Use a static, self-contained SVG with outlined text, or export a PNG.")
    renderer = QSvgRenderer(QByteArray(raw))
    if not renderer.isValid() or renderer.animated():
        raise ValueError("This design needs to be exported as PNG.")
    bounds = renderer.viewBoxF()
    if bounds.isEmpty() or not all(math.isfinite(x) and 0 < x <= 1_000_000 for x in (bounds.width(), bounds.height())):
        raise ValueError("Export the selection with a valid viewBox.")
    factor = min(2400/max(bounds.width(), bounds.height()),
                 max(2*size[0]/bounds.width(), 2*size[1]/bounds.height()))
    result = QImage(max(1, round(bounds.width()*factor)), max(1, round(bounds.height()*factor)),
                    QImage.Format_RGBA8888)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    renderer.render(painter)
    painter.end()
    return from_qimage(result)



def command(args):
    """Headless handoff. No changes to the source project or external devices."""
    check = args[0] == "--check-addon"
    if len(args) != (4 if check else 3):
        return 2
    folder = Path(args[-1])
    try:
        obj, notes = load(args[1])
        if notes:
            raise ValueError("Resolve the theme import notes before handing off.")
        if not check:
            workspace(obj, folder)
            return 0
        folder.mkdir(exist_ok=False)
    except Exception:
        return 2
    try:
        info, candidate, changes = propose(obj, args[2])
        Scene(candidate).render("Covers", True).save(folder/"preview.png")
        result = {"valid": True, "name": info["name"], "changes": changes,
                  "warnings": candidate.issues()[1]}
    except Exception as error:
        result = {"valid": False, "error": str(error)[:500]}
    (folder/"report.json").write_bytes(encode(result))
    return 0 if result["valid"] else 1
