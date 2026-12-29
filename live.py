# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit, local-only HTTP integration session for a single open document."""
import base64
from dataclasses import dataclass, field
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtWidgets import QApplication

import addons
from theme import COLORS, SIZES, MIB, picture, png


@dataclass
class Call:
    path: str
    body: bytes | None = None
    done: threading.Event = field(default_factory=threading.Event)
    expires: float = field(default_factory=lambda: time.monotonic()+8)
    response: tuple = (503, {"error": "Studio is busy. Try again."})


class Handler(BaseHTTPRequestHandler):
    """A single request per connection. Never log the session key or content."""
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def reply(self, status, obj):
        binary = isinstance(obj, bytes)
        data = obj if binary else addons.encode(obj)
        try:
            self.send_response(status)
            self.send_header("Content-Type", "image/png" if binary else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass

    def dispatch(self):
        link = self.server.link
        host = self.headers.get("Host", "")
        supplied = self.headers.get("Authorization", "")
        if (host != f"127.0.0.1:{link.port}" or "Origin" in self.headers or
                not secrets.compare_digest(supplied.encode(), ("Bearer "+link.token).encode())):
            return self.reply(403, {"error": "Connect using the current Studio session."})
        call = Call(self.path)
        if self.command == "POST":
            if self.path != "/v1/edits":
                return self.reply(404, {"error": "Unknown endpoint."})
            size = self.headers.get("Content-Length", "")
            if (self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers
                    or len(self.headers.get_all("Content-Length", [])) != 1 or len(size) > 8
                    or not size.isascii() or not size.isdecimal() or not 1 <= int(size) <= 3*MIB):
                return self.reply(400, {"error": "Send a JSON body up to 3 MiB with a fixed length."})
            call.body = self.rfile.read(int(size))
            if len(call.body) != int(size):
                return self.reply(400, {"error": "Incomplete request."})
        link.request.emit(call)
        while not call.done.wait(.1):
            if not link.active or time.monotonic() > call.expires:
                return self.reply(503, {"error": "Studio session unavailable. Refresh the document."})
        self.reply(*call.response)

    do_GET = do_POST = dispatch


class LocalAPI(QObject):
    request = Signal(object)

    def __init__(self, owner, editable):
        super().__init__(owner)
        self.owner = owner
        self.editable = editable
        self.pending = None
        self.cached = None
        self.token = secrets.token_urlsafe(32)
        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_port
        self.http.link = self
        self.active = True
        self.request.connect(self.handle, Qt.QueuedConnection)
        self.worker = threading.Thread(target=self.http.serve_forever, args=(.1,), daemon=True)
        self.worker.start()

    def pairing(self):
        return f"{self.port}:{self.token}"

    def close(self):
        if not self.active:
            return
        self.active = False
        self.token = ""
        self.pending = self.cached = None
        def stop():
            self.http.shutdown()
            self.http.server_close()
            self.http.link = None
        self.setParent(None)
        threading.Thread(target=stop, daemon=True).start()

    @Slot(object)
    def handle(self, call):
        try:
            if not self.active or time.monotonic() > call.expires:
                return
            call.response = self.answer(call)
        except Exception as exc:
            call.response = (400, {"error": (str(exc) or "Invalid edit.")[:280]})
        finally:
            call.done.set()

    def answer(self, call):
        owner = self.owner
        current = owner.current
        if self.cached is not current:
            self.cached = current
            self.revision = addons.fingerprint(current)
        rev = self.revision
        path = call.path
        if call.body is None:
            if path == "/v1/project":
                return 200, {"api": 1, "revision": rev, "editable": self.editable,
                             "settings": current.values, "colors": COLORS, "images": SIZES,
                             "overrides": [k for k in current.assets if k in addons.ALL_FILES],
                             "pending": self.pending is not None, "pointer": owner.pointer.isChecked(),
                             "screen": owner.page, "wide": owner.wide, "frame": owner.frame}
            if path == "/v1/preview.png":
                return 200, png(owner.picture)
            if path.startswith("/v1/images/") and path.endswith(".png"):
                key = path[len("/v1/images/"):-4]
                if key in SIZES:
                    return 200, png(owner.scene.image(key))
            return 404, {"error": "Unknown endpoint."}
        if self.pending:
            return 409, {"error": "Review the pending edit in Studio first."}
        if QApplication.activeModalWidget() or self.owner.isHidden():
            return 409, {"error": "Close the open dialog and try again."}
        focus = owner.focusWidget()
        if focus and owner.isAncestorOf(focus) and hasattr(focus, "isModified") and focus.isModified():
            return 409, {"error": "Finish the current field before sending an edit."}
        obj = json.loads(call.body.decode("utf8"), object_pairs_hook=addons.unique)
        if type(obj) is not dict or obj.keys()-{"revision", "settings", "image", "reset"}:
            raise ValueError("Use revision, settings, image or reset.")
        if obj.get("revision") != rev:
            return 409, {"error": "The theme changed. Read the new revision before editing."}
        patch = addons.manifest(addons.encode({"format": addons.FORMAT, "name": "Live edit",
                                               "settings": obj.get("settings", {})}))
        if "frames" in patch["settings"]:
            raise ValueError("Edit frame count by replacing the loop in Studio.")
        candidate = current.copy()
        candidate.values.update(patch["settings"])
        if "reset" in obj:
            if obj["reset"] not in SIZES or "image" in obj:
                raise ValueError("Choose a single image slot to reset.")
            candidate.assets.pop(obj["reset"]+".png", None)
        if "image" in obj:
            item = obj["image"]
            if type(item) is not dict or set(item) != {"slot", "png"} or item["slot"] not in SIZES:
                raise ValueError("Use a known image slot and a base64 PNG.")
            raw = base64.b64decode(item["png"], validate=True)
            if len(raw) > 2*MIB:
                raise ValueError("Use a PNG up to 2 MiB.")
            key = item["slot"]
            candidate.assets[key+".png"] = png(picture(raw, SIZES[key]))
        errors, warnings = candidate.issues()
        if errors:
            raise ValueError(errors[0])
        if not self.editable and current != candidate:
            self.pending = candidate
            owner.integration.setText("Review edit")
            return 200, {"revision": rev, "pending": True, "warnings": warnings}
        owner.apply(candidate)
        return 200, {"revision": addons.fingerprint(candidate), "pending": False, "warnings": warnings}
