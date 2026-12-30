# Credits and licenses

RiftWii Theme Studio is independent of the RiftWii maintainers. Studio code is available under [GPL-3.0-or-later](LICENSE). Copyright 2026 RiftWii Theme Studio contributors.

## Source and artwork

- [RiftWii contributors, revision 3d2251839b5109fc2b16b27d9f9632894f8b2ccd](https://github.com/KakarottoCake/Riftwii/tree/3d2251839b5109fc2b16b27d9f9632894f8b2ccd). The unmodified parser, paint functions, canvas, data tables, text reader and their headers under upstream/ keep their original notices. The preview uses the theme kit’s guides for layout and the starter INI for help text. See [the original notices](https://github.com/KakarottoCake/Riftwii/blob/3d2251839b5109fc2b16b27d9f9632894f8b2ccd/NOTICE.md) and [theme kit](https://github.com/KakarottoCake/Riftwii/tree/3d2251839b5109fc2b16b27d9f9632894f8b2ccd/themes/kit).
- [Midnight, Indigo and Bookshelf](https://github.com/KakarottoCake/Riftwii/tree/3d2251839b5109fc2b16b27d9f9632894f8b2ccd/themes) by RiftWii contributors are CC0. Each included folder preserves its own license. Kit sound previews are the four effects distributed with the upstream kit. The sample covers in scene.py and studio icon are original to this project.
- [M PLUS 1 and M PLUS Rounded 1c](https://github.com/coz-m/MPLUS_FONTS) by the M+ Fonts Project are used through the upstream menu font. See data/OFL.txt for the SIL Open Font License.
- [Kenney Input Prompts](https://kenney.nl/assets/input-prompts) by Kenney, CC0, supply the generated button masks in RiftWii. The [Lucide shopping bag](https://lucide.dev/icons/shopping-bag) drawn by the upstream painter retains its notices in data/Lucide-LICENSE.

## Windows distribution

The public Windows preview contains Studio source, the compiled Windows launcher, the native painter and the data files described above. [Launcher source](windows/Launcher.cs), [painter source](bridge.cpp), [RiftWii sources](upstream), [build script](engine.py) and [packaging script](windows/package.py) accompany the executables. The [MinGW-w64](https://www.mingw-w64.org/) runtime and [LLVM](https://github.com/llvm/llvm-project) compiler-rt, libc++ and libunwind notices are preserved in [windows/notices](windows/notices). The painter was built with [MSYS2 CLANG64](https://github.com/msys2/MINGW-packages/tree/253c93ee2d549c2a3d50317fad8abb09541a8985) using clang 23.1.7.

The launcher retrieves the original CPython 3.12.10 embedded distribution from Python.org and Windows wheels from PyPI on first run with the user's permission. The [download list](windows/runtime.json) specifies exact versions, file sizes and SHA-256 checksums. The files remain in the installation's runtime folder with their package notices. The public ZIP excludes those downloads. The build uses the open-source options for Qt and its Python bindings.

- [Python](https://www.python.org/), Python Software Foundation license. [Pillow](https://github.com/python-pillow/Pillow), HPND and included library notices.
- [Qt and PySide6, including Shiboken](https://code.qt.io/cgit/pyside/pyside-setup.git/), The Qt Company and contributors, GPLv3 option. See [Qt sources](https://download.qt.io/archive/qt/) and the [Qt for Python releases](https://download.qt.io/official_releases/QtForPython/).
- [FFmpeg](https://ffmpeg.org/) runs as a separate program. The Windows essentials build is by [Gyan](https://www.gyan.dev/ffmpeg/builds/) as distributed through [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) under its wrapper license. FFmpeg retains its own license and includes [Xiph.Org Vorbis](https://xiph.org/vorbis/). The converter is not part of exported Wii themes.
- [PyInstaller](https://github.com/pyinstaller/pyinstaller) builds the portable version under the bootloader exception. [pyftpdlib](https://github.com/giampaolo/pyftpdlib) is a test-only dependency.
- The Windows painter bridge is built with [LLVM/Clang](https://github.com/llvm/llvm-project) for MinGW. The included upstream files and Studio source are the inputs to engine.py.

The separate PyInstaller builds produced by build.ps1 are for local evaluation. Before redistributing a bundled runtime, include the relevant license texts, notices and corresponding source for the exact shipped versions of the program and its dependencies.
