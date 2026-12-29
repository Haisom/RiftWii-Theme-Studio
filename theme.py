# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Theme model, loader, export checks and verified installs."""
from __future__ import annotations

import ctypes
import ftplib
import hashlib
import io
import os
import re
import shutil
import stat
import tempfile
import unicodedata
import wave
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MIB = 1024 * 1024
PACK_LIMIT = 24 * MIB
AUDIO = ("music.ogg", "click.wav", "hover.wav", "home_open.wav", "home_close.wav")
PRESETS = ("Default", "Midnight", "Indigo", "Bookshelf")
LIB = ctypes.CDLL(str(DATA / "riftpaint.dll"))
LIB.sizes.restype = LIB.parse.restype = ctypes.c_char_p
LIB.parse.argtypes = [ctypes.c_char_p]
LIB.paint.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
SIZES = {k: (int(w), int(h)) for k, w, h in
         (line.split() for line in LIB.sizes().decode().splitlines())}
BOOL = ("stripes", "gloss", "cover_frames", "shelf_grain")
FRAME = re.compile(r"backdrop_[0-5][0-9]\.png")
LIMITS = {k + ".png": 2*MIB for k in SIZES}
LIMITS.update({k: 6*MIB if k == "music.ogg" else MIB for k in AUDIO})
LIMITS.update({"theme.ini": 65536, "license": 65536, "license.txt": 65536,
               "readme.txt": 65536, "credits.txt": 65536, "notice.txt": 65536})
Image.MAX_IMAGE_PIXELS = 32_000_000


def parse(raw):
    if b"\0" in raw or len(raw) > 65536:
        raise ValueError("Use a UTF-8 theme.ini up to 64 KiB without null characters.")
    raw.decode("utf-8")
    settings, warnings = {}, []
    for line in LIB.parse(raw).decode("utf-8", "replace").strip("\n").split("\n"):
        if line.startswith("!"):
            warnings.append(line[1:])
        else:
            key, val = line.split("=", 1)
            if key in BOOL:
                val = val == "1"
            if key in ("frames", "fps"):
                val = int(val)
            if key == "corners":
                val = float(val)
            settings[key] = val
    return settings, warnings


DEFAULT = parse(b"")[0]
COLORS = tuple(k for k, v in DEFAULT.items() if str(v).startswith("#"))
SECTIONS = {"theme": ("name", "author"),
            "shape": ("corners", "gloss", "home_menu", "shelf_grain", "cover_frames"),
            "backdrop": ("stripes", "frames", "fps"), "colors": COLORS}


def ini(values):
    lines = []
    for title, keys in SECTIONS.items():
        lines.append(f"[{title}]")
        for key in keys:
            v = values[key]
            if type(v) is bool:
                v = "yes" if v else "no"
            lines.append(f"{key} = {v}")
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def painted(values, key):
    size = SIZES[key]
    buf = ctypes.create_string_buffer(size[0]*size[1]*4)
    if not LIB.paint(ini(values), key.encode(), buf, len(buf)):
        raise ValueError(f"RiftWii could not paint {key}.")
    return Image.frombytes("RGBA", size, buf.raw)


def png(image):
    buf = io.BytesIO()
    image.convert("RGBA").save(buf, "PNG", compress_level=5)
    return buf.getvalue()


def picture(raw, size=None):
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
        if size and im.size != size:
            raise ValueError(f"Expected {size[0]} × {size[1]} pixels. Got {im.width} × {im.height}.")
        if im.width > 856 or im.height > 480 or getattr(im, "is_animated", False):
            raise ValueError("Use one static PNG per image or import a loop from Motion.")
        return im.convert("RGBA")


