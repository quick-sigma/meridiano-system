"""Widgets reutilizables del Sistema (sin lógica de negocio)."""
from __future__ import annotations

from datetime import datetime
from typing import Callable

import markdown as md_lib
from PyQt6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QSizePolicy, QTextBrowser, QVBoxLayout, QWidget,
)

from . import theme
from .icons import icon, pixmap

MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

COMMENT_KINDS = {
    "nota": ("Nota", "#B9C4D0", "#1E2935"),
    "correccion": ("Corrección", "#FFB07A", "#342012"),
    "idea": ("Idea", "#FFD27A", "#30270F"),
    "aprobacion": ("Aprobación", "#7ADBB4", "#102C23"),
    "pregunta": ("Pregunta", "#8FBFFF", "#12243D"),
    "elogio": ("Elogio", "#7ADBB4", "#102C23"),
}
BADGE_TONES = {
    "amber": ("#FFC36B", "rgba(244,166,58,0.13)", "rgba(244,166,58,0.35)"),
    "green": ("#7ADBB4", "rgba(98,211,163,0.12)", "rgba(98,211,163,0.30)"),
    "blue": ("#8FBFFF", "rgba(119,174,245,0.12)", "rgba(119,174,245,0.30)"),
    "red": ("#FF9C9C", "rgba(239,118,118,0.12)", "rgba(239,118,118,0.32)"),
    "purple": ("#C9B6FF", "rgba(185,162,247,0.12)", "rgba(185,162,247,0.30)"),
    "muted": ("#AAB4BE", "rgba(154,163,173,0.10)", "rgba(154,163,173,0.22)"),
    "dark": ("#D5DCE3", "rgba(28,36,48,0.9)", "rgba(52,71,90,0.9)"),
}


def status_tone(status: str) -> str:
    s = (status or "").lower()
    if any(w in s for w in ("publicado", "conectada", "aprobad", "resuelto", "respondido", "lista")):
        return "green"
    if any(w in s for w in ("programado", "listo", "pendiente", "disponible", "revisión", "revision", "abierto")):
        return "amber"
    if any(w in s for w in ("producción", "produccion", "borrador", "archivad")):
        return "muted"
    if any(w in s for w in ("error", "bloquead")):
        return "red"
    if "exportado" in s:
        return "blue"
    return "muted"


def kind_tone(kind: str) -> tuple[str, str, str]:
    return COMMENT_KINDS.get(kind, (kind.capitalize(), "#B9C4D0", "#1E2935"))


