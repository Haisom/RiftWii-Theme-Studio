# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""RiftWii Theme Studio for Windows."""
import os
import re
import sys
import tempfile
import traceback
import winsound
from pathlib import Path
from functools import partial

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QColor, QIcon, QShortcut, QKeySequence, QPalette
from PySide6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget,
    QCheckBox, QLineEdit, QTabWidget, QScrollArea, QFormLayout, QFileDialog, QProgressBar,
    QListWidget, QColorDialog, QMessageBox, QMenu, QButtonGroup, QSlider, QDialogButtonBox)

import media
import addons
import connections
import live
import remote
from scene import SCENES, Scene
from theme import (Theme, PRESETS, COLORS, DEFAULT, SIZES, DATA, AUDIO, MIB, install,
                   load, save_zip, upload, folder_name, png, painted, picture, ini)
from widgets import (STYLE, label, btn, row, spin, combo, pix, Canvas, Crop, Dialog, background)


def pretty(key):
    return key.replace("_", " ").capitalize()


def size_text(n):
    return f"{n/MIB:.2f} MiB" if n >= MIB else f"{n/1024:.1f} KiB"


def hints():
    result = {}
    last = ""
    for line in (DATA/"themes/kit/MyTheme/theme.ini").read_text(encoding="utf8").splitlines():
        if line.startswith("# "):
            last = line[2:]
        if " = " in line:
            result[line.split(" = ")[0]] = last
    return result


def qcolor(s):
    return QColor(s[:7]) if len(s) == 7 else QColor("#"+s[7:]+s[1:7])


def hexcolor(c):
    return c.name().upper() + (f"{c.alpha():02X}" if c.alpha() != 255 else "")


