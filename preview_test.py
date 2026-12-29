# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture the actual Qt widgets without changing the user's desktop."""
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from studio import application, Studio
from remote import Controller
from studio_client import StudioClient
import time
from connections import Connections, Review
from addons import propose
from theme import DATA
from theme import Theme, SIZES
from scene import SCENES

def capture():
    app = application()
    errors = []
    sys.excepthook = lambda t,e,b: errors.append(e)
    out = Path(".run")
    out.mkdir(exist_ok=True)
    w = Studio(out/"preview-backup.rws")
    w.resize(1320, 775)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()

    def snap(filename):
        app.processEvents()
        if errors:
            raise errors[0]
        assert w.grab().scaledToWidth(w.width(), Qt.SmoothTransformation).save(str(out / (filename+".png")))

    snap("studio")
    d = Connections(w, 2)
    d.setAttribute(Qt.WA_DontShowOnScreen)
    d.show()
    app.processEvents()
    assert d.grab().scaledToWidth(d.width(),Qt.SmoothTransformation).save(str(out/"design-tools.png"))
    d.tabs.setCurrentIndex(0)
    app.processEvents()
    assert d.grab().scaledToWidth(d.width(),Qt.SmoothTransformation).save(str(out/"integrations.png"))
    d.close()
    w.begin_session(True)
    controller = Controller(StudioClient(w.api.pairing()))
    controller.setAttribute(Qt.WA_DontShowOnScreen)
    controller.show()
    limit = time.monotonic()+20
    while not controller.submit.isEnabled():
        app.processEvents()
        if time.monotonic() > limit:
            raise RuntimeError("The controller did not load the current preview.")
        time.sleep(.02)
    app.processEvents()
    assert controller.grab().scaledToWidth(controller.width(),Qt.SmoothTransformation).save(str(out/"controller.png"))
    controller.close()
    w.end_session()
    popup = Review(w, *propose(w.current, DATA/"addons/Blackberry.json"))
    popup.setAttribute(Qt.WA_DontShowOnScreen)
    popup.show()
    app.processEvents()
    assert popup.grab().scaledToWidth(popup.width(),Qt.SmoothTransformation).save(str(out/"review.png"))
    popup.close()
    w.start(Theme.preset("Indigo"))
    w.select_page("Game details")
    w.select_hit("icon_gear.png")
    snap("inspector")
    w.resize(1024, 625)
    w.start(Theme.preset("Bookshelf"))
    w.select_page("Bookshelf")
    w.tabs.setCurrentIndex(3)
    w.format.setCurrentIndex(1)
    snap("small")
    w.close()
    print("Rendered all editor sizes.")


if __name__ == "__main__":
    capture()
