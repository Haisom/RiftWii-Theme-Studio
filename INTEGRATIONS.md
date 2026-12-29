# Connect a tool to RiftWii Theme Studio

## Try it without writing code

1. Open a theme and choose **Integrations → Live API**.
2. Choose **Open palette controller**. This starts a private session and opens a second app window. Pairing is automatic. Keep both windows open.
3. In the controller, choose **accent**, click the swatch and pick a color. Press **Send for review**.
4. In the main window, choose **Review edit → Review pending edit**. Toggle **Show original** to compare. Apply or cancel. Press **Ctrl+Z** in Studio to undo an applied edit.
5. To try immediate changes, choose **API connected → Disconnect**. Check **Allow live edits without review for this session** and open the controller again. Choose a color and press **Apply in Studio**. The controller follows the current screen and palette. Saving and exporting stay under your control in Studio.

![Local session controls](docs/integrations.png)

![Separate palette controller](docs/controller.png)

The controller runs in its own Windows process and uses the same HTTP interface available to other tools. Closing that window leaves the API available to other clients. Use **Disconnect** in Studio to end the session. Opening another project, starting a new one, or closing Studio also ends it.

## Connect a custom application

Choose **Start API → Copy pairing code**, then **Done**. Paste the code only into a trusted local application. It grants access to the active theme, including any unsaved settings and images. Live edit mode also permits direct changes. The code is temporary and may be retained in your system clipboard history. Disconnect when you finish. The API starts off every time.

The included [Python client](studio_client.py) uses only the standard library. From a terminal in the folder containing that file, run `python studio_client.py` to display the theme name and screen, or `python studio_client.py "#12B8A4"` to propose an accent change. Enter the code at the prompt. You can also import the client in another tool.

```python
from getpass import getpass
from pathlib import Path
from studio_client import StudioClient

studio = StudioClient(getpass("Studio pairing code: "))
project = studio.project()
Path("current-preview.png").write_bytes(studio.preview())
Path("gear.png").write_bytes(studio.get_image("icon_gear"))
result = studio.edit(project["revision"], accent="#12B8A4", gloss=False)
print("Review in Studio" if result["pending"] else "Applied")
```

To replace the gear after editing the PNG, read a fresh revision and call `studio.set_image(revision, "icon_gear", Path("gear.png").read_bytes())`. To use the built-in painter again, call `studio.reset_image(revision, "icon_gear")`. Send one change at a time. A proposal expires when someone changes the theme.

## HTTP interface v1

Split the code at the first colon into port and token. Use `http://127.0.0.1:<port>` and send `Authorization: Bearer <token>` on every request. Connect directly using the numeric loopback address. Browser origins and cross-origin requests are refused. Keep the code out of URLs, logs and source control.

| Request | Result |
| --- | --- |
| GET /v1/project | JSON with API version, revision, settings, available colors, slot names and pixel sizes, overrides, current screen, wide mode, pointer, frame, editable and pending flags |
| GET /v1/preview.png | PNG snapshot of the visible screen |
| GET /v1/images/{slot}.png | PNG at the slot's native size, including a replacement if present |
| POST /v1/edits | Validate and propose one undoable edit, or apply it immediately when editable is true |

Send UTF-8 JSON with `Content-Type: application/json` and a fixed Content-Length up to 3 MiB. Include the revision from the project and only the changes you want. For example, send the following object after substituting the revision.

```json
{
  "revision": "replace-with-current-revision",
  "settings": {"accent": "#12B8A4", "gloss": false}
}
```

Settings use Studio's types. Colors accept #RRGGBB or #RRGGBBAA. Change frame count through Motion in Studio. An edit may also include either `"image": {"slot": "icon_gear", "png": "<base64 PNG>"}` or `"reset": "icon_gear"`. Supply one static PNG of exactly the listed size and at most 2 MiB before encoding. Unknown settings, invalid images and incompatible themes reject the entire edit.

A successful reply contains the revision, warnings and a pending flag. When pending is true the active document still has the original revision. Check GET /v1/project again after review. A changed revision can also reflect a manual edit, so compare the settings before continuing. Studio holds one pending proposal at a time. A no-op succeeds without adding history.

| Status | Next step |
| --- | --- |
| 400 | Read the error and correct the submitted data. |
| 403 | Check the host, session code and origin. |
| 404 | Use one of the listed routes and a known slot. |
| 409 | Finish the active field, close a dialog, review a proposal or refresh an outdated revision. |
| 503 or lost connection | Verify Studio is still running and read the document again before retrying. |

The API has no endpoints for running programs, choosing file paths, exporting files, retrieving FTP credentials or signing into cloud accounts. For file-based editor or agent workflows, see [Design tools](ADDONS.md).