class Studio(QMainWindow):
    def __init__(self, recovery=None):
        super().__init__()
        self.setWindowIcon(QIcon(str(DATA/"studio.ico")))
        self.setMinimumSize(970, 608)
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1450, area.width()-24), min(895, area.height()-52))
        self.api = None
        self.recovery = recovery or Path(os.environ["LOCALAPPDATA"])/"RiftWii Theme Studio"/"Recovery.rws"
        self.tmp = tempfile.TemporaryDirectory()
        self.current = Theme.preset()
        self.saved = self.current
        self.project = None
        self.design_folder = None
        self.past, self.future = [], []
        self.page = SCENES[0]
        self.frame = 0
        self.syncing = True
        self.recover_timer = QTimer(self, singleShot=True, interval=1200)
        self.recover_timer.timeout.connect(self.autosave)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.center = QWidget()
        self.setCentralWidget(self.center)
        root = QVBoxLayout(self.center)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.toolbar())
        strip = QHBoxLayout()
        strip.setSpacing(0)
        root.addLayout(strip, 1)
        strip.addWidget(self.sidebar())
        strip.addLayout(self.workspace(), 1)
        self.tabs = QTabWidget()
        self.tabs.setFixedWidth(344)
        self.tabs.setUsesScrollButtons(False)
        strip.addWidget(self.tabs)
        self.general()
        self.color_panel()
        self.images_panel()
        self.motion_panel()
        self.audio_panel()
        self.tabs.currentChanged.connect(self.show_asset)
        self.tabs.setCurrentIndex(1)
        self.setAcceptDrops(True)
        self.refresh()

    def toolbar(self):
        bar = QWidget()
        bar.setObjectName("toolbar")
        self.undo = btn("Undo", lambda: self.travel(self.past, self.future), tip="Ctrl+Z")
        self.redo = btn("Redo", lambda: self.travel(self.future, self.past), tip="Ctrl+Y")
        self.export = btn("Export  ▾", kind="primary")
        menu = QMenu(self)
        for name, handler in (("Theme ZIP…", self.zip_export), ("Theme folder…", self.folder_export),
                              ("Install to SD card…", partial(self.folder_export, True)),
                              ("Send to Wii via FTP…", self.ftp), ("Preview PNG…", self.snapshot)):
            menu.addAction(name, lambda checked=False, h=handler: h())
        self.export.setMenu(menu)
        self.export.setText("Export")
        self.status = label("New project", "muted")
        icon = label("")
        icon.setPixmap(self.windowIcon().pixmap(32, 32))
        tools = row(icon, label("RiftWii Theme Studio", "brand"), None, self.status,
                    self.undo, self.redo, btn("New", self.new), btn("Open", self.open),
                    btn("Save", self.save), btn("Save as", partial(self.save, True)), self.export)
        tools.setContentsMargins(15, 12, 15, 12)
        bar.setLayout(tools)
        for keys, b in [("Ctrl+Z", self.undo.click), ("Ctrl+Y", self.redo.click),
                        ("Ctrl+Shift+Z", self.redo.click), ("Ctrl+S", self.save),
                        ("Ctrl+Shift+S", partial(self.save, True)), ("Ctrl+O", self.open),
                        ("Ctrl+N", self.new), ("Ctrl+E", self.zip_export)]:
            QShortcut(QKeySequence(keys), self, activated=b)
        return bar

    def sidebar(self):
        rail = QWidget()
        rail.setFixedWidth(166)
        rail.setObjectName("rail")
        box = QVBoxLayout(rail)
        box.setSpacing(4)
        box.setContentsMargins(12, 13, 12, 12)
        box.addWidget(label("PREVIEW SCREENS", "eyebrow"))
        self.nav = {}
        self.pages = QButtonGroup(self)
        for i, name in enumerate(SCENES):
            item = btn(name, partial(self.select_page, name), "nav")
            item.setCheckable(True)
            item.setChecked(i == 0)
            self.nav[name] = item
            self.pages.addButton(item)
            box.addWidget(item)
        box.addStretch()
        box.addWidget(label("PROJECT", "eyebrow"))
        self.integration = btn("Integrations", self.connections, "primary",
                               "Live API, design tools, color packs and agent handoffs")
        box.addWidget(self.integration)
        box.addWidget(btn("Open folder…", self.open_folder, "nav"))
        box.addWidget(btn("Recover autosave", self.recover, "nav"))
        box.addWidget(btn("Studio guide", self.guide, "nav"))
        return rail

    def begin_session(self, editable):
        self.end_session()
        self.api = live.LocalAPI(self, editable)
        self.integration.setText("Live edits on" if editable else "API connected")

    def end_session(self):
        if self.api:
            self.api.close()
            self.api = None
            self.integration.setText("Integrations")

    def connections(self, index=0):
        self.finish_edit()
        tools = connections.Connections(self, index)
        tools.exec()
        tools.deleteLater()

    def workspace(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(12)
        self.screen = label(self.page, "heading")
        self.format = combo(["16:9", "4:3"])
        self.format.setMinimumWidth(76)
        self.format.currentIndexChanged.connect(self.redraw)
        self.pointer = QCheckBox("Pointer")
        self.pointer.toggled.connect(self.redraw)
        self.capture = btn("Snapshot", self.snapshot)
        layout.addLayout(row(self.screen, None, self.pointer, self.format, self.capture))
        self.canvas = Canvas()
        self.canvas.selected.connect(self.select_hit)
        self.canvas.hover.connect(self.hover)
        layout.addWidget(self.canvas, 1)
        self.tip = label("", "muted")
        self.hover("")
        self.dimension = label("", "muted")
        self.dimension.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addLayout(row(self.tip, self.dimension))
        layout.addWidget(label("QUICK COLORS", "eyebrow"))
        self.quick = {}
        swatches = QHBoxLayout()
        for k in ("accent", "backdrop", "bar", "card", "ink", "glyph", "glow", "accent_ink"):
            item = btn("", partial(self.pick, k), tip=pretty(k))
            item.setAccessibleName(pretty(k))
            self.quick[k] = item
            swatches.addWidget(item)
        layout.addLayout(swatches)
        self.checks = btn("Check theme", self.report)
        self.usage = label("", "muted")
        layout.addLayout(row(self.usage, self.checks))
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.setRange(0, 24*1024)
        layout.addWidget(self.meter)
        return layout

    def panel(self, title):
        content = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, title)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(14, 15, 14, 18)
        layout.setSpacing(11)
        return layout

    def general(self):
        layout = self.panel("Theme")
        layout.addWidget(label("Theme details", "heading"))
        self.meta = {}
        for k in ("name", "author"):
            layout.addWidget(label(pretty(k)))
            field = QLineEdit()
            field.setMaxLength(64)
            field.editingFinished.connect(partial(self.finish_field, k))
            self.meta[k] = field
            layout.addWidget(field)
        self.destination = label("", "muted", True)
        layout.addWidget(self.destination)
        layout.addWidget(label("MENU APPEARANCE", "eyebrow"))
        self.corners = spin(0, 2, 1, "", True)
        self.corners.valueChanged.connect(partial(self.change, "corners"))
        layout.addLayout(row(label("Corner roundness"), None, self.corners))
        self.flags = {}
        for k, title in (("gloss", "Gloss on frames"), ("stripes", "Background stripes"),
                         ("cover_frames", "Frame all covers"), ("shelf_grain", "Wood grain on shelf")):
            flag = QCheckBox(title)
            flag.toggled.connect(partial(self.change, k))
            self.flags[k] = flag
            layout.addWidget(flag)
        self.overlay = combo(["Wii", "iOS 6"])
        self.overlay.activated.connect(lambda i: self.change("home_menu", ("wii", "ios6")[i]))
        layout.addLayout(row(label("HOME Menu"), None, self.overlay))
        layout.addWidget(label("Custom artwork takes priority over painted settings. Reset an image to see its generated colors and shape.", "muted", True))
        layout.addWidget(btn("Start from a template…", self.new))
        layout.addStretch()

    def color_panel(self):
        layout = self.panel("Colors")
        layout.addWidget(label("Color palette", "heading"))
        layout.addWidget(label("Click a swatch or enter RGB or RGBA in hex. Hover over a name for its use.", "muted", True))
        self.colors = {}
        info = hints()
        sections = {"ink": "TEXT", "card": "SURFACES", "bar": "BACKGROUND & BARS",
                    "divider": "LISTS & SHELVES", "pointer1": "POINTERS"}
        for k in COLORS:
            if k in sections:
                layout.addWidget(label(sections[k], "eyebrow"))
            swatch = btn("", partial(self.pick, k))
            swatch.setFixedWidth(34)
            swatch.setAccessibleName(pretty(k))
            name = label(pretty(k), "", True)
            field = QLineEdit()
            field.setFixedWidth(96)
            field.setMaxLength(9)
            field.setAccessibleName(k)
            field.editingFinished.connect(partial(self.color_text, k))
            reset = btn("↺", lambda key=k: self.change(key, DEFAULT[key]), tip="Restore default")
            reset.setFixedWidth(32)
            for item in (name, swatch, field):
                item.setToolTip(info.get(k, k))
            layout.addLayout(row(swatch, name, None, field, reset))
            self.colors[k] = swatch, field
        layout.addStretch()

    def images_panel(self):
        layout = self.panel("Images")
        layout.addWidget(label(f"Artwork  ·  {len(SIZES)} slots", "heading"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by file name…")
        layout.addWidget(self.search)
        self.custom_only = QCheckBox("Only show custom images")
        layout.addWidget(self.custom_only)
        self.images = QListWidget()
        self.images.addItems(list(SIZES))
        self.images.setMinimumHeight(150)
        self.images.setCurrentRow(0)
        self.images.currentRowChanged.connect(self.show_asset)
        self.images.itemDoubleClicked.connect(lambda: self.add_image())
        self.search.textChanged.connect(self.filter_images)
        self.custom_only.toggled.connect(self.filter_images)
        layout.addWidget(self.images, 1)
        self.asset_preview = label("")
        self.asset_preview.setFixedSize(292, 132)
        self.asset_preview.setAlignment(Qt.AlignCenter)
        self.asset_preview.setStyleSheet("background:#303748;border-radius:6px;")
        layout.addWidget(self.asset_preview)
        self.asset_desc = label("", "muted", True)
        layout.addWidget(self.asset_desc)
        self.import_btn = btn("Import image…", self.add_image, "primary")
        self.adjust_btn = btn("Edit image…", partial(self.add_image, True))
        self.png_btn = btn("Save PNG…", self.save_asset)
        self.reset_btn = btn("Reset image", self.reset_asset)
        layout.addLayout(row(self.import_btn, self.adjust_btn))
        layout.addLayout(row(self.png_btn, self.reset_btn))
        layout.addWidget(btn("Open in design tools…", partial(self.connections, 2)))

    def motion_panel(self):
        layout = self.panel("Motion")
        layout.addWidget(label("Animated backdrop", "heading"))
        self.motion_info = label("", "muted", True)
        layout.addWidget(self.motion_info)
        self.play = btn("Pause", self.toggle_loop)
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.sliderPressed.connect(lambda: self.set_play(False))
        self.scrub.valueChanged.connect(self.seek)
        layout.addLayout(row(self.play, self.scrub))
        self.fps = spin(1, 30, 12, " fps")
        self.fps.valueChanged.connect(partial(self.change, "fps"))
        layout.addLayout(row(label("Playback rate"), None, self.fps))
        layout.addWidget(label("IMPORT OPTIONS", "eyebrow"))
        self.max_frames = spin(2, 60, 36)
        self.loop_width = combo(["856", "640", "480", "320", "240", "160"])
        layout.addLayout(row(label("Frame limit"), None, self.max_frames))
        layout.addLayout(row(label("Maximum width"), None, self.loop_width))
        layout.addWidget(label("Studio fits the current aspect ratio and reduces frame size to stay within 4 MiB. Video starts at the beginning. GIFs and image sequences are sampled across the loop.", "muted", True))
        layout.addWidget(btn("Import animation or frames…", self.import_loop, "primary"))
        layout.addWidget(btn("Use frame as static fallback", self.fallback))
        layout.addWidget(btn("Clear animation", partial(self.set_frames, [])))
        layout.addWidget(label("A loop replaces the backgrounds on every screen. Add a static fallback for older versions.", "muted", True))
        layout.addStretch()

    def audio_panel(self):
        layout = self.panel("Audio")
        layout.addWidget(label("Music & sound effects", "heading"))
        self.sound = combo(AUDIO)
        self.sound.activated.connect(self.sound_state)
        layout.addWidget(self.sound)
        self.sound_info = label("", "muted", True)
        layout.addWidget(self.sound_info)
        layout.addWidget(label("CONVERSION", "eyebrow"))
        self.gain = spin(0, 150, 100, "%")
        self.start_at = spin(0, 36000, 0, " s", True)
        self.duration = spin(.05, 5, 5, " s", True)
        layout.addLayout(row(label("Volume"), None, self.gain))
        layout.addLayout(row(label("Effect start"), None, self.start_at))
        layout.addLayout(row(label("Effect length"), None, self.duration))
        layout.addWidget(label("Import M4A, MP3, WAV, FLAC, Ogg or another local audio file. Music becomes looping Ogg Vorbis under 6 MB. Effects become short 16-bit WAV files.", "muted", True))
        layout.addWidget(btn("Convert & attach…", self.add_sound, "primary"))
        self.play_sound = btn("Preview", self.preview_sound)
        layout.addLayout(row(self.play_sound, btn("Stop", self.stop_sound)))
        layout.addWidget(btn("Restore original sound", self.reset_sound))
        layout.addWidget(label("Music previews play up to 30 seconds. Your source file is kept intact.", "muted", True))
        layout.addStretch()


    def refresh(self):
        self.syncing = True
        v = self.current.values
        self.setWindowTitle(("* " if self.dirty else "")+v["name"]+"  —  RiftWii Theme Studio")
        for key, field in self.meta.items():
            field.setText(v[key])
        self.destination.setText("SD folder   /riftwii/themes/"+folder_name(v["name"]))
        self.corners.setValue(v["corners"])
        for key, flag in self.flags.items():
            flag.setChecked(v[key])
        self.overlay.setCurrentIndex(int(v["home_menu"] == "ios6"))
        for k, (item, field) in self.colors.items():
            val = v[k]
            field.setText(val)
            color = qcolor(val)
            style = f"background-color:rgba({color.red()},{color.green()},{color.blue()},{color.alpha()});border:1px solid #505d74;border-radius:6px;"
            item.setStyleSheet(style)
            if k in self.quick:
                self.quick[k].setStyleSheet(style)
                self.quick[k].setToolTip(pretty(k)+"  "+val)
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))
        self.scene = Scene(self.current)
        self.filter_images()
        self.show_asset()
        self.fps.setValue(v["fps"])
        self.scrub.setRange(0, max(0, v["frames"]-1))
        self.frame = min(self.frame, self.scrub.maximum())
        self.scrub.setValue(self.frame)
        self.scrub.setEnabled(bool(v["frames"]))
        self.play.setEnabled(bool(v["frames"]))
        self.set_play(bool(v["frames"]))
        self.sound_state()
        self.update_usage()
        self.syncing = False
        self.redraw()

    def update_usage(self):
        files = self.current.files()
        used = sum(map(len, files.values()))
        count = self.current.values["frames"]
        loop = 0
        description = "No loop attached."
        if count and "backdrop_00.png" in files:
            w, h = self.scene.image("backdrop_00").size
            loop = count*w*h*2
            description = f"{count} frames   ·   {w} × {h}   ·   {count/self.current.values['fps']:.2f} s\n{size_text(loop)} of 4 MiB in memory"
        self.motion_info.setText(description)
        self.usage.setText(f"Theme   {size_text(used)} / 24 MiB     ·     Loop   {loop/MIB:.2f} / 4 MiB")
        self.meter.setValue(min(used//1024, self.meter.maximum()))
        errors, notes = self.current.issues()
        self.checks.setText("Check errors" if errors else "View tips" if notes else "Checks passed")
        self.checks.setStyleSheet("color:"+("#fea098" if errors else "#f9ce86" if notes else "#77e8be"))
        self.checks.setToolTip("\n".join(errors+notes) or "Show memory and file checks")

    def report(self):
        files = self.current.files()
        errors, notes = self.current.issues()
        sizes = sum(w*h*4 for key, (w, h) in SIZES.items() if key+".png" in files)
        message = [f"{len(files)} files   ·   {size_text(sum(map(len, files.values())))} / 24 MiB",
                   self.motion_info.text(), f"Music   {size_text(len(files.get('music.ogg', b'')))} / 6 MiB",
                   f"Custom pictures decoded to RGBA   {size_text(sizes)}",
                   "The picture estimate includes alternate screens. It is not a measurement of total console memory.",
                   ""]
        if not errors:
            self.current.verified()
            message.append("Theme settings and asset checks passed.")
        self.info("Theme checks", "\n\n".join(message+errors+notes))

    def select_page(self, name):
        self.page = name
        self.nav[name].setChecked(True)
        self.screen.setText(name)
        self.redraw()

    @property
    def wide(self):
        return self.format.currentIndex() == 0

    def redraw(self):
        if self.syncing:
            return
        self.picture = self.scene.render(self.page, self.wide, self.frame, self.pointer.isChecked())
        self.canvas.show_image(self.picture, self.scene.hits)
        self.dimension.setText(f"{self.picture.width} × 480")

    def hover(self, name):
        self.tip.setText("Edit   "+name if name else "Click an element to edit its artwork or color.")

    def select_hit(self, key):
        if key in COLORS:
            self.tabs.setCurrentIndex(1)
            self.tabs.currentWidget().ensureWidgetVisible(self.colors[key][0])
            self.pick(key)
        elif key.endswith(".png"):
            self.search.clear()
            self.custom_only.setChecked(False)
            self.tabs.setCurrentIndex(2)
            self.images.setCurrentRow(list(SIZES).index(key[:-4]))
            self.images.scrollToItem(self.images.currentItem())
        else:
            self.tabs.setCurrentIndex(3 if key == "motion" else 0)

    @property
    def dirty(self):
        return self.current != self.saved

    def apply(self, updated):
        if updated == self.current:
            return
        self.past.append(self.current)
        self.past = self.past[-60:]
        # Bound retained media even after many complete loop replacements.
        while len(self.past) > 1:
            unique = {id(raw): len(raw) for state in self.past for raw in state.assets.values()}
            if sum(unique.values()) <= 128*MIB:
                break
            self.past.pop(0)
        self.future.clear()
        self.changed(updated)

    def changed(self, updated):
        if self.api and self.api.pending:
            self.api.pending = None
            self.integration.setText("API connected")
        self.current = updated
        self.refresh()
        self.status.setText("Unsaved edits" if self.dirty else "Saved")
        self.recover_timer.start()

    def travel(self, src, dst):
        if src:
            dst.append(self.current)
            self.changed(src.pop())

    def change(self, k, val):
        if self.syncing:
            return
        updated = self.current.copy()
        updated.values[k] = val
        self.apply(updated)

    def finish_field(self, k):
        if self.syncing:
            return
        value = self.meta[k].text().strip()
        if (k == "name" and not value) or len(value.encode("utf8")) > 64:
            self.meta[k].setText(self.current.values[k])
            self.info("Theme details", "Give the theme a name. Each field holds up to 64 UTF-8 bytes.")
            return
        self.meta[k].setText(value)
        self.change(k, value)

    def color_text(self, key):
        if self.syncing:
            return
        field = self.colors[key][1]
        text = field.text().strip().lstrip("#").upper()
        if not re.fullmatch("[0-9A-F]{6}([0-9A-F]{2})?", text):
            field.setText(self.current.values[key])
            self.info("Color", "Use six digits for RGB or eight for RGBA, such as #55D8E080.")
            return
        val = hexcolor(qcolor("#"+text))
        field.setText(val)
        self.change(key, val)

    def pick(self, key):
        original = self.current
        picker = QColorDialog(qcolor(original.values[key]), self)
        picker.setOption(QColorDialog.ShowAlphaChannel)
        picker.setOption(QColorDialog.DontUseNativeDialog)
        picker.setWindowTitle(pretty(key))
        preview = QTimer(picker, singleShot=True, interval=42)

        def sample():
            draft = original.copy()
            draft.values[key] = hexcolor(picker.currentColor())
            self.scene = Scene(draft)
            self.redraw()

        preview.timeout.connect(sample)
        picker.currentColorChanged.connect(lambda: preview.start())
        ok = picker.exec()
        preview.stop()
        self.scene = Scene(original)
        if ok:
            self.change(key, hexcolor(picker.currentColor()))
        self.redraw()
        picker.deleteLater()

    def filter_images(self):
        match = self.search.text().strip().lower().replace(" ", "_")
        first = None
        for index, key in enumerate(SIZES):
            item = self.images.item(index)
            custom = key+".png" in self.current.assets
            item.setText(key+("    •" if custom else ""))
            item.setHidden(match not in key or (self.custom_only.isChecked() and not custom))
            if not item.isHidden() and first is None:
                first = index
        if not self.images.currentItem() or self.images.currentItem().isHidden():
            self.images.setCurrentRow(first if first is not None else -1)

    def asset_key(self):
        i = self.images.currentRow()
        return list(SIZES)[i] if i >= 0 else None

    def show_asset(self):
        if not hasattr(self, "scene") or self.tabs.currentIndex() != 2:
            return
        key = self.asset_key()
        for b in (self.import_btn, self.adjust_btn, self.png_btn, self.reset_btn):
            b.setEnabled(bool(key))
        if not key:
            self.asset_desc.setText("No matching images.")
            self.asset_preview.clear()
            return
        custom = key+".png" in self.current.assets
        self.reset_btn.setEnabled(custom)
        pic = self.scene.image(key)
        self.asset_preview.setPixmap(pix(pic).scaled(287, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        info = "Custom PNG overrides the palette." if custom else "Generated from theme settings."
        self.asset_desc.setText(f"{key}.png   ·   {pic.width} × {pic.height}\n{info}")

    def asset(self, name, raw=None):
        updated = self.current.copy()
        if raw is None:
            updated.assets.pop(name, None)
        else:
            updated.assets[name] = raw
        self.apply(updated)

    def add_image(self, edit=False, path=None):
        k = self.asset_key()
        if not k:
            return
        if edit:
            source = self.scene.image(k)
        else:
            path = path or QFileDialog.getOpenFileName(self, "Import image", "", "Artwork (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.psd *.svg)")[0]
            if not path:
                return
            source = media.open_photo(path, SIZES[k])
        dlg = Crop(self, source, k, SIZES[k])
        if dlg.exec():
            self.asset(k+".png", png(dlg.result))
        dlg.deleteLater()

    def save_asset(self):
        key = self.asset_key()
        dest = QFileDialog.getSaveFileName(self, "Save artwork", key+".png", "PNG (*.png)")[0]
        if dest:
            self.scene.image(key).save(dest, "PNG")

    def reset_asset(self):
        self.asset(self.asset_key()+".png")

    def set_play(self, playing):
        if playing and self.current.values["frames"]:
            self.timer.start(round(1000/self.current.values["fps"]))
        else:
            self.timer.stop()
        self.play.setText("Pause" if self.timer.isActive() else "Play")

    def toggle_loop(self):
        self.set_play(not self.timer.isActive())

    def seek(self, index):
        self.frame = index
        self.redraw()

    def advance(self):
        if self.isVisible() and not self.isMinimized():
            self.scrub.setValue((self.frame+1) % max(1, self.current.values["frames"]))

    def set_frames(self, raw):
        updated = self.current.copy()
        media.set_loop(updated, raw, self.fps.value())
        self.frame = 0
        self.apply(updated)
        self.scrub.setValue(0)

    def import_loop(self, paths=None):
        if not paths:
            paths = QFileDialog.getOpenFileNames(self, "Import a loop or image sequence", "",
                    "Animation or frames (*.gif *.webp *.apng *.png *.jpg *.jpeg *.mp4 *.mkv *.mov *.avi *.webm)")[0]
        if paths:
            args = paths, self.wide, int(self.loop_width.currentText()), self.fps.value(), self.max_frames.value()
            result = background(self, "Preparing animation", lambda tick: media.frames(*args, tick))
            self.set_frames(result)

    def fallback(self):
        key = f"backdrop_{self.frame:02}"
        if key+".png" not in self.current.assets:
            self.info("No animation", "Import a loop first, then select a frame.")
            return
        updated = self.current.copy()
        for name in ("background", "background_wide"):
            updated.assets[name+".png"] = png(media.fit(self.scene.image(key), SIZES[name]))
        self.apply(updated)

    def sound_state(self):
        name = self.sound.currentText()
        music = name == AUDIO[0]
        self.start_at.setEnabled(not music)
        self.duration.setEnabled(not music)
        data = self.current.assets.get(name)
        self.play_sound.setEnabled(bool(data) or not music)
        self.sound_info.setText((f"Custom   ·   {size_text(len(data))}" if data else "Using RiftWii’s default")+
                                ("\nLooping music" if music else "\nShort effect   ·   5 seconds maximum"))

    def add_sound(self, path=None):
        path = path or QFileDialog.getOpenFileName(self, "Convert local audio", "",
                    "Audio (*.m4a *.mp3 *.flac *.wav *.ogg *.opus *.aac *.aif *.aiff *.wma *.mp4 *.webm)")[0]
        if path:
            name = self.sound.currentText()
            args = path, name, self.start_at.value(), self.duration.value(), self.gain.value()
            raw = background(self, "Converting audio", lambda tick: media.audio(*args))
            self.stop_sound()
            self.asset(name, raw)

    def reset_sound(self):
        self.stop_sound()
        self.asset(self.sound.currentText())

    def stop_sound(self):
        winsound.PlaySound(None, 0)

    def preview_sound(self):
        self.stop_sound()
        key = self.sound.currentText()
        raw = self.current.assets.get(key)
        if not raw:
            raw = (DATA/"themes/kit/sounds"/key).read_bytes()
        path = Path(self.tmp.name)/"preview.wav"
        background(self, "Preparing audio", lambda tick: media.audition(raw, path))
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


    def info(self, title, text):
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setTextFormat(Qt.PlainText)
        msg.setText(text)
        msg.exec()

    def guide(self):
        self.info("RiftWii Theme Studio   ·   1.0",
            "Choose New for four templates. Open a project, theme.ini, folder or ZIP. Drop artwork on Images, loops on Motion or audio on Audio.\n\n"
            "Click a preview target to edit it. The on-screen previews use RiftWii’s original painters and sample game art. Layout, text and effects are approximations. Layout and fonts are fixed by the launcher.\n\n"
            "Open Integrations to try the local palette controller, connect through the API or exchange files with other design tools. Review edits first or allow live changes for this project.\n\n"
            "Save writes a Studio project. Export writes the theme. On the Wii, choose Settings → Theme and accept the menu restart. Use a fresh folder name for each installed version.\n\n"
            "Recovery copies are kept in %LOCALAPPDATA%\\RiftWii Theme Studio. Your FTP password is never saved.\n\n"
            "Independent tool based on RiftWii contributors’ GPL-3.0-or-later theme code. See NOTICE.md for artwork, fonts, library credits and licenses.")

    def confirm(self):
        self.finish_edit()
        if not self.dirty:
            return True
        result = QMessageBox.question(self, "Save this project?", "Save your current changes before continuing?",
                  QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        return result == QMessageBox.Discard or (result == QMessageBox.Save and self.save())

    def start(self, obj, project=None):
        self.end_session()
        self.stop_sound()
        self.recover_timer.stop()
        self.current = self.saved = obj
        self.project = project
        self.design_folder = None
        self.frame = 0
        self.past.clear()
        self.future.clear()
        self.search.clear()
        self.custom_only.setChecked(False)
        self.refresh()
        self.scrub.setValue(0)
        self.status.setText("Saved" if project else "Working copy")

    def new(self):
        dialog = Dialog(self, "Start a theme")
        templates = combo(PRESETS)
        title = QLineEdit("My Theme")
        author = QLineEdit()
        cover = label("")
        cover.setAlignment(Qt.AlignCenter)
        def choose():
            obj = Theme.preset(templates.currentText())
            cover.setPixmap(pix(Scene(obj).render("Covers", True)).scaledToWidth(385, Qt.SmoothTransformation))
        templates.activated.connect(choose)
        choose()
        dialog.form.addRow(cover)
        dialog.form.addRow("Template", templates)
        dialog.form.addRow("Name", title)
        dialog.form.addRow("Author", author)
        dialog.actions("Create")
        if dialog.exec() and self.confirm():
            obj = Theme.preset(templates.currentText())
            obj.values.update(name=title.text().strip() or "My Theme", author=author.text().strip())
            if any(len(obj.values[k].encode()) > 64 for k in ("name", "author")):
                raise ValueError("Use up to 64 UTF-8 bytes per field.")
            self.start(obj)
            self.select_page("Covers")
            self.tabs.setCurrentIndex(0)
            self.saved = None
            self.refresh()
            self.recover_timer.start()
        dialog.deleteLater()

    def open_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose the folder containing theme.ini")
        if path:
            self.open(path)

    def open(self, path=None, restored=False):
        path = path or QFileDialog.getOpenFileName(self, "Open project or theme", "",
                         "Studio and RiftWii (*.rws *.zip theme.ini *.json *.rwaddon)")[0]
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() in (".rwaddon", ".json") and not path.is_dir():
            connections.review(self, path)
            return
        obj, notes = load(path)
        if not self.confirm():
            return
        self.start(obj, path if path.suffix.lower() == ".rws" and not restored and path != self.recovery else None)
        if restored:
            self.saved = None
            self.status.setText("Recovered")
        if notes:
            self.info("Opened with notes", "\n".join(notes[:12]))

    def finish_edit(self):
        # Ctrl+S, Export and the title-bar close button can leave a text
        # editor focused. Finish it before reading the current document.
        field = QApplication.focusWidget()
        if field and self.isAncestorOf(field) and isinstance(field, QLineEdit):
            field.clearFocus()

    def save(self, choose=False):
        self.finish_edit()
        errors = self.current.issues()[0]
        if errors:
            raise ValueError("\n".join(errors))
        path = self.project
        if choose or not path:
            selected = QFileDialog.getSaveFileName(self, "Save Studio project", self.slug()+".rws", "Studio project (*.rws)")[0]
            if not selected:
                return False
            path = Path(selected)
            if path.suffix.lower() != ".rws":
                raise ValueError("Choose a new project file ending in .rws.")
        save_zip(self.current, path, project=True)
        self.project = path
        self.saved = self.current
        self.setWindowTitle(self.current.values["name"]+"  —  RiftWii Theme Studio")
        self.status.setText("Saved")
        self.recover_timer.stop()
        return True

    def autosave(self):
        try:
            self.recovery.parent.mkdir(parents=True, exist_ok=True)
            if self.current.issues()[0]:
                self.status.setText("Check theme")
                return
            save_zip(self.current, self.recovery, project=True)
            self.status.setText("Autosaved" if self.dirty else "Saved")
        except Exception as error:
            self.status.setText("Autosave failed")
            self.status.setToolTip(str(error))

    def recover(self):
        if self.recovery.exists():
            self.open(self.recovery, True)
        else:
            self.info("No autosave", "The first recovery copy is made after you edit a theme.")

    def slug(self):
        return folder_name(self.current.values["name"])

    def snapshot(self):
        path = QFileDialog.getSaveFileName(self, "Save menu preview", self.slug()+"-"+self.page+".png", "PNG (*.png)")[0]
        if path:
            self.picture.save(path, "PNG")
            self.status.setText("Snapshot saved")

    def zip_export(self):
        self.finish_edit()
        dest = QFileDialog.getSaveFileName(self, "Export theme", self.slug()+".zip", "Theme ZIP (*.zip)")[0]
        if dest:
            save_zip(self.current, dest)
            self.info("ZIP verified", f"{dest}\n\nExtract the theme folder into sd:/riftwii/themes/.")

    def folder_export(self, sd=False):
        title = "Choose the SD card root" if sd else "Choose a destination folder"
        dest = QFileDialog.getExistingDirectory(self, title)
        if not dest:
            return
        path = Path(dest)/"riftwii"/"themes"/self.slug() if sd else Path(dest)/self.slug()
        if sd and QMessageBox.question(self, "Install theme?", f"Create and verify this new folder?\n\n{path}",
                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        obj = self.current.copy()
        result = background(self, "Writing and verifying the theme", lambda tick: install(obj, dest, sd))
        self.info("Theme verified", f"{result}\n\nChoose Settings → Theme in RiftWii to use it.")

    def ftp(self):
        obj = self.current.copy()
        obj.verified()
        d = Dialog(self, "Send to Wii")
        host, user, password = QLineEdit(), QLineEdit("riftwii"), QLineEdit()
        password.setEchoMode(QLineEdit.Password)
        port = spin(1, 65535, 21)
        d.form.addRow("Wii address", host)
        d.form.addRow("Port", port)
        d.form.addRow("Username", user)
        d.form.addRow("Password", password)
        d.form.addRow(label("New folder   /sd/riftwii/themes/"+self.slug(), "muted", True))
        d.form.addRow(label("Start FTP on your Wii first. Use an account with SD write access. FTP sends passwords and files unencrypted. Only use it on a trusted network.", "muted", True))
        d.actions("Send & verify")
        if d.exec():
            args = host.text().strip(), port.value(), user.text().strip(), password.text()
            password.clear()
            d.deleteLater()
            result = background(self, "Connecting to the Wii", lambda tick: upload(obj, *args, tick))
            self.info("Upload verified", f"{result}\n\nChoose Settings → Theme. Reopen the menu if needed.")
        else:
            password.clear()
            d.deleteLater()

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if urls and all(url.isLocalFile() for url in urls):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls()]
        if not paths:
            return
        path = paths[0]
        if path.is_dir() or path.suffix.lower() in (".ini", ".zip", ".rws", ".rwaddon", ".json"):
            self.open(path)
        elif self.tabs.currentIndex() == 4:
            self.add_sound(path)
        elif self.tabs.currentIndex() == 3 or len(paths) > 1:
            self.tabs.setCurrentIndex(3)
            self.import_loop(paths)
        else:
            self.tabs.setCurrentIndex(2)
            self.add_image(path=path)
        event.acceptProposedAction()

    def closeEvent(self, event):
        if self.confirm():
            self.end_session()
            self.stop_sound()
            self.recover_timer.stop()
            self.timer.stop()
            self.tmp.cleanup()
            event.accept()
        else:
            event.ignore()


def application():
    app = QApplication(sys.argv[:1])
    app.setApplicationName("RiftWii Theme Studio")
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in ((QPalette.Window, "#151922"), (QPalette.Button, "#2b3342"),
                        (QPalette.Base, "#151922"), (QPalette.Text, "#e9efff"),
                        (QPalette.WindowText, "#e9efff"), (QPalette.ButtonText, "#e9efff"),
                        (QPalette.Highlight, "#375483"), (QPalette.HighlightedText, "#ffffff")):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app


def self_test(app):
    """Exercise the shipped interpreter, Windows plugins, assets and codec in isolation."""
    problems = []
    sys.excepthook = lambda kind, error, tb: problems.append(str(error))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        w = Studio(root/"recovery.rws")
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        app.processEvents()
        assert not w.windowIcon().isNull()
        assert len(SIZES) == 105 and len(w.colors) == 33
        for image_name in SIZES:
            assert w.scene.image(image_name).size == SIZES[image_name]
        for name in PRESETS:
            w.start(Theme.preset(name))
            for i, page in enumerate(SCENES):
                w.select_page(page)
                w.format.setCurrentIndex(i%2)
                app.processEvents()
                assert w.picture.width == (856 if i%2 == 0 else 640)
        panel = connections.Connections(w)
        assert panel.tabs.count() == 4
        panel.deleteLater()
        seed = w.current
        w.begin_session(True)
        remote.check_controller(w.api.pairing(), app)
        assert w.current.values["accent"] == "#13C7AA"
        w.undo.click()
        assert w.current == seed
        w.end_session()
        addons.workspace(seed, root/"handoff")
        assert (root/"handoff"/"proposal.json").exists()
        _, draft, changes = addons.propose(seed, DATA/"addons/Lagoon.json")
        assert changes
        w.apply(draft)
        w.undo.click()
        assert w.current == seed
        addons.publish(seed, root/"style.rwaddon")
        assert addons.propose(seed, root/"style.rwaddon")[1] == seed
        assert media.open_photo(DATA/"studio.svg").width > 0
        w.change("accent", "#02AF9D")
        w.undo.click()
        w.redo.click()
        w.autosave()
        assert load(w.recovery)[0] == w.current
        w.select_hit("icon_gear.png")
        assert w.asset_key() == "icon_gear"
        w.asset("icon_gear.png", png(w.scene.image("icon_gear")))
        w.set_frames([png(media.fit(w.scene.image(k), (160,120))) for k in ("bar", "background")])
        w.fallback()
        w.add_sound(DATA/"themes/kit/sounds/click.wav")
        assert w.current.assets["music.ogg"].startswith(b"OggS")
        path = install(w.current, root, sd=True)
        assert load(path)[0] == w.current
        save_zip(w.current, root/"theme.zip")
        assert load(root/"theme.zip")[0] == w.current
        assert not problems, problems
        w.saved = w.current
        w.close()
    return 0


def main():
    app = application()
    if sys.argv[1:2] == ["--controller"]:
        return remote.run(app, sys.argv[2:] == ["--self-test"])
    if sys.argv[1:2] in (["--agent-workspace"], ["--check-addon"]):
        return addons.command(sys.argv[1:])
    if sys.argv[1:] == ["--self-test"]:
        try:
            return self_test(app)
        except Exception:
            if sys.stderr:
                traceback.print_exc()
            return 1
    def error(kind, exc, tb):
        if sys.stderr:
            traceback.print_exception(kind, exc, tb)
        box = QMessageBox()
        box.setWindowTitle("RiftWii Theme Studio")
        box.setTextFormat(Qt.PlainText)
        box.setText("Could not complete this action.\n\n"+(str(exc) or kind.__name__)[:800])
        box.exec()
    sys.excepthook = error
    window = Studio()
    window.show()
    if len(sys.argv) > 1:
        QTimer.singleShot(0, partial(window.open, sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
