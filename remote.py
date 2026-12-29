# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent palette controller. Only the public client talks to the editor."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit, QColorDialog

from studio_client import StudioClient
from widgets import btn, combo, label, row
from theme import DATA


def launch(code, check=False):
    args = [sys.executable]
    if not getattr(sys, "frozen", False):
        args.append(str(Path(__file__).with_name("studio.py")))
    args.append("--controller")
    if check:
        args.append("--self-test")
    # Keep credentials out of command lines, settings and logs.
    return subprocess.Popen(args, env={**os.environ, "RIFT_STUDIO_PAIR": code},
                            creationflags=subprocess.CREATE_NO_WINDOW)


class Controller(QWidget):
    def __init__(self, client):
        super().__init__()
        self.client = client
        self.doc = None
        self.sending = False
        self.key = None
        self.future = None
        self.next_read = 0
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.setWindowIcon(QIcon(str(DATA/"studio.ico")))
        self.setWindowTitle("RiftWii  ·  Palette controller")
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(12)
        self.title = label("Reading theme…", "brand")
        self.title.setWordWrap(True)
        box.addWidget(self.title)
        self.view = label("")
        self.view.setFixedSize(448, 252)
        self.view.setAlignment(Qt.AlignCenter)
        box.addWidget(self.view)
        self.slot = combo([])
        self.slot.currentIndexChanged.connect(self.select)
        self.field = QLineEdit()
        self.field.setMaxLength(9)
        self.field.setFixedWidth(108)
        self.field.textEdited.connect(self.swatch)
        self.field.returnPressed.connect(self.send)
        self.chip = btn("", self.pick, tip="Choose a color")
        self.chip.setFixedWidth(42)
        box.addLayout(row(self.slot, self.field, self.chip))
        self.message = label("Waiting for Studio…", "muted", True)
        self.message.setMinimumHeight(40)
        box.addWidget(self.message)
        self.submit = btn("Send for review", self.send, "primary")
        self.submit.setEnabled(False)
        box.addLayout(row(btn("Close", self.close), None, self.submit))
        self.timer = QTimer(self, interval=65)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()

    def swatch(self):
        tone = QColor(self.field.text()[:7])
        self.chip.setStyleSheet("background: "+tone.name()+";" if tone.isValid() else "")

    def select(self):
        if self.doc and self.slot.currentText():
            self.field.setText(self.doc["settings"][self.slot.currentText()])
            self.swatch()

    def pick(self):
        tone = QColorDialog.getColor(QColor(self.field.text()[:7]), self, "Choose a color")
        if tone.isValid():
            self.field.setText(tone.name().upper()+self.field.text()[7:])
            self.swatch()

    def send(self):
        if not self.submit.isEnabled():
            return
        # Queue behind an in-flight refresh using the last displayed revision.
        self.submit.setEnabled(False)
        self.sending = True
        self.message.setText("Sending edit…")
        args = {self.slot.currentText(): self.field.text().strip()}
        self.future = self.worker.submit(self.exchange, self.key, self.doc["revision"], args)

    def exchange(self, key, revision=None, settings=None):
        if revision:
            self.client.edit(revision, **settings)
        doc = self.client.project()
        updated = tuple(doc[k] for k in ("revision", "screen", "wide", "frame", "pointer"))
        image = self.client.preview() if key != updated else None
        return doc, updated, image

    def tick(self):
        if self.future is None:
            if time.monotonic() >= self.next_read:
                self.future = self.worker.submit(self.exchange, self.key)
            return
        if not self.future.done():
            return
        job, self.future = self.future, None
        sent, self.sending = self.sending, False
        self.next_read = time.monotonic()+.7
        try:
            doc, key, image = job.result()
        except ValueError as exc:
            self.message.setText(str(exc))
            self.submit.setEnabled(False)
            return
        except Exception:
            self.timer.stop()
            self.submit.setEnabled(False)
            self.message.setText("Connection closed. Reopen the controller from Studio.")
            QTimer.singleShot(2200, self.close)
            return
        changed = not self.doc or self.doc["revision"] != doc["revision"]
        first = self.doc is None
        was_pending = self.doc and self.doc["pending"]
        self.doc, self.key = doc, key
        if first:
            self.slot.addItems(doc["colors"])
            self.slot.setCurrentText("accent")
        if image:
            preview = QPixmap()
            if preview.loadFromData(image, "PNG"):
                self.view.setPixmap(preview.scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if changed or (was_pending and not doc["pending"]):
            self.select()
        self.title.setText(doc["settings"]["name"]+"  ·  "+doc["screen"])
        self.submit.setText("Apply in Studio" if doc["editable"] else "Send for review")
        self.submit.setEnabled(not doc["pending"])
        if doc["pending"]:
            self.message.setText("In Studio, choose Review edit and open the pending change.")
        elif sent or changed or was_pending or not self.message.text():
            self.message.setText("Live edits are on. Undo in Studio with Ctrl+Z." if doc["editable"] else
                                 "Studio will ask you to review changes before applying them.")

    def closeEvent(self, event):
        self.timer.stop()
        self.worker.shutdown(wait=False, cancel_futures=True)
        event.accept()


def run(app, check=False):
    code = os.environ.pop("RIFT_STUDIO_PAIR", "")
    if not code:
        return 2
    controller = Controller(StudioClient(code))
    if not check:
        controller.show()
        return app.exec()
    # The editor's packaged self-test launches this child with a temporary theme.
    controller.setAttribute(Qt.WA_DontShowOnScreen)
    controller.show()
    deadline = time.monotonic()+30
    sent = False
    while time.monotonic() < deadline:
        app.processEvents()
        if controller.submit.isEnabled():
            if not sent:
                assert controller.view.pixmap() and controller.doc["editable"]
                controller.field.setText("#13C7AA")
                controller.submit.click()
                sent = True
            elif controller.doc["settings"]["accent"] == "#13C7AA":
                controller.close()
                return 0
        time.sleep(.01)
    controller.close()
    return 1


def check_controller(code, app):
    process = launch(code, check=True)
    deadline = time.monotonic()+120
    while process.poll() is None:
        app.processEvents()
        if time.monotonic() > deadline:
            process.kill()
            process.wait()
            raise TimeoutError("The controller did not reply.")
        time.sleep(.01)
    if process.returncode:
        raise RuntimeError("The palette controller could not change the test theme.")
