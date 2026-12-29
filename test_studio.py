# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run offline. Only the loopback interface and disposable files are used."""
import io
import os
import sys
import tempfile
import threading
import unittest
import wave
import zipfile
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtWidgets import QApplication, QColorDialog
from PySide6.QtTest import QTest

import theme as t
import media
from scene import Scene, SCENES
from studio import application, Studio, qcolor, hexcolor
from widgets import Crop, background


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.obj = t.Theme.preset()


class Model(Local):
    def test_native_schema(self):
        self.assertEqual(len(t.COLORS), 33)
        self.assertEqual(len(t.SIZES), 105)
        for k, size in t.SIZES.items():
            self.assertEqual(t.painted(t.DEFAULT, k).size, size)
        self.assertEqual(t.parse(t.ini(t.DEFAULT)), (t.DEFAULT, []))

    def test_all_values(self):
        self.obj.values.update(name="João", author="作者", corners=1.75, home_menu="ios6",
                               cover_frames=True, gloss=True, shelf_grain=True, stripes=False)
        for i, key in enumerate(t.COLORS):
            self.obj.values[key] = "#AABBCC%02X" % i
        self.assertEqual(t.parse(t.ini(self.obj.values)), (self.obj.values, []))
        self.assertEqual(hexcolor(qcolor("#12345678")), "#12345678")
        self.assertTrue(t.parse(b"[colors]\nink=oops")[1])

    def test_real_templates(self):
        for name in t.PRESETS:
            obj = t.Theme.preset(name)
            target = self.tmp/(name+".zip")
            t.save_zip(obj, target)
            self.assertEqual(t.load(target), (obj, []))
            folder = t.install(obj, self.tmp, True)
            self.assertEqual(t.load(folder/"theme.ini"), (obj, []))
            with self.assertRaises(FileExistsError):
                t.install(obj, self.tmp, True)
            self.assertEqual(t.load(folder), (obj, []))

    def test_reject_wrong_image(self):
        self.obj.assets["tile.png"] = t.png(Image.new("RGB", (30, 30)))
        with self.assertRaisesRegex(ValueError, "140"):
            self.obj.verified()

    def test_keep_prior_zip_after_failed_export(self):
        path = self.tmp/"previous.zip"
        t.save_zip(self.obj, path)
        before = path.read_bytes()
        self.obj.assets["bar.png"] = t.png(Image.new("RGB", (8, 8)))
        with self.assertRaises(ValueError):
            t.save_zip(self.obj, path)
        self.assertEqual(before, path.read_bytes())

    def test_too_many_or_oversized_assets(self):
        self.obj.values["name"] = "Example"
        self.obj.assets = {key+".png": b"x"*(2*t.MIB) for key in list(t.SIZES)[:13]}
        self.assertTrue(any("24 MiB" in error for error in self.obj.issues()[0]))

    def test_zip_skip_unrelated_files(self):
        path = self.tmp/"old.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("example/theme.ini", t.ini(self.obj.values))
            z.writestr("example/local.log", b"private")
        obj, notes = t.load(path)
        self.assertTrue(notes)
        self.assertNotIn("local.log", obj.verified())

    def test_safe_path(self):
        for s in ("../A/B", "NUL", "default", "COM1", "ð", "A:\nB", ".."):
            out = t.folder_name(s)
            self.assertRegex(out, "^[a-zA-Z0-9_-]+$")
            self.assertNotIn(out.lower(), ["default", "nul", "com1"])

    def test_zip_safety(self):
        target = self.tmp/"bad.zip"
        for path in ("../tile.png", "nested/dir/notgood", "X:\\theme.ini", "two/theme.ini",
                     "valid/Theme.INI", "valid/../file", "/abs"):
            with zipfile.ZipFile(target, "w") as z:
                z.writestr("valid/theme.ini", b"[theme]\nname = Test")
                z.writestr(path, b"no")
            with self.assertRaises(ValueError):
                t.load(target)
        self.assertEqual(len(list(self.tmp.iterdir())), 1)

    def test_limits(self):
        self.obj.values.update(name="é"*33)
        self.assertTrue(self.obj.issues()[0])
        self.obj.values.update(name="Fine")
        self.obj.assets["music.ogg"] = b"x"*(6*t.MIB+1)
        self.assertTrue(self.obj.issues()[0])
        self.obj.assets = {"tile.png": b"x"*(2*t.MIB+1)}
        self.assertTrue(self.obj.issues()[0])
        self.obj.assets = {"bad-key.txt": b"x"}
        with self.assertRaises(ValueError):
            self.obj.verified()

    def test_scenes_and_hits(self):
        for name in t.PRESETS:
            scene = Scene(t.Theme.preset(name))
            for page in SCENES:
                for w in (True, False):
                    im = scene.render(page, w, pointer=True)
                    self.assertEqual(im.size, (856 if w else 640, 480))
                    self.assertGreater(len(scene.hits), 7)
                    for box, key in scene.hits:
                        self.assertTrue(key in t.DEFAULT or key[:-4] in t.SIZES)

    def test_import_precedence(self):
        self.obj.assets["background.png"] = t.png(Image.new("RGBA", (640,480), "#f01234"))
        self.obj.assets["background_wide.png"] = t.png(Image.new("RGBA", (856,480), "#777777"))
        self.obj.assets["background_plain.png"] = t.png(Image.new("RGBA", (640,480), "#111111"))
        scene = Scene(self.obj)
        self.assertEqual(scene.render("Covers", False).getpixel((0, 0)), (240, 18, 52))
        self.assertEqual(scene.render("Covers", True).getpixel((0, 0)), (119,)*3)
        self.assertEqual(scene.render("Settings", True).getpixel((0, 100)), (17,)*3)


