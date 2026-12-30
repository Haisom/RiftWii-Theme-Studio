# Windows build checks

The Windows editor and palette controller passed the local checks below. A physical Wii is still needed to confirm SD performance and memory use with a real game library.

## Windows preview

The public Windows ZIP contains the Python and C++ source and two compiled components. The launcher installs the pinned runtime in its own folder and the native painter renders RiftWii artwork. The automatic check below uses a new folder, verifies the archive checksum and runs without a system Python on the editor's search path.

~~~powershell
python windows/package.py
python windows/verify.py
~~~

For a manual check, extract the whole Windows ZIP into a short writable folder, start the launcher and accept the first download. Open Studio Aurora, change the accent, undo and save under a new name. Export a ZIP and open it again. Disconnect from the internet, restart Studio and open the same project. Test the palette controller from Integrations.

If setup fails, check your internet connection and available space. Try extracting to a new folder. Keep original projects safe. If the editor exits unexpectedly, include the error code, Windows version and steps in a [Studio issue](https://github.com/Haisom/RiftWii-Theme-Studio/issues). Leave out pairing codes, account details and private media.

## Reproduce the desktop checks

After the development setup in [README](README.md), run these commands from the repository with the Python environment active.

```powershell
python -m unittest -v test_live test_addons test_studio
python preview_test.py
python verify_package.py
python verify_package.py --bundle
```

The last two commands check the separate local developer builds made by [build.ps1](build.ps1). The bundle check reads back every archive entry and compares the packaged launcher with the tested executable. See [Integrations](INTEGRATIONS.md) for a manual controller check.

| Check | Result in this build |
| --- | --- |
| Desktop suite | All 37 tests passed, including invalid inputs, archive boundaries and failed export recovery. |
| Preview | Four templates across eight screens and two ratios. Tests include pointer targets, actual Qt mouse input, image replacement and reset. |
| Theme settings | RiftWii's parser read back all 33 colors and all supported settings. Each of the 105 image slots produced its expected size. |
| Artwork | Compared 420 rendered templates to the local RiftWii kit. 418 had identical pixel values. The two Bookshelf arrows each differed by one blue level in one pixel. |
| Media | Image transforms, GIF, still sequence, video, animation memory budget, M4A to Ogg and effect conversion passed. Audio tests used a kit sound effect. |
| Project | Undo, redo, autosave, reopen, ZIP and verified installation on a temporary SD folder passed. Existing installations were protected. |
| Integrations | A separate controller process fetched a PNG and edited an actual running Studio instance. Review, cancel, apply, undo, conflict reporting, image read and reset, session rotation and project switch tests passed. |
| Packaging | Both Windows executables completed their isolated tests, including launching the companion and undoing its change. The folder build also created a workspace from Studio Aurora and correctly accepted a valid change and rejected a malformed one. |

## RiftWii in Dolphin

An isolated Dolphin run used the RiftWii 1583 test build and the Studio Aurora project in this package. The session log confirmed the theme, 12 frames of 320 × 180 at 5 frames per second, 1.3 MiB of animation storage and a 45 ms click at 44,100 Hz. Two captured screens showed different animation frames. The files read back after a clean exit matched the project.

A separate run tested FTP with a smaller eight-file example. RiftWii logged 16 completed transfers, covering an upload and download of each file. The virtual SD folder matched the source after shutdown. A temporary local FTP server also covered successful install and duplicate avoidance in the desktop suite.

## Try it on a console

1. Open Studio Aurora, change its name and save a separate project. Export to an SD card or use a write-enabled RiftWii FTP session on a trusted network.
2. In RiftWii, select the theme and accept the menu restart. Check the moving sky, green gear, legibility and click feedback.
3. Visit different screens and return to the library. Reopen the menu to confirm the selection persists. Choose Default to switch back.
4. Confirm loading with the normal game library and storage devices. Note the RiftWii build and any warnings if reporting a problem.

The software preview approximates placement, fonts and effects. The local interface is tested with the included controller. Direct cloud sign-in and third-party editor installations are outside this check.
