"""Colors and the app-wide stylesheet: dark, flat, one accent color."""
BG = "#121214"
PANEL = "#1a1a1d"
PANEL_HI = "#212125"
BORDER = "#2b2b30"
TEXT = "#e8e8ea"
MUTED = "#8b8b92"

_QSS = """
* { font-family: "Segoe UI", sans-serif; font-size: 10pt; }
QWidget { background: @BG@; color: @TEXT@; }
QLabel { background: transparent; }
QLabel#muted { color: @MUTED@; }
QLabel#title { font-size: 12pt; font-weight: 600; }
QLabel#toast { color: @ACCENT@; font-weight: 600; }
QToolTip { background: @PANEL_HI@; color: @TEXT@; border: 1px solid @BORDER@; padding: 4px 8px; }

QPushButton { background: transparent; border: none; color: @TEXT@; }
QPushButton#pill { border: 1px solid @ACCENT@; color: @ACCENT@; border-radius: 17px;
                   padding: 6px 18px; font-weight: 600; }
QPushButton#pill:hover { background: rgba(@ACCENT_RGB@, 0.14); }
QPushButton#pill:disabled { border-color: @BORDER@; color: @MUTED@; }
QPushButton#danger { background: #c42b1c; color: #ffffff; border-radius: 17px;
                     padding: 7px 22px; font-weight: 700; }
QPushButton#danger:hover { background: #d8402f; }
QPushButton#primary { background: @ACCENT@; color: #07140c; border-radius: 17px;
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
QPushButton#version { color: @MUTED@; font-size: 9pt; padding: 4px 8px; margin-left: 2px;
                      border-radius: 6px; }
QPushButton#version:hover { background: @PANEL_HI@; }
QPushButton#count { color: @TEXT@; background: @PANEL@; border: 1px solid @BORDER@;
                    border-radius: 8px; padding: 3px 6px 3px 10px; margin: 0px 2px; }
QPushButton#count:hover { border-color: @ACCENT@; background: @PANEL_HI@; }

QMenu { background: @PANEL_HI@; border: 1px solid @BORDER@; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 6px 28px 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: rgba(@ACCENT_RGB@, 0.18); }
QMenu::item:checked { color: @ACCENT@; font-weight: 600; }
QMenu::indicator { width: 0px; }

QFrame#bar { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px; }
QFrame#bar QLineEdit { background: transparent; border: none; color: @TEXT@; padding: 8px 4px; }
QFrame#bar QPushButton, QFrame#bar QLabel { background: transparent; }
QFrame#clipRow { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px; }
QFrame#clipRow:hover { background: @PANEL_HI@; border-color: @ACCENT@; }
QFrame#line { background: @BORDER@; max-height: 1px; min-height: 1px; border: none; }

QLineEdit#name { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 8px; padding: 5px 9px; }
QLineEdit#name:focus { border-color: @ACCENT@; }
QLineEdit#name:disabled { color: @MUTED@; }

QProgressBar { background: @PANEL_HI@; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: @ACCENT@; border-radius: 4px; }

QSlider::groove:horizontal { height: 4px; background: #34343a; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @ACCENT@; border-radius: 2px; }
QSlider::handle:horizontal { background: @TEXT@; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
QSlider::handle:horizontal:hover { background: @ACCENT@; }

QPlainTextEdit#log { background: @PANEL@; border: 1px solid @BORDER@; border-radius: 12px;
                     padding: 8px; font-family: Consolas, monospace; font-size: 9pt;
                     selection-background-color: rgba(@ACCENT_RGB@, 0.35); }
QDialog { background: @BG@; }

QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #34343a; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #46464d; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QMessageBox { background: @PANEL@; }
"""


def _lighten(hex_color: str, f: float = 0.18) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (int(c + (255 - c) * f) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def stylesheet(accent: str) -> str:
    h = accent.lstrip("#")
    rgb = ", ".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    out = _QSS
    for k, v in {"@BG@": BG, "@PANEL@": PANEL, "@PANEL_HI@": PANEL_HI, "@BORDER@": BORDER,
                 "@TEXT@": TEXT, "@MUTED@": MUTED, "@ACCENT_RGB@": rgb,
                 "@ACCENT_HI@": _lighten(accent), "@ACCENT@": accent}.items():
        out = out.replace(k, v)
    return out
