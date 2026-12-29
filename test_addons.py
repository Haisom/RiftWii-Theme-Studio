# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise Studio's local handoff and data-only add-on interface."""
from pathlib import Path
import json
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PySide6.QtCore import QMimeData, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import addons
import connections
from scene import Scene
import media
from studio import Studio, application
from theme import DATA, SIZES, Theme, load, save_zip, png


class AddonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.folder = Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.obj = Theme.preset("Midnight")
        self.path = self.folder/"proposal.json"

    def proposal(self, **keys):
        obj = {"format": addons.FORMAT, "name": "Example", **keys}
        self.path.write_bytes(addons.encode(obj))
        return addons.propose(self.obj, self.path)

    def test_palette_round_trip(self):
        dest = self.folder/"colors.rwaddon"
        addons.publish(self.obj, dest, True)
        prev = Theme.preset("Bookshelf")
        obj, new, changes = addons.propose(prev, dest)
        self.assertGreater(len(changes), 10)
        self.assertEqual(new.assets, prev.assets)
        self.assertEqual(new.values["name"], "Bookshelf")
        self.assertEqual(new.values["ink"], self.obj.values["ink"])

    def test_complete_style(self):
        source = Theme.preset("Indigo")
        dest = self.folder/"style.rwaddon"
        addons.publish(source, dest)
        _, new, changes = addons.propose(Theme.preset("Bookshelf"), dest)
        self.assertEqual(new.values["home_menu"], "wii")
        self.assertIn("bar_wide.png", new.assets)
        self.assertNotIn("shelf.png", new.assets)
        self.assertEqual(Scene(source).render("Covers", True).tobytes(), Scene(new).render("Covers", True).tobytes())

    def test_review_and_undo(self):
        w = Studio(self.folder/"test.rws")
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        self.app.processEvents()
        initial = w.current
        path = DATA/"addons/Blackberry.json"
        QTimer.singleShot(100, lambda: self.app.activeModalWidget().reject())
        connections.review(w, path)
        self.assertEqual(w.current, initial)
        QTimer.singleShot(100, lambda: self.app.activeModalWidget().accept())
        connections.review(w, path)
        self.assertNotEqual(w.current, initial)
        self.assertEqual(len(w.past), 1)
        w.undo.click()
        self.assertEqual(w.current, initial)
        w.close()

    def test_agent(self):
        handoff = addons.workspace(self.obj, self.folder/"agent")
        self.assertEqual(len(json.loads((handoff/"snapshot.json").read_text())["image_sizes"]), 105)
        path = handoff/"proposal.json"
        proposal = json.loads(path.read_text())
        proposal["settings"] = {"accent": "#0088aaff", "gloss": True}
        proposal["files"] = ["tile.png"]
        (handoff/"assets/tile.png").write_bytes(png(Scene(self.obj).image("tile")))
        path.write_bytes(addons.encode(proposal))
        _, updated, changes = addons.propose(self.obj, path)
        self.assertEqual(updated.values["accent"], "#0088AA")
        self.assertIn("tile.png", updated.assets)
        self.assertNotIn("tile.png", self.obj.assets)
        with self.assertRaisesRegex(ValueError, "changed"):
            addons.propose(updated, path)
        with self.assertRaises(FileExistsError):
            addons.workspace(updated, handoff)

    def test_command(self):
        path = self.folder/"project.rws"
        save_zip(self.obj, path)
        folder = self.folder/"agent"
        result = self.folder/"report"
        self.assertEqual(addons.command(["--agent-workspace",path,folder]), 0)
        self.assertEqual(addons.command(["--check-addon",path,DATA/"addons/Lagoon.json",result]), 0)
        self.assertTrue(json.loads((result/"report.json").read_bytes())["valid"])
        self.assertTrue((result/"preview.png").is_file())
        self.assertEqual(addons.command(["--check-addon",path,self.path,result]), 2)
        self.assertEqual(addons.command(["--check-addon",path,self.path,self.folder/"bad"]), 1)

    def test_malformed(self):
        for fields in ({"files":["../boot.dol"]}, {"command":"run"}, {"settings":{"fps":999999999}},
                       {"settings":{"accent":"#cccc"}}, {"settings":{"gloss":"yes"}},
                       {"settings":{"name":"name\n[theme]"}}, {"remove":["license"]},
                       {"settings":{"frames":2}}, {"files":["click.wav", "click.wav"]}):
            with self.assertRaises(ValueError):
                self.proposal(**fields)
        with self.assertRaises(ValueError):
            addons.manifest(b'{"name":"one","name":"two"}')

    def test_member_mismatch(self):
        target = self.folder/"bad.rwaddon"
        with zipfile.ZipFile(target, "w") as z:
            z.writestr("addon.json",(DATA/"addons/Lagoon.json").read_bytes())
            z.writestr("assets/../bad.exe",b"unsupported")
        with self.assertRaises(ValueError):
            addons.propose(self.obj, target)

    def test_transparent_clipboard(self):
        src = QImage(96, 32, QImage.Format_RGBA8888)
        src.fill(0x00800000)
        mime = QMimeData()
        mime.setImageData(src)
        self.assertEqual(connections.clipboard_artwork(mime, (96,32)).getpixel((0,0))[3], 0)
        vector = QMimeData()
        vector.setText('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#44aaff"/></svg>')
        self.assertEqual(connections.clipboard_artwork(vector, (100,100)).getpixel((10,10)), (68,170,255,255))
        with self.assertRaises(ValueError):
            addons.vector(b'<svg><image href="https://example.com"/></svg>',(70,70))

    def test_photoshop_composite(self):
        # Minimal flattened RGB PSD with three solid channels.
        path = self.folder/"layers.psd"
        path.write_bytes(struct.pack(">4sH6xHIIHHIIIH", b"8BPS",1,3,6,8,8,3,0,0,0,0)
                         +bytes([15])*48+bytes([144])*48+bytes([250])*48)
        self.assertEqual(media.open_photo(path).getpixel((3,2)), (15,144,250,255))

    def test_tool_argument_list(self):
        path = self.folder/"User Editor.exe"
        path.touch()
        file = self.folder/"working file.png"
        self.assertEqual(connections.tool_command(path,file),[str(path), str(file)])
        with self.assertRaises(ValueError):
            connections.tool_command(file, path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