class Conversion(Local):
    def test_images(self):
        im = Image.new("RGBA", (300, 600), (55, 65, 75, 255))
        for mode in ("Crop", "Fit", "Stretch"):
            result = media.fit(im, (856, 480), mode, 12, 30, 110, 50)
            self.assertEqual(result.size, (856,480))
            self.assertLessEqual(result.getextrema()[3][1], 128)
        self.assertEqual(media.fit(im, (400,400), "Fit").getpixel((0,0))[3], 0)

    def test_loop_budget(self):
        for wide in (False, True):
            for n in range(2, 61):
                w,h = media.loop_size(n, wide, 856)
                self.assertEqual((w%4, h%4), (0, 0))
                self.assertLessEqual(n*w*h*2, 4*t.MIB)
        media.set_loop(self.obj, [t.png(Image.new("RGB", (856,480)))]*7, 20)
        self.assertTrue(self.obj.issues()[0])
        media.set_loop(self.obj, [], 20)
        self.assertFalse(self.obj.issues()[0])

    def test_animation(self):
        src = self.tmp/"colors.gif"
        ims = [Image.new("RGB", (170,120), color) for color in ("red", "teal", "yellow")]
        ims[0].save(src, save_all=True, append_images=ims[1:], duration=200, loop=0)
        frames = media.frames([src], True, 480, 10, 60)
        self.assertEqual(len(frames), 6)
        self.assertEqual(len(set(frames)), 3)
        media.set_loop(self.obj, frames, 10)
        self.obj.verified()
        self.assertEqual(Scene(self.obj).render("Covers", True).getpixel((1,1)), (255,0,0))
        del self.obj.assets["backdrop_01.png"]
        self.assertTrue(self.obj.issues()[0])

    def test_sequence_and_video(self):
        files = []
        for n in (10, 2, 1):
            path = self.tmp/f"f{n}.png"
            Image.new("RGB", (140,100), (n,0,0)).save(path)
            files.append(path)
        frames = media.frames(files, False, 480, 12, 60)
        self.assertEqual([t.picture(b).getpixel((0,0))[0] for b in frames], [1,2,10])
        video = self.tmp/"clip.mp4"
        media.run(["-framerate","2","-i",str(self.tmp/"f%d.png"),"-pix_fmt","yuv420p",str(video)])
        self.assertGreaterEqual(len(media.frames([video], True, 480, 4, 8)), 2)

    def test_audio(self):
        source = t.DATA/"themes/kit/sounds/home_open.wav"
        path = self.tmp/"sound.m4a"
        media.run(["-i",str(source),"-c:a","aac",str(path)])
        raw = media.audio(path, "music.ogg")
        self.assertLess(len(raw), 6000000)
        self.assertIn(b"vorbis",raw[:80])
        self.obj.assets["music.ogg"] = raw
        media.audition(raw, self.tmp/"preview.wav")
        for k in t.AUDIO[1:]:
            self.obj.assets[k] = media.audio(path, k, 0, .11, 65)
            with wave.open(io.BytesIO(self.obj.assets[k])) as wave_file:
                self.assertLessEqual(wave_file.getnframes(), 4852)
        self.obj.verified()
        with self.assertRaises(ValueError):
            t.check_sound("music.ogg", b"Opus")

    def test_invalid_media(self):
        bad = self.tmp/"file.m4a"
        bad.write_bytes(b"Not AAC")
        with self.assertRaises(ValueError):
            media.audio(bad, "music.ogg")


