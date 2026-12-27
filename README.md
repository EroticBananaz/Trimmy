# Trimmy

> [!NOTE]
> **This app is 100% vibe coded.** Every line of code, every test and every doc here was
> written by [Claude Code](https://claude.com/claude-code), using **Claude Opus 5.5**.

A quick, simple video trimmer for Windows.

![The Trimmy editor: a clip trimmed at both ends, with a section cut out of the middle](assets/screenshot-editor.png)

Trimmy cuts a clip down to just the moment you wanted. Open it and your newest clips are
already there: pick one, drag the start and end, cut out anything boring in the middle, and
save. Saving is fast on an NVIDIA GPU, and every cut lands exactly where you put it.

- **Trim the start and end** by dragging the handles or with one key at the playhead.
- **Cut sections out of the middle.** Split at the playhead, then cut or restore any section.
- **Save a copy or overwrite the original**, and rename the file at the same time.
- **Keeps every audio track** (game audio, mic, and so on), or saves the clip without sound.
- **Save any frame as a picture**, at the video's full size.
- **Fast GPU encoding** with NVENC, with an automatic fallback to the CPU if there's no NVIDIA GPU.
- **Quick clip list**: the newest 10, 25, 50 or 100 clips in your folder, with thumbnails,
  an "added today" count and a line where today's clips end.
- **"Edit with Trimmy"** in File Explorer's right-click menu, and drag-and-drop onto the window.
- **Left-hand keyboard shortcuts**.
- **Five themes:** dark green, Dracula, midnight blue, crimson and light.
- **Sound waveform** on the timeline, to spot the loud moments.
- **Full undo and redo.**

![The Trimmy clip list: the newest clips in a folder, with thumbnails, size, date, resolution and length](assets/screenshot-clips.png)

## Why I made it

Trimmy came out of an annoyance I kept running into while clipping games.

A clip is almost never the right length. I use OBS's Replay Buffer, set to about 30
seconds, and the part I actually want is usually only a few seconds long, or 15 to 20
seconds at most, with stretches of nothing on either end.

My "quick" fix was to trim with ffmpeg on the command line, but it wasn't quick: open the
video, work out the timestamps, go back to the terminal, type the command. A full video
editor felt like overkill when I'd only ever use a tiny part of it.

What I wanted was simple: save a clip, open an app, find the clip already waiting there,
drag a couple of handles, then save a copy or overwrite the original. Done. So I built it.

Maybe I'm a tiny minority and most people don't care about this. But I clip often and
enjoy sharing with friends. Trimmy has cut down the time I spend fiddling with clips by a
massive amount.

## Install

1. **Download `Trimmy-Setup-<version>.exe`** from the
   [latest release](https://github.com/EroticBananaz/Trimmy/releases/latest).
2. **Run it.** Windows will probably show a blue "Windows protected your PC" screen,
   because Trimmy isn't signed with a paid certificate. Click **More info**, then
   **Run anyway**.
3. **Click through the installer.** "Edit with Trimmy" in File Explorer's right-click menu
   is ticked by default; a desktop shortcut is optional.

Then start Trimmy from the Start menu. Everything it needs is included: no Python or
ffmpeg to install. It installs just for you, with no admin password, into
`%LOCALAPPDATA%\Programs\Trimmy`.

- **Needs** Windows 10 or 11 (64-bit). An NVIDIA GPU makes saving fast; without one,
  Trimmy uses the CPU, which is slower.
- **Updates:** once a day Trimmy asks GitHub whether a newer version is out (nothing else is
  sent). If there is one, the title bar says **Update available**; click it to open the
  download page, then run the new installer. Your settings are kept. Clicking the version
  number checks straight away. To turn the daily check off, see [Settings](#settings).
- **To uninstall**, use **Settings → Apps**. Your settings stay in `%APPDATA%\Trimmy`;
  delete that folder too to remove every trace.

## How to use it

1. **Pick a clip.** Choose your clips folder at the top (Trimmy remembers it) and click a
   clip. You can also drop any video onto the window, or use "Edit with Trimmy".
2. **Trim the start and end.** Drag the two handles on the timeline, or move the playhead
   and press **Q** (start) or **E** (end).
3. **Cut out the middle (optional).** Press **S** to split at the playhead. Then
   double-click a section, or press **X**, to cut it out. Do the same again to bring it back.
   Cut sections show as stripes.
4. **Choose how to save.**
   - **Overwrite?** unticked saves a copy next to the original, called `name_trimmed.mp4`.
   - **Overwrite?** ticked replaces the original. There is no backup, so be sure.
   - **No audio** ticked saves the clip without sound. It's unticked again for every clip
     you open.
   - To rename the file, type a new name in the box before saving. With Overwrite ticked
     the original is removed; unticked, it's kept. If you only rename and don't trim
     anything, the file is renamed or copied as it is, with no loss of quality.
5. **Save** with the Save button or **Ctrl+S**. When it's done, **Show in folder** opens
   File Explorer at the new file, and **Copy file** copies it, so you can
   paste it into Discord or a folder.

The camera button saves the frame you're on as a PNG next to the clip, and copies it so
you can paste it straight away.

The palette icon in the title bar changes the theme.

The bin icon at the top right deletes the open clip permanently, then opens the next clip in the list.



### Keys

| Key | Does | Also |
| --- | --- | --- |
| Space | play / pause | click the video |
| Shift+Space | play from the start handle | |
| A / D | step back / forward 0.05 seconds | Left / Right |
| Shift+A / Shift+D | step back / forward 0.5 seconds | Shift+Left / Right |
| Q / E | set the start / end at the playhead | I / O |
| S | split at the playhead | |
| Shift+S | remove all splits (cut sections come back; the start/end trim stays) | |
| X | cut the section under the playhead, or bring it back | Delete |
| Ctrl+Z / Ctrl+Shift+Z | undo / redo | Ctrl+Y |
| Ctrl+S | save | |
| Esc | back to the clip list | |
| M | mute | |
| Up / Down | volume | |

## Good to know

- **Video is always re-encoded** to H.264, so cuts are frame-accurate. The quality target is
  a little above the original's bitrate, so the result looks the same as the source.
- **Super-ultrawide clips** (wider or taller than 4096 pixels, such as 5120×1440) are saved
  on the CPU, because NVIDIA's H.264 encoder can't take them. If the GPU refuses any other
  clip, Trimmy also saves it on the CPU instead.
- **Audio:** with a plain start/end trim, the audio is copied untouched. With middle cuts,
  it's re-encoded to AAC (256 kb/s) so the joins are clean.
- **`.webm` clips** are saved as `.mp4` (WebM can't hold H.264), always as a copy.
- **Saving is safe against crashes:** Trimmy writes a temporary file first. It only gets its
  name, or replaces the original, once the save has fully worked.
- **Recordings cut off by a crash** can be trimmed too, as long as the file is one that can
  still be played (`.mkv` usually is, `.mp4` usually isn't).

## Settings

Most settings are remembered as you use the app (folder, theme, how many clips, window size, volume,
the Overwrite box). A few more can only be changed in the settings file:

    %APPDATA%\Trimmy\settings.json

Paste that path into File Explorer's address bar to find it. Close Trimmy before editing it,
or it will write its own values back when it closes. If a value can't be used, Trimmy
ignores it and uses the default.

| Setting | Default | What it does |
| --- | --- | --- |
| `encoder` | `"auto"` | `"auto"` uses the NVIDIA GPU if it works and the CPU if not. `"nvenc"` forces the GPU, `"x264"` forces the CPU. |
| `bitrate_factor` | `1.15` | Quality of saved clips, as a multiple of the original's bitrate (0.1 to 10). Higher means better quality and bigger files. |
| `theme` | `"green"` | `"green"`, `"dracula"`, `"blue"`, `"red"` or `"light"`. Easier to change with the palette icon in the title bar. |
| `accent_color` | `""` | Your own highlight colour for the theme, such as `"#ff8800"`. Empty means the theme's own; picking a theme in the app empties it. |
| `max_recent` | `25` | How many of the newest clips the list shows. Easier to change with the "newest 25" box above the list. |
| `check_updates` | `true` | `false` stops the daily check for a new version. Clicking the version number in the title bar still checks. |
| `video_extensions` | `.mp4 .mkv .mov .webm .avi` | Which file types the clip list shows. |

The right-click menu covers `.mp4 .mkv .mov .webm .avi`. When running from source, you
can change that in the `$extensions` line of `context_menu.ps1` (then run it again).

## Troubleshooting

- **The log:** the log button in the title bar opens Trimmy's log, which records what it did
  and any errors. The file itself is `%APPDATA%\Trimmy\trimmy.log`.
- **Saving is slow:** without an NVIDIA GPU, saving uses the CPU. The log says which one
  each save used (`nvenc` is the GPU, `x264` the CPU).
- **Running from source:** run `python check_setup.py` first; it finds most setup problems.
  "ffmpeg not found" means ffmpeg isn't on your PATH: reinstall it as in step 2 and reopen
  the terminal, or sign out and back in.

## Run from source

For developers, or to run Trimmy without the installer. You need:

| | |
| --- | --- |
| Windows 10 or 11 | Trimmy is Windows-only. |
| [Python](https://www.python.org/downloads/) 3.10 or newer | When installing, tick **"Add python.exe to PATH"**. |
| [ffmpeg](https://ffmpeg.org/download.html) (with ffprobe) | Does the actual cutting and encoding. Must be on your PATH. |
| `libmpv-2.dll` | The video player inside Trimmy. Goes in the Trimmy folder. |
| An NVIDIA GPU (optional) | For fast saving. Without one, Trimmy uses the CPU, which is slower. |

1. **Get Trimmy.** Click the green **Code** button on this page, choose **Download ZIP**,
   and unzip it somewhere permanent (for example `C:\Apps\Trimmy`). Or, with git:
   `git clone` this repository.

2. **Install ffmpeg.** The easiest way is to open a terminal (PowerShell) and run:

       winget install Gyan.FFmpeg

   Close and reopen the terminal afterwards so it sees the new PATH. You can also download
   a build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) and add its `bin` folder to
   your PATH yourself.

3. **Get libmpv.** Download the latest `mpv-dev-x86_64-....7z` from
   [mpv-winbuild-cmake releases](https://github.com/shinchiro/mpv-winbuild-cmake/releases),
   open it with [7-Zip](https://www.7-zip.org/), and copy **`libmpv-2.dll`** into the
   Trimmy folder, next to `Trimmy.pyw`. (It's over 100 MB, which is why it isn't included here.)

4. **Install the Python packages.** In a terminal opened in the Trimmy folder:

       pip install -r requirements.txt

5. **Check everything is in place:**

       python check_setup.py

   Every line should say `[ OK ]`. A `[WARN]` for NVENC only means saving will use the CPU.
   For any `[FAIL]` line, the hint under it says what's missing.

Then double-click **`Trimmy.pyw`**, or run `python -m trimmy` in the Trimmy folder.

Optional extras, each run once:

- **Shortcut:** double-click **`Create Shortcut.bat`**. It puts a Trimmy shortcut on your
  Desktop and in the Start menu, which you can then pin to the taskbar.
- **Right-click menu:** run
  `powershell -ExecutionPolicy Bypass -File context_menu.ps1`. Video files in File Explorer
  then get **"Edit with Trimmy"**, which opens the clip straight in the editor. To take it
  out again, run the same command with `-Remove` on the end.

If you move the Trimmy folder later, run these again so they point to the new place.

## For developers

    python -m tests.test_engine      # edit model and export tests
    python -m tests.test_ui          # screen tests (no video player needed)
    python packaging/build.py        # the installer (see the top of that file for what it needs)

| Path | What's in it |
| --- | --- |
| `trimmy/models.py` | What's kept: a list of time ranges (handles, middle cuts, undo) |
| `trimmy/exporter.py` | ffmpeg export, GPU detection, overwrite and rename |
| `trimmy/player.py` | libmpv preview |
| `trimmy/probe.py` | Reads a clip's length, size, frame rate and tracks with ffprobe |
| `trimmy/settings.py` | The settings file |
| `trimmy/ui/` | Window, clip list, editor, timeline, theme |
| `packaging/` | The installer: PyInstaller and Inno Setup scripts, bundled licences |

Built with [PySide6](https://doc.qt.io/qtforpython/) (Qt), [python-mpv](https://github.com/jaseg/python-mpv)
and [ffmpeg](https://ffmpeg.org/).

## License

[MIT](LICENSE): free to use, change, share and build on, including in other projects.
The icons are from [Lucide](https://lucide.dev/); see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
