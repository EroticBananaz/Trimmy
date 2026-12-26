"""The color themes and the app-wide stylesheet: flat, with one highlight color.

The colors below are module variables that apply() fills in, so painting code that reads
theme.ACCENT and so on always gets the current theme. Icons are pictures and have to be
drawn again after a change: see icons.recolor.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from ..settings import Settings

_ROLES = ("BG", "PANEL", "PANEL_HI", "BORDER", "GROOVE", "GROOVE_HI", "WELL", "TEXT", "MUTED", "ACCENT")
# GROOVE: slider and scroll bar tracks, the stripes of cut sections. WELL: behind thumbnails.
_COLORS = {
    "green": ("#121214", "#1a1a1d", "#212125", "#2b2b30", "#34343a", "#46464d", "#0e0e10",
              "#e8e8ea", "#8b8b92", "#22c55e"),
    "dracula": ("#21222c", "#282a36", "#343746", "#44475a", "#4d5066", "#626685", "#191a21",
                "#f8f8f2", "#a3a8c7", "#bd93f9"),
    "blue": ("#0f1520", "#161e2c", "#1e283a", "#2a374d", "#33425b", "#475a7a", "#0a0f17",
             "#e6ebf3", "#8c9ab2", "#5aa2ff"),
    "red": ("#151112", "#1e1819", "#282021", "#392c2e", "#443538", "#5b484b", "#0f0b0c",
            "#efe8e8", "#a39394", "#ff5c61"),
    "light": ("#f4f4f6", "#ffffff", "#e9e9ed", "#d6d6dc", "#cbcbd2", "#a9a9b3", "#e3e3e8",
              "#1b1b1f", "#5f5f68", "#15803d"),
}
NAMES = {"green": "Dark green", "dracula": "Dracula", "blue": "Midnight blue",
         "red": "Crimson", "light": "Light"}

BG = PANEL = PANEL_HI = BORDER = GROOVE = GROOVE_HI = WELL = TEXT = MUTED = ACCENT = ""
ON_ACCENT = ""           # text and icons on top of ACCENT

_QSS = """
* { font-family: "Segoe UI", sans-serif; font-size: 11pt; }
QWidget { background: @BG@; color: @TEXT@; }
QLabel { background: transparent; }
QLabel#muted { color: @MUTED@; }
QLabel#title { font-size: 12pt; font-weight: 600; }
QCheckBox { font-size: 10pt; }
QLabel#toast { color: @ACCENT@; font-weight: 600; }
QToolTip { background: @PANEL_HI@; color: @TEXT@; border: 1px solid @BORDER@; padding: 4px 8px; }

QPushButton { background: transparent; border: none; color: @TEXT@; }
QPushButton#pill { border: 1px solid @ACCENT@; color: @ACCENT@; border-radius: 8px;
                   padding: 6px 18px; font-weight: 600; }
QPushButton#pill:hover { background: rgba(@ACCENT_RGB@, 0.14); }
QPushButton#pill:disabled { border-color: @BORDER@; color: @MUTED@; }
QPushButton#danger { background: #c42b1c; color: #ffffff; border-radius: 8px;
                     padding: 7px 22px; font-weight: 700; }
QPushButton#danger:hover { background: #d8402f; }
QPushButton#primary { background: @ACCENT@; color: @ON_ACCENT@; border-radius: 8px;
                      padding: 7px 22px; font-weight: 700; }
QPushButton#primary:hover { background: @ACCENT_HI@; }
QPushButton#primary:disabled { background: @PANEL_HI@; color: @MUTED@; }
QPushButton#icon { border-radius: 8px; padding: 6px; }
QPushButton#icon:hover { background: @PANEL_HI@; }
QPushButton#ghost { color: @MUTED@; border-radius: 8px; padding: 6px 10px; }
QPushButton#ghost:hover { background: @PANEL_HI@; color: @TEXT@; }
QPushButton#play { border: 1px solid @ACCENT@; border-radius: 19px; padding: 0px; }
QPushButton#play:hover { background: rgba(@ACCENT_RGB@, 0.14); }
QPushButton#winbtn { border-radius: 0px; padding: 0px; }
QPushButton#winbtn:hover { background: @PANEL_HI@; }
QPushButton#closebtn { border-radius: 0px; padding: 0px; }
QPushButton#closebtn:hover { background: #c42b1c; }
QPushButton#version { color: @MUTED@; font-size: 10pt; padding: 4px 8px; margin-left: 2px;
                      border-radius: 6px; }
