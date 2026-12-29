# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Creator applications, clipboard exchange and previewable add-on proposals."""
from __future__ import annotations

from pathlib import Path
import os
import subprocess
import time

from PySide6.QtCore import Qt, QSettings, QMimeData
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QHBoxLayout, QWidget,
    QTabWidget, QFileDialog, QPlainTextEdit, QCheckBox, QFormLayout)

import addons
import remote
from theme import DATA, SIZES, png
from scene import Scene, SCENES
from widgets import label, btn, combo, row, pix, Crop, Dialog
import media


def tool_command(exe, file):
    target = Path(exe)
    if not target.is_absolute() or not target.is_file() or target.suffix.lower() != ".exe":
        raise ValueError("Choose a trusted Windows application (.exe) first.")
    return [str(target), str(file.resolve())]


def clipboard_artwork(mime, size):
    if mime.hasImage():
        im = mime.imageData()
        return addons.from_qimage(im.toImage() if hasattr(im, "toImage") else im)
    if mime.hasFormat("image/svg+xml"):
        return addons.vector(bytes(mime.data("image/svg+xml")), size)
    if mime.hasText() and mime.text().lstrip().startswith(("<svg", "<?xml")):
        return addons.vector(mime.text().encode(), size)
    raise ValueError("Copy a selection as PNG or SVG first, or use Import artwork.")


class Review(Dialog):
    def __init__(self, owner, obj, candidate, changes):
        super().__init__(owner, "Review add-on")
        self.owner = owner
        self.draft = Scene(candidate)
        self.original = Scene(owner.current)
        self.scene = combo(SCENES)
        self.scene.setCurrentText(owner.page)
        self.before = QCheckBox("Show original")
        self.form.addRow(label(obj["name"]+("  ·  "+obj["author"] if obj.get("author") else ""), "heading", True))
        if obj.get("description"):
            self.form.addRow(label(obj["description"], "muted", True))
        self.form.addRow(row(self.scene, None, self.before))
        self.viewport = label("")
        self.viewport.setFixedSize(535, 300)
        self.viewport.setAlignment(Qt.AlignCenter)
        self.form.addRow(self.viewport)
        diff = QPlainTextEdit()
        diff.setReadOnly(True)
        diff.setFixedHeight(103)
        diff.setPlainText("\n".join(changes))
        self.form.addRow(diff)
        self.actions(f"Apply {len(changes)} change"+("s" if len(changes) != 1 else ""))
        self.scene.currentIndexChanged.connect(self.redraw)
        self.before.toggled.connect(self.redraw)
        self.redraw()

    def redraw(self):
        scene = self.original if self.before.isChecked() else self.draft
        image = scene.render(self.scene.currentText(), self.owner.wide, pointer=self.owner.pointer.isChecked())
        self.viewport.setPixmap(pix(image).scaled(535, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))


def review(owner, path):
    owner.finish_edit()
    obj, candidate, changes = addons.propose(owner.current, path)
    if not changes:
        owner.info("No changes", "The theme already matches this proposal.")
        return
    popup = Review(owner, obj, candidate, changes)
    if popup.exec():
        owner.apply(candidate)
        owner.select_page(popup.scene.currentText())
    popup.deleteLater()


