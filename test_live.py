# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end tests over real loopback sockets, with the editor on its UI thread."""
from concurrent.futures import ThreadPoolExecutor
import http.client
from pathlib import Path
import tempfile
import time
import unittest

from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from connections import Connections
from remote import Controller, check_controller
from studio import Studio, application
from studio_client import StudioClient
from theme import SIZES, Theme, png, picture


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Studio(Path(tmp.name)/"recovery.rws")
        self.w.setAttribute(Qt.WA_DontShowOnScreen)
        self.w.show()
        self.app.processEvents()
        self.worker = ThreadPoolExecutor(max_workers=1)

    def tearDown(self):
        self.w.saved = self.w.current
        self.w.close()
        self.worker.shutdown()
        self.app.processEvents()

    def until(self, condition, seconds=16):
        limit = time.monotonic()+seconds
        while not condition():
            if time.monotonic() > limit:
                self.fail("The local controller did not respond.")
            self.app.processEvents()
            time.sleep(.005)

    def call(self, action, *args, **kwargs):
        task = self.worker.submit(action, *args, **kwargs)
        self.until(task.done)
        return task.result()

    def connect(self, direct=True):
        self.w.begin_session(direct)
        self.assertEqual(self.w.api.http.server_address[0], "127.0.0.1")
        return StudioClient(self.w.api.pairing())

    def test_default_reviews_cancel_approve_undo(self):
        self.assertIsNone(self.w.api)
        panel = Connections(self.w)
        self.assertFalse(panel.direct.isChecked())
        panel.begin()
        client = StudioClient(self.w.api.pairing())
        original = self.w.current
        doc = self.call(client.project)
        self.assertFalse(doc["editable"])
        for accept in (False, True):
            response = self.call(client.edit, doc["revision"], accent="#122AAA", ink="#EEFFFF")
            self.assertTrue(response["pending"])
            self.assertEqual(self.w.current, original)
            with self.assertRaisesRegex(ValueError, "pending edit"):
                self.call(client.edit, doc["revision"], accent="#11BBAA")
            panel = Connections(self.w)
            def respond():
                review = self.app.activeModalWidget()
                review.accept() if accept else review.reject()
            QTimer.singleShot(0, respond)
            panel.review_pending()
            self.assertIsNone(self.w.api.pending)
            if not accept:
                self.assertEqual(self.w.current, original)
        self.assertEqual(self.w.current.values["accent"], "#122AAA")
        self.w.undo.click()
        self.assertEqual(self.w.current, original)

    def test_stale_or_invalid_request_is_atomic(self):
        c = self.connect()
        doc = self.call(c.project)
        self.assertEqual(len(doc["images"]), 105)
        self.assertEqual(len(doc["colors"]), 33)
        old = doc["revision"]
        self.w.change("accent", "#AB1234")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.call(c.edit, old, gloss=False)
        rev = self.call(c.project)["revision"]
        for patch in ({"frames": 5}, {"accent": "3"}, {"gloss": 1}, {"unknown": 1}):
            with self.assertRaises(ValueError):
                self.call(c.edit, rev, **patch)
        with self.assertRaises(ValueError):
            self.call(c.request, "edits", {"revision": rev, "path": "unused"})
        self.assertEqual(self.call(c.project)["revision"], rev)

    def test_images_and_view(self):
        c = self.connect()
        original = self.call(c.project)["revision"]
        self.assertEqual(self.call(c.preview), png(self.w.picture))
        slot = "icon_gear"
        self.assertEqual(picture(self.call(c.get_image,slot)).size, SIZES[slot])
        with self.assertRaises(ValueError):
            self.call(c.set_image, original, slot, png(Image.new("RGB",(1,1))))
        with self.assertRaises(ValueError):
            self.call(c.get_image, "../theme")
        raw = png(Image.new("RGBA", SIZES[slot], "#1166EE"))
        result = self.call(c.set_image, original, slot, raw)
        self.assertFalse(result["pending"])
        self.assertEqual(self.call(c.get_image, slot), raw)
        self.assertEqual(self.call(c.reset_image, result["revision"], slot)["revision"], original)

    def test_access_checks_and_project_switch(self):
        c = self.connect(False)
        conn = http.client.HTTPConnection("127.0.0.1", c.port, timeout=5)
        for headers in ({}, {"Authorization": "Bearer "+c.token, "Origin": "null"},
                        {"Authorization": "Bearer "+c.token, "Host": "example.org"}):
            conn.request("GET","/v1/project", headers=headers)
            self.assertEqual(conn.getresponse().status,403)
            conn.close()
        doc = self.call(c.project)
        self.call(c.edit, doc["revision"], ink="#040506")
        self.w.change("accent","#505660")
        self.assertIsNone(self.w.api.pending)
        link = self.w.api
        self.w.start(Theme.preset("Indigo"))
        self.assertIsNone(self.w.api)
        self.until(lambda: not link.worker.is_alive())
        self.assertFalse(link.active)
        with self.assertRaises((OSError, ValueError)):
            self.call(c.project)

    def test_unfinished_field_and_session_rotation(self):
        client = self.connect()
        doc = self.call(client.project)
        field = self.w.meta["name"]
        self.w.tabs.setCurrentIndex(0)
        field.setFocus()
        field.setModified(True)
        with self.assertRaisesRegex(ValueError, "Finish the current field"):
            self.call(client.edit, doc["revision"], ink="#101010")
        field.setModified(False)
        other = self.connect()
        other.token = client.token
        with self.assertRaisesRegex(ValueError, "current Studio session"):
            self.call(other.project)

    def test_companion_process(self):
        self.connect()
        check_controller(self.w.api.pairing(), self.app)
        self.assertEqual(self.w.current.values["accent"], "#13C7AA")

    def test_controller_receives_manual_updates(self):
        controller = Controller(self.connect())
        controller.setAttribute(Qt.WA_DontShowOnScreen)
        controller.show()
        try:
            self.until(controller.submit.isEnabled)
            self.w.format.setCurrentIndex(1)
            self.w.change("accent", "#405060")
            self.until(lambda: controller.field.text() == "#405060")
            self.assertFalse(controller.doc["wide"])
            self.assertFalse(controller.view.pixmap().isNull())
        finally:
            controller.close()


if __name__ == "__main__":
    unittest.main()