def make_button(text: str, icon_name: str | None = None, role: str | None = None,
                color: str | None = None, icon_size: int = 16, on_click: Callable | None = None,
                tooltip: str | None = None, checkable: bool = False) -> QPushButton:
    btn = QPushButton(text)
    if role:
        btn.setProperty("role", role)
    if icon_name:
        ic = color or (("#1A1206" if role == "primary" else theme.MUTED) if color is None else color)
        btn.setIcon(icon(icon_name, ic, icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
    if tooltip:
        btn.setToolTip(tooltip)
    btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    if checkable:
        btn.setCheckable(True)
    if on_click:
        btn.clicked.connect(on_click)
    return btn


def icon_button(icon_name: str, tooltip: str, color: str = theme.MUTED, size: int = 18,
                on_click: Callable | None = None, role: str = "icon") -> QPushButton:
    btn = QPushButton()
    btn.setProperty("role", role)
    btn.setIcon(icon(icon_name, color, size))
    btn.setIconSize(QSize(size, size))
    btn.setToolTip(tooltip)
    btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    btn.setFixedSize(size + 14, size + 14)
    if on_click:
        btn.clicked.connect(on_click)
    return btn


def badge(text: str, tone: str = "muted", size: int = 10, padding: str = "4px 9px") -> QLabel:
    fg, bg, border = BADGE_TONES.get(tone, BADGE_TONES["muted"])
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color:{fg}; background-color:{bg}; border:1px solid {border}; border-radius:10px;"
        f"padding:{padding}; font-size:{size}px; font-weight:700; letter-spacing:0.3px;"
    )
    lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lbl


def kind_badge(kind: str, size: int = 10) -> QLabel:
    label, fg, bg = kind_tone(kind)
    lbl = QLabel(label)
    lbl.setStyleSheet(
        f"color:{fg}; background-color:{bg}; border:none; border-radius:9px;"
        f"padding:3px 8px; font-size:{size}px; font-weight:700;"
    )
    lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return lbl


def label(text: str = "", size: int = 13, color: str = theme.TEXT, weight: QFont.Weight = QFont.Weight.Normal,
          wrap: bool = False, family: str = "Inter", italic: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setFont(theme.font(size, weight, family, italic))
    lbl.setStyleSheet(f"color:{color}; background:transparent;")
    if wrap:
        lbl.setWordWrap(True)
    return lbl


def eyebrow(text: str, color: str = theme.AMBER) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setFont(theme.eyebrow_font(10))
    lbl.setStyleSheet(f"color:{color}; background:transparent;")
    return lbl


def hline(color: str = theme.BORDER_SOFT) -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background-color:{color}; border:none;")
    return f


def clear_layout(layout) -> None:
    while layout is not None and layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def friendly_date(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        dt = datetime.fromisoformat(iso)
        return f"{dt.day} {MONTHS_ES[dt.month - 1]} · {dt.strftime('%H:%M')}"
    except Exception:
        return (iso or "")[:16].replace("T", " ")


def fmt_seconds(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_seconds_precise(seconds: float | None) -> str:
    if seconds is None:
        return "00:00.0"
    seconds = max(0.0, float(seconds))
    m = int(seconds // 60)
    s = seconds % 60
    return f"{m:02d}:{s:04.1f}"


class ElidedLabel(QLabel):
    def __init__(self, text: str = "", mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight, parent=None):
        super().__init__(parent)
        self._full = text
        self._mode = mode
        self.setTextFormat(Qt.TextFormat.PlainText)
        super().setText(text)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def setFullText(self, text: str) -> None:
        self._full = text or ""
        self._apply()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        w = max(10, self.width())
        super().setText(self.fontMetrics().elidedText(self._full, self._mode, w))


class ClickableFrame(QFrame):
    clicked = pyqtSignal()
    doubleClicked = pyqtSignal()

    def __init__(self, parent=None, role: str = "selectable"):
        super().__init__(parent)
        self.setProperty("role", role)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._selected = False

    def set_selected(self, value: bool) -> None:
        if self._selected == value:
            return
        self._selected = value
        self.setProperty("selected", "true" if value else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)


class FlowLayout(QVBoxLayout):
    """Contenedor simple que reacomoda hijos en filas según el ancho disponible."""
    def __init__(self, parent=None, spacing: int = 10, hspacing: int = 10):
        super().__init__(parent)
        self._items: list[QWidget] = []
        self._spacing = spacing
        self._hspacing = hspacing
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addWidget(self, w: QWidget) -> None:  # type: ignore[override]
        self._items.append(w)
        super().addWidget(w)

    def clear_items(self) -> None:
        while self.count():
            item = self.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._items.clear()


class MarkdownView(QTextBrowser):
    MD_CSS = f"""
    body {{ color: {theme.TEXT}; font-family: 'Inter'; font-size: 13.5px; line-height: 1.62; }}
    h1 {{ font-family: 'Fraunces'; font-size: 30px; font-weight: 600; color: {theme.TEXT}; margin-top: 6px; margin-bottom: 14px; }}
    h2 {{ font-family: 'Fraunces'; font-size: 22px; font-weight: 600; color: {theme.TEXT}; margin-top: 26px; margin-bottom: 10px; }}
    h3 {{ font-family: 'Inter'; font-size: 14px; font-weight: 700; color: {theme.AMBER_BRIGHT}; margin-top: 20px; margin-bottom: 8px; letter-spacing: 0.2px; }}
    h4 {{ font-family: 'Inter'; font-size: 13px; font-weight: 700; color: {theme.TEXT}; margin-top: 14px; margin-bottom: 6px; }}
    p {{ margin-top: 6px; margin-bottom: 10px; }}
    a {{ color: {theme.AMBER_BRIGHT}; text-decoration: none; }}
    strong {{ color: {theme.TEXT}; font-weight: 700; }}
    em {{ color: #D9D2C8; }}
    blockquote {{ border-left: 3px solid {theme.AMBER}; background-color: #111922; margin-left: 0px; padding: 10px 14px; color: #D7D1C8; }}
    code {{ background-color: #1B2430; color: #FFCB7D; font-family: 'DejaVu Sans Mono'; font-size: 12px; padding: 2px 5px; }}
    pre {{ background-color: #0D141C; color: #E7E0D6; padding: 12px; border: 1px solid {theme.BORDER}; font-family: 'DejaVu Sans Mono'; font-size: 12px; white-space: pre-wrap; }}
    table {{ border-collapse: collapse; margin-top: 12px; margin-bottom: 14px; width: 100%; }}
    th {{ background-color: #1C2430; color: {theme.AMBER_BRIGHT}; font-weight: 700; text-align: left; padding: 8px 10px; border: 1px solid {theme.BORDER}; }}
    td {{ padding: 7px 10px; border: 1px solid {theme.BORDER}; color: #E4DDD3; vertical-align: top; }}
    ul, ol {{ margin-top: 4px; margin-bottom: 10px; }}
    li {{ margin-bottom: 5px; }}
    hr {{ border: none; border-top: 1px solid {theme.BORDER}; margin-top: 18px; margin-bottom: 18px; }}
    """

    def __init__(self, parent=None, padding: int = 4):
        super().__init__(parent)
        self.setObjectName("markdownView")
        self.setOpenExternalLinks(True)
        self.setOpenLinks(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(padding)
        self.setStyleSheet(f"QTextBrowser#markdownView {{ background:transparent; border:none; color:{theme.TEXT}; }}")
        self.setFont(theme.font(13))
        self._raw = ""

    def set_markdown(self, text: str) -> None:
        self._raw = text or ""
        try:
            body = md_lib.markdown(self._raw, extensions=["tables", "fenced_code", "sane_lists", "nl2br"])
        except Exception:
            body = f"<pre>{self._raw}</pre>"
        html = f"<html><head><style>{self.MD_CSS}</style></head><body>{body}</body></html>"
        self.setHtml(html)
        self.verticalScrollBar().setValue(0)

    def markdown(self) -> str:
        return self._raw


class EmptyState(QWidget):
    actionClicked = pyqtSignal()

    def __init__(self, icon_name: str, title: str, message: str,
                 action_text: str | None = None, action_icon: str | None = "plus", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 34, 28, 34)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico = QLabel()
        ico.setPixmap(pixmap(icon_name, theme.FAINT, 34))
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ico)
        t = label(title, 15, theme.TEXT, QFont.Weight.DemiBold, wrap=True)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        m = label(message, 12, theme.MUTED, wrap=True)
        m.setAlignment(Qt.AlignmentFlag.AlignCenter)
        m.setMaximumWidth(420)
        lay.addWidget(m, 0, Qt.AlignmentFlag.AlignHCenter)
        if action_text:
            btn = make_button(action_text, action_icon, "outline", color=theme.AMBER_BRIGHT)
            btn.clicked.connect(self.actionClicked.emit)
            lay.addSpacing(4)
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)


class Toast:
    _active: list[QLabel] = []

    @classmethod
    def show(cls, widget: QWidget, message: str, kind: str = "ok", duration_ms: int = 2800) -> None:
        win = widget.window() if widget is not None else None
        if win is None:
            return
        color, ico = (theme.GREEN, "check-circle") if kind == "ok" else ((theme.RED, "alert") if kind == "error" else (theme.AMBER, "info"))
        lbl = QLabel(f"  {message}", win)
        lbl.setStyleSheet(
            f"background-color:{theme.PANEL_3}; color:{theme.TEXT}; border:1px solid {theme.BORDER};"
            f"border-left:3px solid {color}; border-radius:10px; padding:11px 16px; font-size:12px; font-weight:600;"
        )
        lbl.setFont(theme.font(12, QFont.Weight.DemiBold))
        lbl.adjustSize()
        lbl.move((win.width() - lbl.width()) // 2, win.height() - lbl.height() - 28)
        lbl.show()
        lbl.raise_()
        cls._active.append(lbl)
        def _remove():
            if lbl in cls._active:
                cls._active.remove(lbl)
            lbl.deleteLater()
        QTimer.singleShot(duration_ms, _remove)


def stat_block(value: str, caption: str, accent: str = theme.TEXT) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    v = label(value, 22, accent, QFont.Weight.DemiBold, family="Fraunces")
    c = label(caption, 11, theme.MUTED)
    lay.addWidget(v)
    lay.addWidget(c)
    return w


def make_search(placeholder: str = "Buscar…", width: int | None = None) -> QLineEdit:
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.addAction(icon("search", theme.FAINT, 16), QLineEdit.ActionPosition.LeadingPosition)
    edit.setClearButtonEnabled(True)
    if width:
        edit.setFixedWidth(width)
    return edit


def make_combo(items: list[str], width: int | None = None) -> QComboBox:
    combo = QComboBox()
    combo.addItems(items)
    if width:
        combo.setFixedWidth(width)
    combo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    return combo


def composer_text(placeholder: str = "Escribe aquí…") -> QPlainTextEdit:
    edit = QPlainTextEdit()
    edit.setPlaceholderText(placeholder)
    edit.setTabChangesFocus(True)
    return edit


def meta_row(key: str, value: str, value_color: str = theme.TEXT, wrap: bool = True) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(14)
    k = label(key, 11, theme.FAINT)
    k.setFixedWidth(132)
    k.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    v = label(value or "—", 12, value_color, wrap=wrap)
    v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lay.addWidget(k)
    lay.addWidget(v, 1)
    return w


def avatar_chip(initials: str, color: str = theme.AMBER, size: int = 34) -> QLabel:
    lbl = QLabel(initials[:2].upper())
    lbl.setFixedSize(size, size)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setStyleSheet(
        f"background-color: rgba(244,166,58,0.14); color:{color}; border:1px solid rgba(244,166,58,0.35);"
        f"border-radius:{size // 2}px; font-weight:800; font-size:{max(10, size // 3)}px;"
    )
    return lbl


class ToggleSwitch(QPushButton):
    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(38, 22)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.toggled.connect(self.update)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        on = self.isChecked()
        bg = QColor(theme.AMBER) if on else QColor(theme.PANEL_3)
        p.setPen(QPen(QColor(theme.BORDER if not on else theme.AMBER), 1))
        p.setBrush(bg)
        p.drawRoundedRect(self.rect().adjusted(1, 3, -1, -3), 8, 8)
        x = self.width() - 17 if on else 4
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1A1206" if on else theme.MUTED))
        p.drawEllipse(x, 5, 12, 12)


class Divider(QLabel):
    def __init__(self, color: str = theme.BORDER_SOFT, vertical: bool = True):
        super().__init__()
        self.setFixedWidth(1 if vertical else 0)
        self.setFixedHeight(0 if vertical else 1)
        self.setStyleSheet(f"background-color:{color}; border:none;")