class Connections(QDialog):
    def __init__(self, owner, initial=0):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("Integrations")
        self.setMinimumWidth(502)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 17, 20, 17)
        box.addWidget(label("Integrations", "brand"))
        self.tabs = QTabWidget()
        box.addWidget(self.tabs)
        self.live_page()
        self.addons_page()
        self.design_page()
        self.agent_page()
        self.tabs.setCurrentIndex(initial)
        box.addLayout(row(None, btn("Done", self.accept)))

    def page(self, name):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setSpacing(12)
        self.tabs.addTab(widget, name)
        return box

    def live_page(self):
        page = self.page("Live API")
        self.state = label("", "heading")
        page.addWidget(self.state)
        page.addWidget(label("Connect a tool on this PC to the current theme. It can read the settings, artwork and preview. Access ends when you disconnect, change projects or exit Studio.", "muted", True))
        self.direct = QCheckBox("Allow live edits without review for this session")
        page.addWidget(self.direct)
        self.control = btn("Open palette controller", self.launch, "primary")
        self.review = btn("Review pending edit…", self.review_pending, "primary")
        page.addWidget(self.review)
        page.addWidget(self.control)
        page.addWidget(label("Connect another tool", "heading"))
        page.addWidget(label("Start the API, then copy the private pairing code into a trusted local tool. Close this window before sending changes. Copying replaces your clipboard.", "muted", True))
        self.start_api = btn("Start API", self.begin)
        self.copy_code = btn("Copy pairing code", self.copy)
        self.stop_api = btn("Disconnect", self.stop)
        page.addLayout(row(self.start_api, self.copy_code, self.stop_api))
        self.note = label("", "muted", True)
        page.addWidget(self.note)
        page.addStretch()
        self.update_state()

    def update_state(self):
        link = self.owner.api
        self.direct.setChecked(bool(link and link.editable))
        self.direct.setEnabled(link is None)
        self.start_api.setVisible(link is None)
        self.copy_code.setEnabled(link is not None)
        self.stop_api.setEnabled(link is not None)
        self.review.setVisible(bool(link and link.pending))
        if link:
            self.state.setText("Live edits enabled" if link.editable else "Review before applying")
            self.note.setText("Disconnect to change permissions. You can undo each applied edit in Studio.")
        else:
            self.state.setText("Local connection is off")
            self.note.setText("The controller starts the API automatically. You review each edit by default.")

    def begin(self):
        try:
            self.owner.begin_session(self.direct.isChecked())
        except OSError as exc:
            self.note.setText("Could not start the local connection. "+str(exc))
            return
        self.update_state()

    def stop(self):
        self.owner.end_session()
        self.update_state()

    def copy(self):
        QApplication.clipboard().setText(self.owner.api.pairing())
        self.note.setText("Pairing code copied. Keep it private. Disconnect to expire it.")

    def launch(self):
        if not self.owner.api:
            self.begin()
        if self.owner.api:
            try:
                remote.launch(self.owner.api.pairing())
            except OSError as exc:
                self.note.setText("Could not open the controller. "+str(exc))
                return
            self.accept()

    def review_pending(self):
        link = self.owner.api
        candidate = link.pending
        if not candidate:
            self.update_state()
            return
        changes = addons.differences(self.owner.current, candidate)
        popup = Review(self.owner, {"name": "Local tool"}, candidate, changes)
        popup.setWindowTitle("Review local edit")
        if popup.exec() and link.pending is candidate:
            self.owner.apply(candidate)
            self.owner.select_page(popup.scene.currentText())
        popup.deleteLater()
        link.pending = None
        self.owner.integration.setText("API connected")
        self.accept()

    def addons_page(self):
        page = self.page("Style packs")
        page.addWidget(label("Try a color pack", "heading"))
        self.samples = combo(["Lagoon", "Sunrise", "Blackberry"])
        page.addLayout(row(self.samples, btn("Preview…", self.sample)))
        page.addWidget(label("Open a .rwaddon archive or a local JSON proposal. Inspect every change before applying it. Ctrl+Z undoes the entire change.", "muted", True))
        page.addWidget(btn("Open add-on or proposal…", self.open_pack, "primary"))
        page.addWidget(label("Share your design", "heading"))
        page.addWidget(label("A palette changes only the colors. A full style also replaces settings and media, keeping the recipient’s theme name and author. Only share assets you have permission to distribute.", "muted", True))
        page.addLayout(row(btn("Save palette…", lambda: self.package(True)),
                           btn("Save full style…", lambda: self.package(False))))
        page.addStretch()

    def sample(self):
        self.accept()
        review(self.owner, DATA/"addons"/(self.samples.currentText()+".json"))

    def open_pack(self):
        file = QFileDialog.getOpenFileName(self, "Review a proposal", "",
                    "Studio add-ons (*.rwaddon *.json)")[0]
        if file:
            self.accept()
            review(self.owner, file)

    def package(self, palette):
        name = self.owner.slug()+("-Palette" if palette else "-Style")+".rwaddon"
        file = QFileDialog.getSaveFileName(self, "Save add-on", name, "Studio add-on (*.rwaddon)")[0]
        if file:
            if Path(file).suffix.lower() != ".rwaddon":
                raise ValueError("Use the .rwaddon extension.")
            addons.publish(self.owner.current, file, palette)
            self.owner.info("Add-on saved", file)

    def design_page(self):
        page = self.page("Design tools")
        self.slot = combo(list(SIZES))
        self.slot.setMaxVisibleItems(12)
        self.slot.setCurrentText(self.owner.asset_key() or "background")
        page.addLayout(row(label("Artwork"), self.slot))
        self.details = label("", "muted")
        page.addWidget(self.details)
        self.slot.currentIndexChanged.connect(self.describe)
        self.describe()
        page.addWidget(label("Figma, Photoshop and Illustrator", "heading"))
        page.addWidget(label("Copy this slot and paste into your editor. Copy the finished selection as PNG or SVG, then paste it back here. Layered PSD files need a merged preview.", "muted", True))
        page.addLayout(row(btn("Copy artwork", self.copy), btn("Paste artwork…", self.paste, "primary"),
                           btn("Import file…", self.file)))
        page.addWidget(label("Open a working copy", "heading"))
        self.tool = combo(["Photoshop", "Illustrator", "Other editor"])
        self.profile = QSettings("RiftWii Theme Studio", "Desktop tools")
        self.tool.currentIndexChanged.connect(self.profile_info)
        page.addLayout(row(self.tool, btn("Choose app…", self.choose), btn("Open PNG", self.launch)))
        self.location = label("", "muted", True)
        page.addWidget(self.location)
        self.profile_info()
        page.addWidget(label("Save the PNG in your editor and choose Reload. Working copies stay in your local Studio folder. Add-ons cannot launch applications.", "muted", True))
        page.addLayout(row(btn("Show working folder", self.folder), btn("Reload PNG…", self.reload)))
        page.addStretch()

    def describe(self):
        key = self.slot.currentText()
        w, h = SIZES[key]
        self.details.setText(f"{key}.png   ·   {w} × {h} px")

    def profile_info(self):
        path = self.profile.value(self.tool.currentText(), "")
        self.location.setText(Path(path).name if path else "Choose the installed application you trust.")
        self.location.setToolTip(path)

    def choose(self):
        exe = QFileDialog.getOpenFileName(self, "Choose your installed editor", "",
                                         "Windows program (*.exe)")[0]
        if exe:
            tool_command(exe, Path("example.png"))
            self.profile.setValue(self.tool.currentText(), exe)
            self.profile.sync()
            self.profile_info()

    def workdir(self):
        if not self.owner.design_folder:
            self.owner.design_folder = (self.owner.recovery.parent/"Working copies"/
                                        (self.owner.slug()+"-"+str(time.time_ns())))
        result = self.owner.design_folder
        result.mkdir(parents=True, exist_ok=True)
        return result

    def folder(self):
        os.startfile(str(self.workdir()))

    def launch(self):
        key = self.slot.currentText()
        exe = self.profile.value(self.tool.currentText(), "")
        if not exe:
            self.choose()
            exe = self.profile.value(self.tool.currentText(), "")
            if not exe:
                return
        file = self.workdir()/(key+".png")
        if not file.exists():
            with file.open("xb") as stream:
                stream.write(png(self.owner.scene.image(key)))
        subprocess.Popen(tool_command(exe, file), shell=False)
        self.location.setText("Editing "+file.name+"   ·   Save a PNG and reload it here.")

    def reload(self):
        file = self.workdir()/(self.slot.currentText()+".png")
        if not file.is_file():
            raise ValueError("Open a working PNG or import your exported design first.")
        self.adjust(media.open_photo(file))

    def copy(self):
        key = self.slot.currentText()
        image = self.owner.scene.image(key)
        mime = QMimeData()
        raw = png(image)
        mime.setImageData(QImage.fromData(raw, "PNG"))
        mime.setData("image/png", raw)
        QApplication.clipboard().setMimeData(mime)
        self.details.setText(key+".png copied to the clipboard.")

    def paste(self):
        mime = QApplication.clipboard().mimeData()
        if not mime:
            raise ValueError("Copy a design first.")
        self.adjust(clipboard_artwork(mime, SIZES[self.slot.currentText()]))

    def file(self):
        path = QFileDialog.getOpenFileName(self, "Import design", "",
                 "Artwork (*.psd *.svg *.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.gif)")[0]
        if path:
            self.adjust(media.open_photo(path, SIZES[self.slot.currentText()]))

    def adjust(self, image):
        key = self.slot.currentText()
        dialog = Crop(self, image, key, SIZES[key])
        if dialog.exec():
            self.owner.asset(key+".png", png(dialog.result))
            self.owner.select_hit(key+".png")
            self.accept()
        dialog.deleteLater()

    def agent_page(self):
        page = self.page("AI agents")
        page.addWidget(label("Work with a local agent", "heading"))
        page.addWidget(label("1   Create a folder containing a preview, current settings, slot sizes, agent instructions and an empty proposal. It contains no login data.", "muted", True))
        page.addWidget(btn("Create agent workspace…", self.share, "primary"))
        page.addWidget(label("2   Give that folder to your chosen agent. Ask it to follow AGENTS.md and write the changes into proposal.json. Studio never sends files to an AI provider.", "muted", True))
        page.addWidget(label("3   Review the proposed changes. Studio checks that the original project still matches this handoff.", "muted", True))
        page.addWidget(btn("Review proposal…", self.open_pack))
        self.last = label("", "muted", True)
        self.last.setTextInteractionFlags(Qt.TextSelectableByMouse)
        page.addWidget(self.last)
        page.addStretch()

    def share(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a parent folder for the agent workspace")
        if folder:
            path = Path(folder)/(self.owner.slug()+"-workspace-"+time.strftime("%Y%m%d-%H%M%S"))
            addons.workspace(self.owner.current, path, self.owner.page, self.owner.wide)
            self.last.setText(str(path))
