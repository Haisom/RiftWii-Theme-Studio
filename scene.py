# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Illustrative menu scenes using the actual RiftWii painters and guide coordinates."""
import functools
import math
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

from theme import DATA, SIZES, painted, picture

SCENES = ("Covers", "Channels", "Bookshelf", "Game details", "Settings", "Dialog", "HOME Menu", "Rift Store")
TITLES = ("SOLSTICE", "SKYBOUND", "BLOOM", "SUNDIVE", "GLACIER", "DUSK", "ISLANDS", "ORBIT", "CANYON",
          "FABLE", "AIRWAVE", "ECLIPSE", "WILDS", "RELAY", "DRIFT", "TEMPEST")
PALETTES = (
    ("28285C", "EF6688", "FFCF77", "463670", "291B47"),
    ("273993", "49BEF3", "FAFABC", "0D68AC", "123570"),
    ("A93061", "FF9C93", "FFEBE0", "B23560", "551533"),
    ("963522", "FFB344", "FFF290", "E84816", "66132E"),
    ("0F6373", "3AE9DE", "F8FEFB", "077D8F", "123252"),
    ("4C2991", "8265FB", "FF8AB2", "52269C", "21114B"),
    ("056953", "96E68C", "F5FFB6", "146E52", "063B3D"),
)


@functools.lru_cache(maxsize=42)
def font(size):
    return ImageFont.truetype(str(DATA / "menu.ttf"), size)


@functools.lru_cache(maxsize=48)
def art(index):
    """Original sample box art. Never part of the theme export."""
    a, b, sun, ridge, base = ["#"+s for s in PALETTES[index % len(PALETTES)]]
    image = ImageOps.colorize(Image.linear_gradient("L").resize((240, 336)), a, b, whitepoint=165)
    draw = ImageDraw.Draw(image)
    for i in range(34):
        x = (i*109+index*37) % 240
        y = (i*i*5+index*29) % 154
        draw.ellipse((x, y, x+i%3, y+i%3), fill=sun)
    cx = 128+int(49*math.sin(index*4))
    cy = 144+int(22*math.cos(index))
    radius = 66 if index % 3 else 48
    draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=sun)
    if index % 3 == 2:
        draw.ellipse((cx-radius+23, cy-radius-15, cx+radius+23, cy+radius-15), fill=a)
    if index % 3 == 0:
        draw.arc((cx-101, cy-20, cx+101, cy+20), 340, 176, fill="white", width=5)
    for i, color in enumerate((ridge, base)):
        pts = [(x, 204+i*44+int(32*math.sin((x+i*91+index*32)*.033)+16*math.sin(x*.093+index)))
               for x in range(0, 250, 9)]
        draw.polygon(pts+[(240, 336), (0, 336)], fill=color)
    draw.text((120, 53), TITLES[index%len(TITLES)], fill="white", font=font(32), anchor="mm", stroke_width=1)
    draw.text((120, 295), "S T U D I O    /    %02d" % (index+1), font=font(13), anchor="mm", fill=sun)
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 239, 335), radius=14, fill=255)
    image.putalpha(mask)
    return image


