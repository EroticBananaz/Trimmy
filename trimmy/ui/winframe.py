"""Windows snapping for our frameless window.

Windows only snaps windows (drag to the top to maximize, to a side for half the
screen, Win+arrows) that have a normal frame. So the window gets one, and is then
told that the frame takes up no space, which keeps it invisible.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtGui import QGuiApplication

GWL_STYLE = -16
FRAME = 0x00C00000 | 0x00040000 | 0x00020000 | 0x00010000   # caption, thick frame, min/max box
SWP_FRAME_ONLY = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # no size/move/z-order/activate
WM_NCCALCSIZE = 0x0083


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def _user32():
    u = ctypes.WinDLL("user32")
    u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    u.IsZoomed.argtypes = [wintypes.HWND]
    u.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    u.MonitorFromRect.restype = wintypes.HMONITOR
    u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]
    return u


_u = None


def allow_snapping(hwnd: int) -> None:
    global _u
    if QGuiApplication.platformName() != "windows":       # offscreen, in the tests
        return
    _u = _u or _user32()
    style = _u.GetWindowLongW(hwnd, GWL_STYLE)
    if style & FRAME != FRAME:
        _u.SetWindowLongW(hwnd, GWL_STYLE, style | FRAME)
        _u.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAME_ONLY)


def handle_native(message: int) -> bool:
    """True if this was Windows asking how much room the frame takes: none."""
    msg = wintypes.MSG.from_address(message)
    if _u is None or msg.message != WM_NCCALCSIZE or not msg.wParam:
        return False
    if _u.IsZoomed(msg.hWnd):
        # A maximized window is made larger than the screen by the width of its
        # frame; without a visible frame that would cut off our own edges.
        rect = wintypes.RECT.from_address(msg.lParam)
        info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
        if _u.GetMonitorInfoW(_u.MonitorFromRect(ctypes.byref(rect), 2), ctypes.byref(info)):
            ctypes.memmove(msg.lParam, ctypes.byref(info.work), ctypes.sizeof(rect))
    return True
