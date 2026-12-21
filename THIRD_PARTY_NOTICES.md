# Third-party notices

## Lucide icons

The line icons in `trimmy/ui/icons.py` (and the scissors in `assets/`) are based on
[Lucide](https://lucide.dev/), used under the ISC License:

    ISC License

    Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of
    Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2022.

    Permission to use, copy, modify, and/or distribute this software for any
    purpose with or without fee is hereby granted, provided that the above
    copyright notice and this permission notice appear in all copies.

    THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
    WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
    MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
    ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
    WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
    ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
    OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

## In the installer

The installer (`Trimmy-Setup-<version>.exe`) includes these programs and libraries,
unchanged. Their licence texts are in the `licenses` folder of the installed app.

| What | Licence | Where its source is |
| --- | --- | --- |
| [Python](https://www.python.org/) 3.11 | PSF License | [python.org](https://www.python.org/downloads/source/) |
| [PySide6](https://doc.qt.io/qtforpython/) / Qt 6 | LGPL v3 | [code.qt.io](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| [python-mpv](https://github.com/jaseg/python-mpv) | GPL v2+ or LGPL v2.1+ | [github.com/jaseg/python-mpv](https://github.com/jaseg/python-mpv) |
| libmpv ([mpv](https://mpv.io/)), build 20261210 (git afd386480c) by shinchiro | GPL v2+ | [mpv-player/mpv](https://github.com/mpv-player/mpv), built with [mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake) |
| [FFmpeg](https://ffmpeg.org/) 8.1 (win64-gpl-shared), build by BtbN | GPL v3 | [ffmpeg.org](https://ffmpeg.org/download.html#get-sources), built with [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) |

Qt's libraries are separate DLL files in the installed app's `_internal\PySide6` folder,
so they can be replaced with other builds, as the LGPL allows.

When run from source, Trimmy uses your own copies of these instead.