def nine(img, w, h):
    border = min(21, w//2-1, h//2-1)
    result = Image.new("RGBA", (w, h))
    xs, ys = (0, border, w-border, w), (0, border, h-border, h)
    sx, sy = (0, border, img.width-border, img.width), (0, border, img.height-border, img.height)
    for row in range(3):
        for col in range(3):
            area = (sx[col], sy[row], sx[col+1], sy[row+1])
            part = img.crop(area).resize((xs[col+1]-xs[col], ys[row+1]-ys[row]), Image.Resampling.BILINEAR)
            result.paste(part, (xs[col], ys[row]))
    return result


class Scene:
    def __init__(self, theme):
        self.theme = theme
        self.v = theme.values
        self.cache = {}
        self.hits = []

    def image(self, key):
        if key not in self.cache:
            raw = self.theme.assets.get(key+".png")
            self.cache[key] = picture(raw) if raw else painted(self.v, key)
        return self.cache[key]

    def hit(self, box, key):
        self.hits.append((box, key))

    def place(self, key, x, y, w=None, h=None):
        pic = self.image(key)
        if w and h and pic.size != (w, h):
            if key.startswith("tile9"):
                pic = nine(pic, w, h)
            else:
                pic = pic.resize((w, h), Image.Resampling.LANCZOS)
        self.out.alpha_composite(pic, (x, y))
        self.hit((x, y, x+pic.width, y+pic.height), key+".png")

    def text(self, x, y, s, size=17, key="ink", anchor="mm"):
        draw = ImageDraw.Draw(self.out)
        color = self.v[key] if key in self.v else key
        draw.text((x, y), s, font=font(size), fill=color, anchor=anchor)
        if key in self.v:
            self.hit(draw.textbbox((x, y), s, font=font(size), anchor=anchor), key)

    def panel(self, x, y, w, h, key):
        self.out.alpha_composite(Image.new("RGBA", (w, h), self.v[key]), (x, y))
        self.hit((x, y, x+w, y+h), key)

    def wall(self, scene, frame):
        w, a = self.w, self.a
        if self.v["frames"] and f"backdrop_{frame:02}.png" in self.theme.assets:
            img = self.image(f"backdrop_{frame:02}")
            self.out.alpha_composite(ImageOps.fit(img, self.out.size))
            self.hit((0, 0, w, 480), "motion")
            return
        suffix = {"Channels": "_channels", "Bookshelf": "_shelf", "Covers": "", "HOME Menu": ""}
        specific = "background"+suffix.get(scene, "_plain")
        keys = [specific, "background"]
        choices = [k+tail for k in keys for tail in (("_wide", "") if a else ("",))]
        self.extended(next((k for k in choices if k+".png" in self.theme.assets), choices[0]), 0)

    def extended(self, key, y):
        img = self.image(key)
        gap = (self.w-img.width)//2
        self.out.alpha_composite(img, (gap, y))
        if gap:
            mirror = ImageOps.mirror(img)
            self.out.alpha_composite(mirror.crop((640-gap, 0, 640, img.height)), (0, y))
            self.out.alpha_composite(mirror.crop((0, 0, gap, img.height)), (gap+640, y))
        self.hit((0, y, self.w, y+img.height), key+".png")

    def circle(self, x, y, glyph, small=False):
        r = 23 if small else 40
        self.place("round_button", x-r, y-r, r*2, r*2)
        size = 18 if small else 28
        self.place(glyph, x-size//2, y-size//2, size, size)

    def home(self, scene):
        mid = self.w//2
        if scene == "Channels":
            cols = 5 if self.a else 4
            for i in range(cols*3):
                x = mid-cols*64+(i%cols)*128
                y = 28+(i//cols)*96
                key = "tile_empty" if i >= cols*3-2 else "tile_over" if i == 2 else "tile"
                self.place(key, x-5, y, 138, 99)
                if i == 0:
                    self.place("disc_channel", x+32, y+16)
                elif key != "tile_empty":
                    self.out.alpha_composite(art(i).resize((46, 64)), (x+41, y+17))
            layout = "layout_channels"
        elif scene == "Bookshelf":
            for i in range(2):
                for x in range(0, self.w, 256):
                    self.place("shelf", x, 129+i*135)
                for j in range(-3-self.a//100, 4+self.a//100):
                    x = mid+j*72-33
                    self.out.alpha_composite(art(7*i+j+4).resize((66, 93)), (x, 48+i*135))
            self.text(mid, 317, "Bloom", 20)
            layout = "layout_shelf"
        else:
            cols = 8 if self.a else 6
            cw, ch = (83, 116) if self.a else (72, 101)
            step = cw+8
            for i in range(cols*2):
                x = mid-cols*step//2+(i%cols)*step+4
                y = (154 if self.a else 152)+(i//cols)*(132 if self.a else 111)-ch
                lit = i == 3
                frame = "cover_tile_over" if lit else "cover_tile"
                if lit or self.v["cover_frames"]:
                    self.place(frame, x-8, y-10, cw+16, ch+20)
                if i == 0:
                    self.place("disc_case", x, y, cw, ch)
                else:
                    self.out.alpha_composite(art(i-1).resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
                    self.hit((x, y, x+cw, y+ch), frame+".png")
                    self.panel(x+cw-27, y+ch-23, 22, 15, "badge")
                    self.text(x+cw-16, y+ch-16, "SD", 10)
            self.text(mid, 305 if self.a else 281, "Bloom", 20)
            self.text(mid, 333 if self.a else 326, "All games  ·  SD card", 15, "accent_ink")
            layout = "layout_covers"
        self.place("arrow_right", self.w-67, 141)
        wide = self.a and ("bar_wide.png" in self.theme.assets or "bar.png" not in self.theme.assets)
        self.extended("bar_wide" if wide else "bar", 346)
        self.out.paste(self.out.crop((0, 460, self.w, 470)).transpose(Image.Transpose.FLIP_TOP_BOTTOM), (0, 470))
        self.circle(72, 414, "icon_drives")
        self.circle(139, 414, layout, True)
        self.circle(self.w-181, 414, "icon_store", True)
        self.circle(self.w-137, 414, "icon_search", True)
        self.circle(self.w-72, 414, "icon_gear")
        self.text(mid, 371, "3:53", 39, "clock")
        self.text(mid+70, 363, "PM", 15, "clock")
        self.text(mid, 420, "Sat 12/5", 22)
        self.text(mid, 447, "16 games", 14, "ink_soft")
        self.text(self.w-80, 366, "Page 1 of 2", 13, "ink_dim")

    def heading(self, title):
        self.panel(0, 0, self.w, 68, "bar")
        self.panel(0, 67, self.w, 3, "accent")
        self.text(40, 44, title, 27, anchor="lm")
        self.circle(self.w-58, 44, "icon_search", True)
        self.panel(0, 410, self.w, 70, "bar")
        self.panel(0, 409, self.w, 3, "accent")
        for i, label in enumerate(("Open", "Search", "Back")):
            x = self.w-330+i*110
            self.place("prompt_button", x, 425)
            self.text(x+12, 437, "A1B"[i], 12, "text_on_accent")
            self.text(x+30, 437, label, 16, "ink_soft", "lm")

    def settings(self):
        self.heading("Settings")
        a = self.a
        rows = ("Picture", "Games", "Controllers", "Home", "Menu", "Online", "Drives", "Help", "Exit RiftWii")
        icons = "picture play controllers home sound online drives help exit".split()
        for i, label in enumerate(rows):
            y = 81+i*34+(9 if i == 8 else 0)
            self.place("tile9" if i else "tile9_over", 34+a, y, 181, 43)
            self.place("icon_"+icons[i], 53+a, y+9, 23, 23)
            self.text(88+a, y+20, label, 17, anchor="lm")
        for i, (label, val) in enumerate((("Picture width", "704 pixels"), ("Deflicker", "Game’s own"),
                                          ("Black borders", "Keep"), ("Video mode", "Game’s own"))):
            y = 80+i*58
            self.place("tile9", 221+a, y, 344, 66)
            self.text(240+a, y+23, label, 16, anchor="lm")
            self.text(240+a, y+42, val, 15, "ink_soft" if i else "accent_ink", "lm")
            self.place("step_back", 486+a, y+16, 34, 34)
            self.place("step_forward", 514+a, y+16, 34, 34)
        self.panel(580+a, 120, 6, 165, "scroll_track")
        self.panel(580+a, 120, 6, 70, "scroll_thumb")
        self.place("scroll_down", 561+a, 273)
        self.place("icon_info", 230+a, 323)
        self.text(263+a, 336, "Change how games look on your TV.", 14, "ink_soft", "lm")

    def game(self):
        a = self.a
        self.heading("")
        banner = ImageOps.fit(art(2), (self.w, 118)).filter(ImageFilter.GaussianBlur(14))
        self.out.alpha_composite(banner)
        self.panel(0, 0, self.w, 118, "banner_tint")
        self.place("banner_stripes", 0, 0, self.w, 118)
        self.text(202+a, 42, "SD CARD", 14, "#FFFFFF", "lm")
        self.text(202+a, 73, "Bloom", 28, "#FFFFFF", "lm")
        self.text(202+a, 99, "Adventure  ·  1 player", 15, "#FFFFFF", "lm")
        self.out.alpha_composite(art(2).resize((149, 208)), (41+a, 78))
        for i, (x, y, width, key, name) in enumerate((
                (196, 126, 265, "play", "Play"), (459, 126, 148, "mods", "Mods"),
                (196, 222, 205, "cheats", "Cheats"), (400, 222, 207, "saves", "Saves"),
                (34, 294, 162, "star", "Favorite"), (196, 294, 205, "gear", "Options"),
                (400, 294, 207, "gear", "Manage game"))):
            h = 96 if i < 2 else 67
            self.place("tile9" if i else "tile9_primary_over", x+a, y, width, h)
            self.place("icon_"+key, x+a+17, y+h//2-14)
            self.text(x+a+54, y+h//2, name, 16 if i else 26, "ink" if i else "accent_ink", "lm")
        self.text(40+a, 379, "Play with the mods and settings shown here.", 15, "ink_dim", "lm")

    def render(self, scene, wide, frame=0, pointer=False):
        self.hits.clear()
        self.w = 856 if wide else 640
        self.a = a = (self.w-640)//2
        self.out = Image.new("RGBA", (self.w, 480), "#EEEEF1")
        self.wall(scene, frame)
        if scene in SCENES[:3]:
            self.home(scene)
        elif scene == "Game details":
            self.game()
        elif scene == "Settings":
            self.settings()
        elif scene == "Dialog":
            self.settings()
            self.out.alpha_composite(Image.new("RGBA", self.out.size, "#00000066"))
            self.hits.clear()
            self.place("popup", a+30, 98)
            self.text(a+320, 167, "Apply this theme?", 25)
            self.text(a+320, 217, "RiftWii will restart its menu.", 18, "ink_soft")
            for i, label in enumerate(("Cancel", "Apply")):
                self.place("pill_primary_over" if i else "pill", 62+a+i*264, 273)
                self.text(188+a+i*264, 303, label, 19, "accent_ink" if i else "ink")
        elif scene == "HOME Menu":
            self.home("Covers")
            self.hits.clear()
            self.out.alpha_composite(Image.new("RGBA", self.out.size, "#050711CA"))
            classic = self.v["home_menu"] == "wii"
            color = "black" if classic else "#4D627D"
            draw = ImageDraw.Draw(self.out)
            draw.rectangle((0, 0, self.w, 74), fill=color)
            draw.rectangle((0, 392, self.w, 480), fill=color)
            if not classic:
                for y in range(74):
                    draw.line((0, y, self.w, y), (126-y, 146-y, 171-y))
                for y in range(76, 391, 3):
                    draw.line((0, y, self.w, y), "#383D46")
            self.hit((0, 0, self.w, 480), "home_menu")
            self.text(36, 40, "HOME Menu", 29, "#FFFFFF", "lm")
            self.place("pill_over", self.w-204, 19, 170, 48)
            self.text(self.w-119, 42, "Close", 19)
            for i, name in enumerate(("Homebrew Channel", "Wii Menu", "Restart", "Power off")):
                x, y = a+52+(i%2)*272, 141+(i//2)*98
                self.place("home_button_over" if i == 1 else "home_button", x, y)
                self.text(x+132, y+44, name, 19, "accent_ink")
            self.text(320+a, 399, "P1     ▰ ▰ ▰ ▰          P2              P3              P4", 18, "#FFFFFF")
        else:
            self.heading("Rift Store")
            for i, k in enumerate(("games", "emulators", "system", "gametools", "wiimenu", "controllers",
                                   "creative", "toys", "media", "internet", "online", "loaders")):
                x, y = a+46+i%4*138, 89+i//4*100
                self.place("tile_over" if not i else "tile", x, y)
                self.place("store_"+k, x+50, y+16)
                self.text(x+70, y+68, k.title(), 15)
        if pointer:
            self.place("pointer1", self.w//2+48, 203)
        return self.out.convert("RGB")
