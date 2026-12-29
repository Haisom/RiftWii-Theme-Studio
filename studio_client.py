# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A standard-library client for use from other Windows applications."""
import base64
import getpass
import http.client
import json
import re
import sys


class StudioClient:
    def __init__(self, code):
        port, _, token = code.strip().partition(":")
        if not port.isdecimal() or not 1 <= int(port) <= 65535 or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise ValueError("Copy the current pairing code from Studio → Integrations.")
        self.port = int(port)
        self.token = token

    def request(self, path, data=None):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            headers = {"Authorization": "Bearer "+self.token, "Content-Type": "application/json"}
            body = json.dumps(data).encode() if data is not None else None
            client.request("POST" if data is not None else "GET", "/v1/"+path, body, headers)
            response = client.getresponse()
            content = response.read(3*1024*1024)
            if response.status != 200:
                raise ValueError(json.loads(content)["error"])
            if response.getheader("Content-Type") == "image/png":
                return content
            return json.loads(content)
        finally:
            client.close()

    def project(self):
        return self.request("project")

    def edit(self, revision, **settings):
        return self.request("edits", {"revision": revision, "settings": settings})

    def get_image(self, slot):
        return self.request("images/"+slot+".png")

    def set_image(self, revision, slot, data):
        return self.request("edits", {"revision": revision, "image": {
            "slot": slot, "png": base64.b64encode(data).decode("ascii")}})

    def reset_image(self, revision, slot):
        return self.request("edits", {"revision": revision, "reset": slot})

    def preview(self):
        return self.request("preview.png")


if __name__ == "__main__":
    client = StudioClient(getpass.getpass("Studio pairing code: "))
    doc = client.project()
    print(doc["settings"]["name"], doc["screen"])
    if len(sys.argv) == 2:
        result = client.edit(doc["revision"], accent=sys.argv[1])
        print("Updated", result["revision"][:12])
