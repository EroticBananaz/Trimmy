# Trimmy

A quick, simple video trimmer for Windows. Personal use.

## Run it
Double-click `Trimmy.pyw`  (or run `python -m trimmy`).
Keep `libmpv-2.dll` in this folder (or anywhere on your PATH).

## Launcher shortcut
Run `Create Shortcut.bat` once. It puts a Trimmy shortcut (green scissors icon) on your
Desktop and in the Start menu. Right-click it to pin to the taskbar or Start.
If you ever move this folder, run it again.

## Right-click "Edit with Trimmy"
Run `powershell -ExecutionPolicy Bypass -File context_menu.ps1` once. Video files in
File Explorer then get an "Edit with Trimmy" option that opens the clip straight in the
editor. If you move this folder, run it again. To take it out, add `-Remove`.

## Using it
1. Pick your clips folder (it remembers it). Click a clip, or drop any video on the window.
2. Drag the green end handles to trim the start and end, or press Q / E (or I / O) at the playhead.
3. Optional middle cut: press S to split at the playhead, then double-click a section
   (or press X or Delete) to cut it out. Do it again to bring it back.
4. Tick "Overwrite?" to replace the original, or leave it off to save `name_trimmed.mp4`
   next to it. Click Save. "Show in folder" then opens File Explorer at the saved file.
5. To rename, type another name in the box next to "Overwrite?" before saving. Ticked, the
   original is deleted; unticked, it's kept. Without a trim the file is only renamed or
   copied, so it loses no quality.
6. The bin icon at the top right deletes the open file for good (it asks first, and doesn't
   use the Recycle Bin), then opens the next clip in the list.

Drag the window to the top of the screen to maximize it, or to a side for half the screen.

Keys, all within reach of the left hand:

| Key | Does | Also |
| --- | --- | --- |
| Space | play / pause | click the video |
| A / D | back / forward 0.05 seconds | Left / Right |
| Shift+A / Shift+D | back / forward 0.5 seconds | Shift+Left / Right |
| Q / E | set start / end at the playhead | I / O |
| S | split at the playhead | |
| Shift+S | remove all splits; cut sections come back, the start / end trim stays | |
| X | cut the section, or bring it back | Delete |
| Ctrl+Z / Ctrl+Shift+Z | undo / redo | Ctrl+Y |
| Ctrl+S | save | |
| Esc | back to the list | |

M mutes, Up / Down change the volume.

## Checks
    python check_setup.py            # is this PC ready?
    python -m tests.test_engine      # export engine tests
    python -m tests.test_ui          # screen tests (no video player needed)

## Layout
    trimmy/models.py    what's kept (list of ranges; handles, middle cuts, undo-ready)
    trimmy/exporter.py  ffmpeg re-encode, Overwrite? logic, all audio tracks
    trimmy/player.py    libmpv preview
    trimmy/ui/          theme, icons, title bar, timeline, picker, editor, window
    trimmy/settings.py  settings file (%APPDATA%\Trimmy\settings.json)