QPushButton#update { color: @ACCENT@; font-size: 10pt; font-weight: 600; padding: 4px 8px;
                     margin-left: 2px; border-radius: 6px; }
QPushButton#update:hover, QPushButton#version:hover { background: @PANEL_HI@; }
QPushButton#count { color: @TEXT@; background: @PANEL@; border: 1px solid @BORDER@;
                    border-radius: 8px; padding: 3px 6px 3px 10px; margin: 0px 2px; }
QPushButton#count:hover { border-color: @ACCENT@; background: @PANEL_HI@; }

QMenu { background: @PANEL_HI@; border: 1px solid @BORDER@; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 6px 28px 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: rgba(@ACCENT_RGB@, 0.18); }
QMenu::item:checked { color: @ACCENT@; font-weight: 600; }
QMenu::indicator { width: 0px; }
QMenu::icon { padding-left: 10px; }

QFrame#bar { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px; }
QFrame#bar QLineEdit { background: transparent; border: none; color: @TEXT@; padding: 8px 4px; }
QFrame#bar QPushButton, QFrame#bar QLabel { background: transparent; }
QFrame#clipRow { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px; }
QFrame#clipRow:hover { background: @PANEL_HI@; border-color: @ACCENT@; }
QLabel#thumb { background: @WELL@; border-radius: 8px; }
QFrame#line { background: @BORDER@; max-height: 1px; min-height: 1px; border: none; }

QLineEdit#name { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 8px; padding: 5px 9px; }
QLineEdit#name:focus { border-color: @ACCENT@; }
QLineEdit#name:disabled { color: @MUTED@; }

QProgressBar { background: @PANEL_HI@; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: @ACCENT@; border-radius: 4px; }

QSlider::groove:horizontal { height: 4px; background: @GROOVE@; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @ACCENT@; border-radius: 2px; }
QSlider::handle:horizontal { background: @TEXT@; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
QSlider::handle:horizontal:hover { background: @ACCENT@; }

QPlainTextEdit#log { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px;
                     padding: 8px; font-family: Consolas, monospace; font-size: 10pt;
                     selection-background-color: rgba(@ACCENT_RGB@, 0.35); }
QDialog { background: @BG@; }

QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: @GROOVE@; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @GROOVE_HI@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QMessageBox { background: @PANEL@; }
"""


def _lighten(hex_color: str, f: float = 0.18) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (int(c + (255 - c) * f) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def luminance(hex_color: str) -> float:
    """How bright a color looks, 0 to 1 (WCAG relative luminance)."""
    parts = (QColor(hex_color).redF(), QColor(hex_color).greenF(), QColor(hex_color).blueF())
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _stylesheet() -> str:
    out = _QSS
    rgb = ", ".join(map(str, QColor(ACCENT).getRgb()[:3]))
    for role in _ROLES + ("ON_ACCENT",):
        out = out.replace(f"@{role}@", globals()[role])
    return out.replace("@ACCENT_RGB@", rgb).replace("@ACCENT_HI@", _lighten(ACCENT))


def apply(settings: Settings) -> None:
    """Switch the whole app to the theme in the settings."""
    g = globals()
    g.update(zip(_ROLES, _COLORS[settings.theme]))
    g["ACCENT"] = settings.accent_color or ACCENT
    g["ON_ACCENT"] = "#07140c" if luminance(ACCENT) > 0.18 else "#ffffff"
    app = QApplication.instance()
    # Windows draws the title bars of message boxes and the log window: match those too
    app.styleHints().setColorScheme(
        Qt.ColorScheme.Light if luminance(BG) > 0.18 else Qt.ColorScheme.Dark)
    app.setStyleSheet(_stylesheet())


def swatch(name: str) -> QPixmap:
    """A small sample of a theme: its background with a dot of its highlight color."""
    colors = dict(zip(_ROLES, _COLORS[name]))
    pm = QPixmap(36, 36)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(colors["GROOVE_HI"]), 1))
    p.setBrush(QColor(colors["BG"]))
    p.drawEllipse(1, 1, 16, 16)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colors["ACCENT"]))
    p.drawEllipse(5, 5, 8, 8)
    p.end()
    return pm