class Integration(Local):
    def test_local_ftp(self):
        from pyftpdlib.authorizers import DummyAuthorizer
        from pyftpdlib.handlers import FTPHandler
        from pyftpdlib.servers import FTPServer
        class Handler(FTPHandler):
            authorizer = DummyAuthorizer()
        import secrets
        password = secrets.token_hex(8)
        (self.tmp/"sd").mkdir()
        Handler.authorizer.add_user("studio", password, str(self.tmp), perm="elrmw")
        server = FTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, args=(.04,), daemon=True)
        thread.start()
        try:
            changes = []
            def progress(n, label):
                changes.append((n,label))
            obj = t.Theme.preset("Indigo")
            args = (obj, "127.0.0.1", server.socket.getsockname()[1], "studio", password, progress)
            dest = t.upload(*args)
            self.assertEqual(t.load(self.tmp/dest.lstrip("/")), (obj, []))
            self.assertEqual(changes[-1], (100, "theme.ini"))
            with self.assertRaises(FileExistsError):
                t.upload(*args)
        finally:
            server.close_all()
            thread.join(2)

    def test_editor(self):
        global APP
        APP = QApplication.instance() or application()
        w = Studio(self.tmp/"recovery.rws")
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        APP.processEvents()
        try:
            self.assertEqual(w.images.count(), 105)
            w.change("accent", "#BB4422")
            self.assertTrue(w.dirty)
            w.undo.click()
            self.assertEqual(w.current, w.saved)
            w.redo.click()
            w.autosave()
            self.assertEqual(t.load(w.recovery)[0], w.current)
            w.tabs.setCurrentIndex(0)
            name_field = w.meta["name"]
            name_field.setFocus()
            name_field.setText("Studio QA")
            name_field.editingFinished.emit()
            self.assertEqual(w.current.values["name"], "Studio QA")
            w.project = self.tmp/"work.rws"
            w.save()
            self.assertEqual(t.load(w.project)[0], w.current)
            for button in w.nav.values():
                button.click()
                APP.processEvents()
            w.format.setCurrentIndex(1)
            self.assertEqual(w.picture.size, (640,480))
            w.select_page("Covers")
            APP.processEvents()
            pos = w.canvas.area.topLeft()+QPoint(3, 3)
            QTest.mouseClick(w.canvas, Qt.LeftButton, Qt.NoModifier, pos)
            self.assertEqual(w.asset_key(), "background")
            self.assertEqual(w.tabs.currentIndex(), 2)
            w.search.setText("zzzzz")
            self.assertFalse(w.import_btn.isEnabled())
            w.search.clear()
            w.select_hit("tile.png")
            w.asset("tile.png", t.png(t.painted(t.DEFAULT, "tile")))
            self.assertTrue(w.reset_btn.isEnabled())
            w.reset_btn.click()
            self.assertNotIn("tile.png", w.current.assets)
            crop = Crop(w, Image.new("RGBA", (30,40), "red"), "tile", t.SIZES["tile"])
            crop.transform(90)
            crop.mode.setCurrentIndex(1)
            self.assertEqual(crop.result.size, t.SIZES["tile"])
            self.assertEqual(background(w,"test",lambda tick: 42), 42)
            w.tabs.setCurrentIndex(1)
            def set_color():
                dlg = QApplication.activeModalWidget()
                if isinstance(dlg, QColorDialog):
                    dlg.setCurrentColor(qcolor("#AA223344"))
                    dlg.accept()
            QTimer.singleShot(120, set_color)
            QTimer.singleShot(3000, lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
            w.pick("card")
            self.assertEqual(w.current.values["card"], "#AA223344")
            w.undo.click()
            w.open(w.project)
            self.assertFalse(w.dirty)
        finally:
            w.saved = w.current
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
