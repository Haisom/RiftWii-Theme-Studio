# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert local user media into formats the Wii can read."""
from pathlib import Path
import io
import math
import re
import subprocess
import tempfile

from PIL import Image, ImageOps

from theme import DATA, FRAME, MIB, check_sound, png

FFMPEG = DATA / "ffmpeg.exe"
if not FFMPEG.is_file():
    # The public launcher keeps the converter in its original wheel.
    import imageio_ffmpeg
    binaries = Path(imageio_ffmpeg.__file__).parent / "binaries"
    FFMPEG = next(binaries.glob("ffmpeg-win-x86_64-*.exe"), FFMPEG)


def open_photo(path, target=(856, 480)):
    if Path(path).suffix.lower() == ".svg":
        from addons import read_small, vector
        return vector(read_small(Path(path), 2*MIB), target)
    with Image.open(path, formats=["PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF", "PSD"]) as photo:
        if photo.width*photo.height > 32_000_000:
            raise ValueError("Choose an image under 32 megapixels.")
        return ImageOps.exif_transpose(photo).convert("RGBA")


def fit(source, size, mode="Crop", x=50, y=50, zoom=100, opacity=100):
    if mode == "Stretch":
        result = source.resize(size, Image.Resampling.LANCZOS)
    elif mode == "Fit":
        result = ImageOps.pad(source, size, Image.Resampling.LANCZOS,
                              (0, 0, 0, 0), centering=(x/100, y/100))
    else:
        factor = min(source.width/size[0], source.height/size[1])*100/zoom
        width, height = (max(.01, v*factor) for v in size)
        left = max(0, source.width-width)*x/100
        top = max(0, source.height-height)*y/100
        result = source.resize(size, Image.Resampling.LANCZOS,
                               box=(left, top, min(source.width, left+width),
                                    min(source.height, top+height)))
    if opacity != 100:
        result.putalpha(result.getchannel("A").point(lambda a: round(a*opacity/100)))
    return result


def run(args, timeout=120):
    proc = subprocess.run([str(FFMPEG), "-hide_banner", "-nostdin", "-loglevel", "error",
                           "-y", "-protocol_whitelist", "file,pipe", "-threads", "2", *args],
                          capture_output=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise ValueError("Media conversion failed. Choose a local, unprotected media file.\n"+
                         proc.stderr.decode(errors="replace")[-360:])
    return proc.stdout


def audio(path, key, start=0, seconds=5, gain=100):
    # Do not truncate background music to reach the limit. Retry the whole track
    # with a lower bitrate, then offer a clear error if the track is still too long.
    music = key == "music.ogg"
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / key
        opts = ["-i", str(path), "-vn", "-map", "0:a:0", "-map_metadata", "-1",
                "-ar", "44100", "-af", f"volume={gain/100}"]
        if music:
            for rate, channels in ((160, 2), (112, 2), (80, 2), (56, 1), (40, 1)):
                run(opts + ["-ac", str(channels), "-c:a", "libvorbis", "-b:a", f"{rate}k",
                            "-fs", "6300000", str(target)])
                if target.stat().st_size < 6_000_000:
                    break
            else:
                raise ValueError("Even the lowest bitrate exceeds 6 MB. Choose a shorter track.")
        else:
            run(opts + ["-ss", str(start), "-t", str(min(5, seconds)), "-ac", "2",
                        "-c:a", "pcm_s16le", str(target)])
        raw = target.read_bytes()
        check_sound(key, raw)
        return raw


def audition(raw, path):
    path = Path(path)
    src = path.with_suffix(".source")
    src.write_bytes(raw)
    try:
        run(["-i", str(src), "-t", "30", "-ac", "2", "-ar", "44100",
             "-c:a", "pcm_s16le", str(path)])
    finally:
        src.unlink(missing_ok=True)


def loop_size(count, wide, width):
    ratio = (856 if wide else 640)/480
    width = min(width, 856 if wide else 640, math.sqrt(4*MIB*ratio/(2*count)))
    w = int(width)//4*4
    h = min(480, int(w/ratio)//4*4)
    if w < 64 or h < 48:
        raise ValueError("Choose a larger loop resolution.")
    return w, h


def frames(paths, wide, width, fps, maximum, progress=lambda *_: None):
    """Sample across an animation or a file sequence. Cap decoded work and output."""
    paths = [Path(p) for p in paths]
    if not 2 <= maximum <= 60 or not 1 <= fps <= 30:
        raise ValueError("Choose 2–60 frames and 1–30 frames per second.")
    if len(paths) == 1 and paths[0].suffix.lower() in (".mp4", ".mkv", ".mov", ".avi", ".webm"):
        with tempfile.TemporaryDirectory() as folder:
            w, h = loop_size(maximum, wide, width)
            scale = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
            run(["-i", str(paths[0]), "-an", "-vf", scale, "-frames:v", str(maximum),
                 str(Path(folder)/"frame%02d.png")])
            images = sorted(Path(folder).glob("*.png"))
            if len(images) < 2:
                raise ValueError("Choose a longer clip.")
            return [png(open_photo(path)) for path in images]
    result = []
    if len(paths) == 1:
        with Image.open(paths[0], formats=["GIF", "PNG", "WEBP"]) as animated:
            if animated.width*animated.height > 8_500_000:
                raise ValueError("Choose a smaller animation.")
            durations = []
            for i in range(min(600, 350_000_000//(animated.width*animated.height))+1):
                try:
                    animated.seek(i)
                except EOFError:
                    break
                durations.append(max(10, animated.info.get("duration", 100)))
            else:
                raise ValueError("This animation is too long. Use a shorter clip or smaller dimensions.")
            if len(durations) < 2:
                raise ValueError("Choose an animated file or select at least two still images.")
            total = sum(durations)
            count = min(maximum, max(2, round(total*fps/1000)))
            size = loop_size(count, wide, width)
            index, end = 0, durations[0]
            for i in range(count):
                while index+1 < len(durations) and i*total/count >= end:
                    index += 1
                    end += durations[index]
                animated.seek(index)
                result.append(png(fit(animated.convert("RGBA"), size)))
                progress(round((i+1)*100/count), "Resizing animation")
    else:
        count = min(maximum, len(paths))
        size = loop_size(count, wide, width)
        def order(path):
            return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", path.name)]
        paths.sort(key=order)
        for i in range(count):
            path = paths[round(i*(len(paths)-1)/(count-1))]
            result.append(png(fit(open_photo(path), size)))
            progress(round((i+1)*100/count), path.name)
    return result


def set_loop(theme, raw, fps):
    theme.assets = {k: v for k, v in theme.assets.items() if not FRAME.fullmatch(k)}
    theme.assets.update({f"backdrop_{i:02}.png": v for i, v in enumerate(raw)})
    theme.values.update(frames=len(raw), fps=fps)