def folder_name(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = re.sub("[^A-Za-z0-9_-]+", "-", text).strip("-_")[:52]
    if not text or text.lower() == "default" or re.fullmatch(r"(?i:con|nul|prn|aux|com\d|lpt\d)", text):
        text = "Studio-Theme"
    return text


def limit(name):
    return 2*MIB if FRAME.fullmatch(name) else LIMITS.get(name, 0)


@dataclass
class Theme:
    values: dict
    assets: dict[str, bytes]

    def copy(self):
        # Edits only replace immutable byte strings. History shares unchanged assets.
        return Theme(self.values.copy(), self.assets.copy())

    @classmethod
    def preset(cls, label="Default"):
        if label == "Default":
            return cls(dict(DEFAULT, name="My Theme"), {})
        if label not in PRESETS:
            raise ValueError("Unknown template")
        return load(DATA / "themes" / label)[0]

    def files(self):
        return {**self.assets, "theme.ini": ini(self.values)}

    def issues(self):
        errors, warnings = [], []
        for k in ("name", "author"):
            val = self.values[k]
            if len(val.encode()) > 64 or any(ord(c) < 32 for c in val):
                errors.append(f"Use up to 64 UTF-8 bytes for {k}, without control characters.")
        if not self.values["name"].strip():
            errors.append("Give the theme a name.")
        normalized, notes = parse(ini(self.values))
        errors.extend(notes)
        if normalized != self.values and not notes:
            errors.append("A setting would change when loaded by RiftWii. Check spaces and numeric values.")
        files = self.files()
        if len(files) > 192 or sum(map(len, files.values())) > PACK_LIMIT:
            errors.append("Stay within 192 files and 24 MiB for community theme packs.")
        for key, raw in files.items():
            if not limit(key) or len(raw) > limit(key) or not raw:
                errors.append(f"{key} is empty, unsupported or larger than its file limit.")
        count = self.values["frames"]
        dims = None
        for i in range(count):
            frame = self.assets.get(f"backdrop_{i:02}.png")
            if not frame:
                errors.append(f"Missing frame {i}. Replace or clear the loop.")
                break
            with Image.open(io.BytesIO(frame)) as im:
                w, h = im.size
            if w % 4 or h % 4 or not (64 <= w <= 856 and 48 <= h <= 480) or (dims and dims != (w, h)):
                errors.append("All frames need the same supported dimensions, in multiples of four.")
                break
            dims = (w, h)
        if dims and count * dims[0] * dims[1] * 2 > 4*MIB:
            errors.append("The backdrop exceeds 4 MiB. Import fewer or smaller frames.")
        if count and "background.png" not in files:
            warnings.append("Add a static background for older launchers.")
        if contrast(self.values["ink"], self.values["card"]) < 3:
            warnings.append("Text may be hard to read. Increase the contrast between Ink and Card.")
        return errors, warnings

    def verified(self):
        errors, _ = self.issues()
        if errors:
            raise ValueError("\n".join(errors))
        for k, raw in self.assets.items():
            if k.endswith(".png"):
                picture(raw, SIZES.get(k[:-4]))
            elif k in AUDIO:
                check_sound(k, raw)
        return self.files()


def contrast(a, b):
    def lum(c):
        rgb = [int(c[i:i+2], 16)/255 for i in (1, 3, 5)]
        light = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb]
        return sum(x*w for x, w in zip(light, (.2126, .7152, .0722)))
    vals = sorted((lum(a), lum(b)))
    return (vals[1]+.05)/(vals[0]+.05)


def check_sound(key, raw):
    if key == "music.ogg":
        if raw[:4] != b"OggS" or b"\x01vorbis" not in raw[:128]:
            raise ValueError("Music must be Ogg Vorbis. Convert it in Audio.")
        i = raw.index(b"\x01vorbis")+11
        if len(raw) < i+5 or raw[i] not in (1, 2) or int.from_bytes(raw[i+1:i+5], "little") not in (44100, 48000):
            raise ValueError("Use mono or stereo Vorbis at 44.1 or 48 kHz.")
    else:
        with wave.open(io.BytesIO(raw)) as wav:
            hz, count = wav.getframerate(), wav.getnframes()
            if (not 4000 <= hz <= 48000 or not 0 < count <= hz*5 or
                    wav.getsampwidth() != 2 or wav.getnchannels() not in (1, 2) or
                    len(wav.readframes(count)) != count*2*wav.getnchannels()):
                raise ValueError("Use 16-bit PCM, 4–48 kHz, up to five seconds.")


def read_pack(path):
    """Never unpack external paths. Read a single flat theme within fixed limits."""
    data, skipped = {}, []
    total = 0

    def keep(filename, length, get):
        nonlocal total
        name = filename.lower()
        cap = limit(name)
        if not cap:
            skipped.append(filename)
            return
        if name in data or length > cap or total+length > 32*MIB:
            raise ValueError(f"Duplicate or oversized file: {filename}")
        raw = get(cap+1)
        if len(raw) != length:
            raise ValueError(f"Failed to read {filename}.")
        data[name] = raw
        total += length

    if path.name.lower() == "theme.ini":
        path = path.parent
    if path.is_dir():
        for i, file in enumerate(path.iterdir()):
            if i >= 512:
                raise ValueError("Choose one theme folder with up to 512 entries.")
            if file.is_file() and not file.is_symlink() and not file.is_junction():
                def read(n):
                    with file.open("rb") as f:
                        return f.read(n)
                keep(file.name, file.stat().st_size, read)
    else:
        if path.stat().st_size > 40*MIB:
            raise ValueError("Choose a theme ZIP under 40 MiB.")
        root = None
        with zipfile.ZipFile(path) as z:
            if len(z.filelist) > 512:
                raise ValueError("Too many ZIP entries.")
            for item in z.infolist():
                parts = item.filename.rstrip("/").split("/")
                if ("\\" in item.filename or ":" in item.filename or len(parts) > 2 or
                        any(p in ("", ".", "..") for p in parts) or
                        stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1):
                    raise ValueError("Use a ZIP containing just one theme folder with plain file names.")
                if item.is_dir():
                    continue
                if root is None:
                    root = parts[:-1]
                if root != parts[:-1]:
                    raise ValueError("Choose a ZIP with one theme folder.")
                def read(n):
                    with z.open(item) as f:
                        return f.read(n)
                keep(parts[-1], item.file_size, read)
    if "theme.ini" not in data:
        raise ValueError("The selected theme needs theme.ini.")
    return data, skipped


