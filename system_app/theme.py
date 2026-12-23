"""Tema visual MERIDIANO System: paleta del tratado, tipografías y QSS."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QColor, QFont, QFontDatabase

from .paths import ASSETS_DIR

# Paleta oficial del Tratado del Canal
BG = "#0B0F14"
BG_DEEP = "#070A0E"
PANEL = "#10171F"
PANEL_2 = "#151E28"
PANEL_3 = "#1C2430"
PANEL_HOVER = "#222E3C"
BORDER = "#24303D"
BORDER_SOFT = "#1A2430"
TEXT = "#F2EADF"
MUTED = "#9AA3AD"
FAINT = "#64707D"
AMBER = "#F4A63A"
AMBER_BRIGHT = "#FFBE63"
AMBER_DARK = "#B87825"
COPPER = "#C67B2E"
GREEN = "#62D3A3"
GREEN_BG = "#132A23"
RED = "#EF7676"
RED_BG = "#2B181C"
BLUE = "#77AEF5"
BLUE_BG = "#152338"
PURPLE = "#B9A2F7"
PURPLE_BG = "#211B35"
OBSIDIAN = "#0B0F14"

_FONTS_LOADED = False


def load_fonts() -> None:
    global _FONTS_LOADED
    if _FONTS_LOADED:
        return
    fonts_dir = ASSETS_DIR / "fonts"
    for name in ("Inter.ttf", "Fraunces.ttf", "Fraunces-Italic.ttf"):
        p = fonts_dir / name
        if p.exists():
            QFontDatabase.addApplicationFont(str(p))
    _FONTS_LOADED = True


def font(size: int = 13, weight: QFont.Weight = QFont.Weight.Normal, family: str = "Inter",
         italic: bool = False) -> QFont:
    f = QFont(family)
    f.setPixelSize(max(1, int(round(size))))
    f.setWeight(weight)
    f.setItalic(italic)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def display_font(size: int = 32, weight: QFont.Weight = QFont.Weight.DemiBold, italic: bool = False) -> QFont:
    return font(size, weight, "Fraunces", italic)


def eyebrow_font(size: int = 11) -> QFont:
    f = font(size, QFont.Weight.DemiBold)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.6)
    return f


def qcolor(hex_color: str, alpha: int | None = None) -> QColor:
    c = QColor(hex_color)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def build_qss() -> str:
    return f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    selection-background-color: #6B4A1F;
    selection-color: {TEXT};
}}
QMainWindow, QDialog, QMessageBox {{
    background-color: {BG};
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background-color: {PANEL_3};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 12px;
}}
QPushButton {{
    background-color: {PANEL_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
    font-size: 12px;
}}
QPushButton:hover {{
    background-color: {PANEL_HOVER};
    border-color: #34475A;
}}
QPushButton:pressed {{
    background-color: {PANEL_3};
}}
QPushButton:disabled {{
    color: {FAINT};
    background-color: {PANEL};
    border-color: {BORDER_SOFT};
}}
QPushButton[role="primary"] {{
    background-color: {AMBER};
    color: #1A1206;
    border: 1px solid {AMBER};
    font-weight: 700;
}}
QPushButton[role="primary"]:hover {{
    background-color: {AMBER_BRIGHT};
    border-color: {AMBER_BRIGHT};
}}
QPushButton[role="primary"]:disabled {{
    background-color: #5A4525;
    border-color: #5A4525;
    color: #B5A48C;
}}
QPushButton[role="ghost"] {{
    background-color: transparent;
    border-color: transparent;
    color: {MUTED};
}}
QPushButton[role="ghost"]:hover {{
    background-color: {PANEL_2};
    color: {TEXT};
}}
QPushButton[role="outline"] {{
    background-color: transparent;
    border: 1px solid {BORDER};
    color: {TEXT};
}}
QPushButton[role="outline"]:hover {{
    border-color: {AMBER};
    color: {AMBER_BRIGHT};
    background-color: rgba(244, 166, 58, 0.06);
}}
QPushButton[role="danger"] {{
    background-color: transparent;
    border: 1px solid #4A2A2E;
    color: {RED};
}}
QPushButton[role="danger"]:hover {{
    background-color: {RED_BG};
    border-color: {RED};
}}
QPushButton[role="chip"] {{
    background-color: transparent;
    border: 1px solid {BORDER};
    color: {MUTED};
    border-radius: 15px;
    padding: 5px 12px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="chip"]:hover {{
    color: {TEXT};
    border-color: #3D4E61;
}}
QPushButton[role="chip"]:checked {{
    background-color: rgba(244, 166, 58, 0.14);
    border-color: {AMBER};
    color: {AMBER_BRIGHT};
}}
QPushButton[role="tab"] {{
    background-color: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    padding: 10px 4px 11px 4px;
    margin-right: 22px;
    color: {MUTED};
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[role="tab"]:hover {{
    color: {TEXT};
}}
QPushButton[role="tab"]:checked {{
    color: {AMBER_BRIGHT};
    border-bottom: 2px solid {AMBER};
}}
QPushButton[role="seg"] {{
    background-color: transparent;
    border: none;
    border-radius: 7px;
    padding: 6px 10px;
    color: {MUTED};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="seg"]:hover {{
    color: {TEXT};
}}
QPushButton[role="seg"]:checked {{
    background-color: {PANEL_3};
    color: {TEXT};
}}
QPushButton[role="icon"] {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px;
}}
QPushButton[role="icon"]:hover {{
    background-color: {PANEL_2};
    border-color: {BORDER};
}}
QPushButton[role="card"] {{
    background-color: {PANEL};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
    padding: 14px;
    text-align: left;
}}
QPushButton[role="card"]:hover {{
    border-color: {BORDER};
    background-color: {PANEL_2};
}}
QPushButton[role="card"]:checked {{
    border-color: {AMBER};
    background-color: #171C1F;
}}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {BG_DEEP};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 9px 11px;
    font-size: 13px;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
    border: 1px solid {AMBER};
    background-color: #0A0F15;
}}
QLineEdit::placeholder {{
    color: {FAINT};
}}
QTextEdit, QPlainTextEdit {{
    padding: 10px;
}}
QComboBox {{
    background-color: {PANEL_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 28px 7px 11px;
    font-size: 12px;
    font-weight: 600;
}}
QComboBox:hover {{
    border-color: #3A4D60;
    background-color: {PANEL_HOVER};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: {PANEL_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    selection-background-color: {PANEL_3};
    outline: none;
    padding: 4px;
}}
QMenu {{
    background-color: {PANEL_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 26px 8px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: {PANEL_3};
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px 0px 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: #2A3746;
    min-height: 34px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #475A70;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 0px 2px 0px 2px;
}}
QScrollBar::handle:horizontal {{
    background: #2A3746;
    min-width: 34px;
    border-radius: 4px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #475A70;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
}}
QSplitter::handle {{
    background: transparent;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #2A3746;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {AMBER};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
    background: {AMBER_BRIGHT};
    border: 2px solid #2A1B07;
}}
QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
}}
QCheckBox {{
    spacing: 8px;
    color: {TEXT};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {BORDER};
    background: {BG_DEEP};
}}
QCheckBox::indicator:checked {{
    background: {AMBER};
    border-color: {AMBER};
}}
QProgressBar {{
    background: {PANEL_2};
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {AMBER};
    border-radius: 4px;
}}
QFrame[role="panel"] {{
    background-color: {PANEL};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame[role="panel-soft"] {{
    background-color: {PANEL_2};
    border: 1px solid {BORDER_SOFT};
    border-radius: 12px;
}}
QFrame[role="divider"] {{
    background-color: {BORDER_SOFT};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QFrame[role="sidebar"] {{
    background-color: #090D12;
    border-right: 1px solid {BORDER_SOFT};
}}
QFrame[role="rail"] {{
    background-color: #070A0E;
    border-right: 1px solid {BORDER_SOFT};
}}
QFrame[role="topbar"] {{
    background-color: {BG};
    border-bottom: 1px solid {BORDER_SOFT};
}}
QFrame[role="listpane"] {{
    background-color: {PANEL};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame[role="commentpane"] {{
    background-color: #0D131A;
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame[role="toast"] {{
    background-color: {PANEL_3};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame[role="banner"] {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #151C21, stop:0.55 #10171F, stop:1 #0D131A);
    border: 1px solid {BORDER_SOFT};
    border-radius: 16px;
}}
QFrame[role="card"] {{
    background-color: {PANEL};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame[role="card-soft"] {{
    background-color: rgba(21, 30, 40, 0.72);
    border: 1px solid {BORDER_SOFT};
    border-radius: 12px;
}}
QFrame[role="selectable"] {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
}}
QFrame[role="selectable"]:hover {{
    background-color: {PANEL_2};
}}
QFrame[role="selectable"][selected="true"] {{
    background-color: #182028;
    border: 1px solid rgba(244, 166, 58, 0.72);
}}
QFrame[role="notice"] {{
    background-color: #121A22;
    border: 1px solid {BORDER_SOFT};
    border-left: 3px solid {AMBER};
    border-radius: 8px;
}}
QTextBrowser {{
    background: transparent;
    border: none;
    color: {TEXT};
    selection-background-color: #6B4A1F;
}}
QTextBrowser#markdownView {{
    background: transparent;
    border: none;
    padding: 0px;
}}
"""
