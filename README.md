# RiftWii Theme Studio

Create themes for [RiftWii](https://github.com/KakarottoCake/Riftwii) on Windows. Edit colors and artwork, preview the menu in widescreen or 4:3, and check the theme before exporting it to a ZIP, SD card or Wii.

**Independent community preview.** Thanks to KakarottoCake and the RiftWii contributors for the theme kit, parser and painter. Studio is maintained separately. Please [report editor problems here](https://github.com/Haisom/RiftWii-Theme-Studio/issues). Physical Wii testing is still pending.

[**Download the Windows x64 preview**](https://github.com/Haisom/RiftWii-Theme-Studio/releases/download/v0.1.0/RiftWii-Theme-Studio-0.1.0-windows-x64.zip) · [Release notes](https://github.com/Haisom/RiftWii-Theme-Studio/releases/tag/v0.1.0) · [Credits and licenses](NOTICE.md)

![RiftWii Theme Studio with the color editor and a widescreen preview](docs/editor.png)

## Try it

1. Extract the Windows ZIP to a new folder you can write to. Open **RiftWii Theme Studio.exe**. Allow the first run to download about 140 MB from Python.org and PyPI. Studio checks each download and keeps the components in its own folder. You can edit offline after setup. To try the sample, choose **Open → examples → Studio Aurora.rws** and use **Save as** to make a copy.
2. Choose **New** and start with Default, Midnight, Indigo or Bookshelf. Give your copy a unique name and author. **Open** accepts an existing project, a theme ZIP or a theme.ini. **Open folder** accepts a single theme directory.
3. Select a screen on the left. Switch between **16:9** and **4:3** above the preview. Click an image to find its replacement slot. Click text or a swatch to pick a color. Use **Snapshot** to save a PNG of the preview.
4. Press **Ctrl+S** for a project. **Ctrl+Z** undoes a change and **Ctrl+Y** redoes it. An automatic recovery copy is kept in `%LOCALAPPDATA%\RiftWii Theme Studio\Recovery.rws`. Choose **Recover autosave** before you start editing another project. Each new autosave replaces this one recovery copy.
5. Click the checks below the preview to review the file sizes, animation memory and settings. Choose **Export** to create a ZIP, write a folder, install to an SD card, or send to the Wii.
6. In RiftWii go to **Settings → Theme**, select the new name and accept the menu restart. If the list was already open, reopen it or restart the menu. To switch back, select Default.

## Connect another tool

Open **Integrations → Live API → Open palette controller**. The controller is a separate Windows process. Try changing the accent. By default Studio lets you compare the result before applying it. Select **Allow live edits** before connecting if you prefer to see changes immediately. Each edit can be undone. See [the integration guide](INTEGRATIONS.md) for the HTTP interface and the [Python client](studio_client.py).

Other tabs include style packs, external Windows editor workflows, Figma clipboard exchange and local agent handoffs. See the [design tools guide](ADDONS.md) for steps and a sample proposal. Cloud sign-in is outside this build. Open `examples/Studio Aurora.rws` for a ready-made project with an animated backdrop.

## Make it your own

- **Theme** changes the name, author, corners, gloss, cover frames, background stripes, shelf grain and HOME overlay style.
- **Colors** exposes all 33 keys. Use six hexadecimal digits or append two more for opacity. The reset arrow restores RiftWii’s default value. Quick colors are also available below the preview.
- **Images** searches all 105 replacement slots. Use the custom-only filter to find pictures that override theme colors. Import a PNG, JPEG, BMP, TIFF, WebP or GIF. Adjust the crop, zoom, placement and opacity, rotate or mirror the picture, and apply the change. Fit preserves transparency around the artwork. Use Save PNG to take a template to an external editor. Reset an image to let RiftWii paint it again.
- **Motion** accepts a GIF, animated PNG, animated WebP, a sequence of stills or a local video. Choose the target aspect ratio, maximum width, frame limit and playback rate before import. Studio resizes the frames to fit the 4 MiB loop budget. Preview, pause and scrub. Set a frame as a static fallback for older builds. An active loop overrides the wall images.
- **Audio** accepts local files including M4A, MP3, Ogg, WAV and FLAC. Select the destination before conversion. Music becomes Ogg Vorbis under 6 MB, with lower bitrate and mono fallback for long tracks. Use the volume, start and length controls for short effects. Click Preview to hear an effect or up to 30 seconds of music. Source files stay intact. Supply your own audio and respect the rights of its creators.

### Installation and files

A project (.rws) contains the current theme and processed media. Keep original source files for later edits. The editor normalizes theme.ini with RiftWii’s parser. Unknown keys, comments, unrelated files and subdirectories are outside the editable project. Review import notes and keep the source folder. A ZIP contains one theme folder. Extract that folder into `sd:/riftwii/themes/`. The direct SD install takes the card root as its destination and verifies each file. Studio will not overwrite an installed folder. Change the theme name to keep both versions.

For FTP, start a write-enabled server in RiftWii and enter the Wii address, port and a password-protected account. Use a trusted network. Standard FTP sends the password and files without encryption. The password is not stored. The server needs passive FTP, MLSD, folder creation, upload and download. Studio creates a new folder in `/sd/riftwii/themes`, verifies uploaded bytes by reading them back and sends theme.ini last. If the connection drops, check the incomplete folder before retrying under a fresh name. An anonymous read-only server cannot install themes.

### Preview and limits

The launcher controls the layout and fonts. This editor previews supported theme settings. The software scenes approximate the launcher’s arrangement, shadows, text and animation. They use original sample covers. Neither the sample library nor preview screenshots appear in exported themes. The asset painter and settings parser come from RiftWii itself. Memory checks measure file sizes and decoded frame storage. They cannot predict all memory shared with the game library on a specific console.

## Build from source

The green GitHub **Code** button downloads the source. For a ready-to-run copy, use the Windows preview above. The editor targets the [theme format at the pinned RiftWii revision](https://github.com/KakarottoCake/Riftwii/blob/3d2251839b5109fc2b16b27d9f9632894f8b2ccd/docs/THEMES.md).

On Windows x64 use Python 3.12 and a MinGW-compatible clang++ on PATH. The preview was built with MSYS2 CLANG64. Run these commands from a Git checkout in PowerShell.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe engine.py
.\.venv\Scripts\python.exe studio.py
~~~

Run **python windows/package.py** with the environment active to build the public ZIP. The launcher uses the .NET Framework 4 compiler on Windows. Its pinned downloads and checksums are in [windows/runtime.json](windows/runtime.json). Run **python windows/verify.py** to test a fresh installation. The test downloads the pinned runtime and runs the sample handoff, review and startup checks.

For local development, **python prepare.py** stages the icon, converter and notices, and **build.ps1** produces local PyInstaller builds. Passing a local RiftWii checkout to **engine.py** refreshes the included sources from the pinned revision. See [testing](TESTING.md) and [distribution notes](NOTICE.md).