def load(path):
    files, skipped = read_pack(Path(path))
    values, notes = parse(files.pop("theme.ini"))
    if not values["name"]:
        values["name"] = "My Theme"
    if skipped:
        notes.append("Left out unrelated files: " + ", ".join(skipped[:5]))
    for name, raw in list(files.items()):
        if name.endswith(".png"):
            picture(raw, SIZES.get(name[:-4]))
            if FRAME.fullmatch(name) and int(name[9:11]) >= values["frames"]:
                del files[name]
        elif name in AUDIO:
            check_sound(name, raw)
    return Theme(values, files), notes


def save_zip(theme, dest, project=False):
    files = theme.files() if project else theme.verified()
    root = folder_name(theme.values["name"])
    dest = Path(dest)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for name, raw in files.items():
                archive.writestr(root+"/"+name, raw)
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip():
                raise OSError("Could not verify the saved archive.")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def install(theme, root, sd=False):
    files = theme.verified()
    root = Path(root).resolve(strict=True)
    if sd:
        for part in ("riftwii", "themes"):
            child = root / part
            child.mkdir(exist_ok=True)
            if child.is_symlink() or child.is_junction() or child.resolve().parent != root:
                raise ValueError("Use a real SD folder without shortcuts.")
            root = child
    name = folder_name(theme.values["name"])
    if shutil.disk_usage(root).free < sum(map(len, files.values())) + len(files)*65536:
        raise OSError("There is not enough free space to install this theme.")
    with tempfile.TemporaryDirectory(prefix=".studio-", dir=root) as temp:
        path = Path(temp)
        for k, raw in files.items():
            (path/k).write_bytes(raw)
            if (path/k).read_bytes() != raw:
                raise OSError("Readback failed for "+k)
        if (root/name).exists():
            raise FileExistsError("That theme already exists. Change its name to keep both copies.")
        path.rename(root/name)
    return root/name


def upload(theme, host, port, user, password, progress=lambda *_: None):
    """Install a fresh folder. A theme is only discoverable once its INI exists."""
    files = theme.verified()
    if not host or "/" in host or not user or not password:
        raise ValueError("Enter the Wii address and an FTP account allowed to write to SD.")
    name = folder_name(theme.values["name"])
    ftp = ftplib.FTP(timeout=30)
    try:
        ftp.connect(host, port)
        ftp.login(user, password)
        ftp.cwd("/sd")
        for part in ("riftwii", "themes"):
            if not any(item.lower() == part for item, _ in ftp.mlsd()):
                ftp.mkd(part)
            ftp.cwd(part)
        if any(item.lower() == name.lower() for item, _ in ftp.mlsd()):
            raise FileExistsError("That theme folder already exists on the Wii. Choose another name.")
        ftp.mkd(name)
        ftp.cwd(name)
        if list(ftp.mlsd()):
            raise FileExistsError("The target folder is not empty. Please choose another name.")
        total = sum(map(len, files.values()))*2
        sent = 0
        for filename, raw in files.items():
            def tick(block):
                nonlocal sent
                sent += len(block)
                progress(int(100*sent/total), filename)
            ftp.storbinary("STOR "+filename, io.BytesIO(raw), 32768, callback=tick)
            result = hashlib.sha256()
            size = 0

            def verify(block):
                nonlocal size
                size += len(block)
                if size > len(raw):
                    raise OSError("Unexpected data reading "+filename)
                result.update(block)
                tick(block)
            ftp.retrbinary("RETR "+filename, verify, 32768)
            if size != len(raw) or result.digest() != hashlib.sha256(raw).digest():
                raise OSError("The file returned by the Wii differs: "+filename)
        return "/sd/riftwii/themes/" + name
    finally:
        ftp.close()
