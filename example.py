# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the bundled Studio Aurora project with an original looping night sky."""
from math import exp, sin, cos, tau
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw

import media
from theme import DATA, SIZES, Theme, painted, png, save_zip


def sky(phase):
    width, height = 320, 180
    image = Image.new("RGB", (width, height))
    pixel = image.load()
    for x in range(width):
        u = x/width
        # Leave the middle of the screen dark for the empty-library message.
        edge = abs(2*u-1)**1.4
        arc = .42+.12*sin(5*u+.7*sin(phase))+.05*sin(10*u+.5*cos(phase))
        rays = .85+.07*cos(232*u+phase)+.08*sin(57*u+3*sin(phase+5*u))
        for y in range(height):
            v = y/height
            delta = v-arc
            band = exp(-abs(delta)*(6 if delta < 0 else 26)) * rays
            green = band*(.22+.91*edge)
            blue = exp(-abs(delta+.18)*8)*(.18+.76*edge)
            pixel[x, y] = (int(6+v*16+blue*85), int(13+v*27+green*172+blue*24),
                           int(35+v*42+green*110+blue*125))
    draw = ImageDraw.Draw(image)
    stars = Random(918)
    for _ in range(122):
        x = stars.randrange(width)
        y = stars.randrange(92)
        brightness = int(150+65*cos(phase+stars.random()*tau))
        if abs(x-160) > 65 or y < 26:
            draw.point((x, y), (brightness, brightness+12, brightness+25))
    for layer, tone in enumerate(("#253558", "#142343", "#09152D")):
        ridge = [(0,height)]
        for x in range(width+1):
            y = 104+layer*16+12*sin(x/37+layer)+6*cos(x/11+layer)+3*cos(x/4.5)
            ridge.append((x, int(y+stars.random()*2)))
        draw.polygon(ridge+[(width,height)], fill=tone)
    return image.convert("RGBA")


def project():
    result = Theme.preset("Midnight")
    result.values.update(name="Studio Aurora", author="Theme Studio · based on Midnight by RiftWii",
                         accent="#65DFAD", accent_ink="#84FCD2", clock="#C5E7E7", cover_frames=True)
    result.assets["icon_gear.png"] = png(painted(dict(result.values, glyph="#65DFAD"), "icon_gear"))
    result.assets["click.wav"] = media.audio(DATA/"themes/kit/sounds/hover.wav", "click.wav")
    media.set_loop(result, [png(sky(i*tau/12)) for i in range(12)], 5)
    still = sky(0)
    for key in ("background", "background_wide"):
        result.assets[key+".png"] = png(media.fit(still, SIZES[key]))
    result.assets["credits.txt"] = (
        b"Original Midnight palette and kit assets by RiftWii contributors. "
        b"Studio sample art by RiftWii Theme Studio contributors. "
        b"See NOTICE.md in the Studio source for credits.\n"
    )
    return result


if __name__ == "__main__":
    sample = project()
    assert not any(sample.issues())
    save_zip(sample, Path(__file__).resolve().parent/"examples"/"Studio Aurora.rws")
