"""Progress on the window's taskbar button, through Windows' ITaskbarList3."""
from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes

_CLSID_TASKBAR = uuid.UUID("56fdf344-fd6d-11d0-958a-006097c9a090").bytes_le
_IID_TASKBAR3 = uuid.UUID("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf").bytes_le
_HR_INIT, _SET_VALUE, _SET_STATE = 3, 9, 10       # positions in the interface's method table
_NO_PROGRESS, _NORMAL = 0, 2
_CLSCTX_INPROC = 1

_taskbar: ctypes.c_void_p | None = None


def _call(index: int, *args) -> int:
    """Call one of the interface's methods. args are ctypes values."""
    table = ctypes.cast(_taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *map(type, args))(table[index])
    return method(_taskbar, *args)


def _connect() -> bool:
    global _taskbar
    if _taskbar is None:
        found = ctypes.c_void_p()
        # Qt has already started COM on this thread; without it this just fails
        if ctypes.WinDLL("ole32").CoCreateInstance(_CLSID_TASKBAR, None, _CLSCTX_INPROC,
                                                   _IID_TASKBAR3, ctypes.byref(found)) != 0:
            return False
        _taskbar = found
        _call(_HR_INIT)
    return True


def show_progress(hwnd: int, fraction: float | None) -> bool:
    """Fill the taskbar button up to fraction (0 to 1); None clears it. False if Windows
    refused, which is harmless: the bar in the window is still there."""
    if not _connect():
        return False
    window = wintypes.HWND(hwnd)
    if fraction is None:
        return _call(_SET_STATE, window, ctypes.c_int(_NO_PROGRESS)) == 0
    return (_call(_SET_STATE, window, ctypes.c_int(_NORMAL)) == 0
            and _call(_SET_VALUE, window, ctypes.c_ulonglong(int(fraction * 1000)),
                      ctypes.c_ulonglong(1000)) == 0)
