# Add-ons and design tools

Open **Integrations → Style packs** in the left sidebar. Nothing is uploaded by the editor when you use these tools. You control which applications and agents see your designs.

## Use a shared theme style

Try Lagoon, Sunrise or Blackberry, or open a .rwaddon file. Switch screens and toggle **Show original** in the comparison window. A list shows the proposed changes. Apply only what you trust. Cancel leaves the project untouched. **Ctrl+Z** undoes the entire pack.

- A palette changes the 33 colors. A picture supplied by a theme can hide a color adjustment. Use **Images → Only show custom images** to find overrides and reset any that should use the painter.
- A full style can replace the theme’s pictures, animation, audio and other visual settings. It keeps your project name and author. Inspect the changes before applying. Keep any necessary credits with shared artwork. Include only files you may distribute.
- A targeted proposal can change just one color or image. Drop a proposal or pack on the window, or use **Open**.

![Reviewing a palette](docs/review.png)

## Photoshop, Illustrator and other Windows editors

Select **Images → Open in design tools** or **Integrations → Design tools**. Choose a slot and an application profile, then point **Choose app** at the installed Windows executable. Studio passes the path of a single working PNG to that application when you press **Open PNG**. The selected program must accept a file path.

Save your changes as a PNG with the same name and choose **Reload PNG**. Studio keeps the working copy for this project session so repeated edits do not overwrite external work. Use **Show working folder** to find the file, or **Import file** to pick a different export. The working folder is kept under the local Studio application data directory. A different project gets a separate working folder.

PSD import uses the merged image. Save with a compatibility composite, or export PNG. Keep your layered source in your design application. For Illustrator, use PNG or self-contained SVG with text converted to outlines. Native .ai files and layers are outside the theme format.

![Design tools](docs/design-tools.png)

## Figma and clipboard exchange

Choose the slot and **Copy artwork**, then paste into your design document. The exact dimensions are shown above the copy button. Return the selection as PNG or static SVG via **Paste artwork** or **Import file**. For external fonts, complex masks, embedded images, filters or unsupported SVG features, export PNG for reliable rasterization. Fit keeps transparent margins. Crop fills the required rectangle.

## Work with an AI agent

1. Save your project. Open **Integrations → AI agents → Create agent workspace** and choose a parent directory.
2. Give the newly created subfolder to your preferred agent. It contains a visual preview, snapshot.json with settings and slot sizes, AGENTS.md, proposal.json and an empty assets folder. Review these files before sharing. No login details are included. You decide whether a third-party service receives anything.
3. Ask the agent to read AGENTS.md and write its suggestions into proposal.json. It can supply exact-size assets in the assets folder. It never needs your Wii password.
4. In the original project, select **Review proposal**. Compare the result and the list of changes. A handoff includes a base fingerprint. If the document changes in the meantime, generate a new workspace and have the agent reapply its suggestions to that version.

A useful first prompt is “Keep the current layout. Give my menus a dark blue palette with light text and teal highlights. Check label contrast, change only color settings and explain which custom images could hide the new palette.”

### Automation

The Windows app supports two local, noninteractive commands. Each destination must be a new folder. Quote paths containing spaces. Windows GUI programs return an exit code to the process that waits for them. An agent can also run these commands through Python’s subprocess.run with an argument list.

```text
"RiftWii Theme Studio.exe" --agent-workspace "project.rws" "handoff"
"RiftWii Theme Studio.exe" --check-addon "project.rws" "handoff/proposal.json" "review"
```

The second command writes report.json, plus preview.png for a valid proposal. Exit 0 means success, 1 means invalid proposal, 2 means a usage, source or destination error. Neither command writes back to the project or installs anything.

### Add-on format version 1

A plain UTF-8 JSON file is enough for a color adjustment. The filename may be anything ending in .json.

```json
{
  "format": "riftwii-studio/1",
  "name": "Ocean accent",
  "author": "Studio example",
  "settings": {"accent": "#25BDD4", "glow": "#25BDD460", "gloss": true},
  "files": [],
  "remove": []
}
```

The optional description is shown during review. Preserve the base field for agent proposals. Use snapshot.json for available setting names and types. Colors use #RRGGBB or #RRGGBBAA. Additional pictures and audio go next to the JSON under assets/ with exact RiftWii names. List each bare file name in files. Use remove to clear existing overrides. Include complete valid frame sets for animations.

A .rwaddon is a ZIP containing addon.json at its root and only the listed assets/<name> files. Studio can create these packs for you. The format has no executable hooks. Executable commands, arbitrary paths, duplicate names and extra archive entries are rejected.
