"""Diálogos modales coherentes con el tema (sin QMessageBox nativo)."""
from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import make_button, hline, icon_button


class BaseDialog(QDialog):
    def __init__(self, parent=None, title: str = "", subtitle: str = "", width: int = 560, height: int | None = None):
        super().__init__(parent)
        self.setWindowTitle(title or "System")
        self.setModal(True)
        self.setMinimumWidth(width)
        if height:
            self.resize(width, height)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(26, 22, 26, 22)
        self._root.setSpacing(14)
        head = QHBoxLayout()
        head.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self._title = QLabel(title)
        self._title.setFont(theme.display_font(24, QFont.Weight.DemiBold))
        self._title.setStyleSheet(f"color:{theme.TEXT};")
        titles.addWidget(self._title)
        if subtitle:
            self._subtitle = QLabel(subtitle)
            self._subtitle.setWordWrap(True)
            self._subtitle.setFont(theme.font(12))
            self._subtitle.setStyleSheet(f"color:{theme.MUTED};")
            titles.addWidget(self._subtitle)
        head.addLayout(titles, 1)
        close = icon_button("x", "Cerrar", theme.MUTED, 16, self.reject)
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self._root.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self._root.addLayout(self.body, 1)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(10)
        self._root.addLayout(self.footer)

    def add_footer(self, save_text: str = "Guardar", on_save: Callable | None = None,
                   cancel_text: str = "Cancelar", danger: bool = False,
                   primary_icon: str | None = "check") -> QPushButton:
        cancel = make_button(cancel_text, None, "ghost", color=theme.MUTED)
        cancel.clicked.connect(self.reject)
        self.footer.addWidget(cancel)
        self.footer.addStretch(1)
        save = make_button(save_text, primary_icon, "danger" if danger else "primary",
                           color=theme.RED if danger else "#1A1206")
        if on_save:
            save.clicked.connect(on_save)
        self.footer.addWidget(save)
        return save


class ConfirmDialog(BaseDialog):
    def __init__(self, parent, title: str, message: str, confirm_text: str = "Eliminar", danger: bool = True):
        super().__init__(parent, title, "", 460)
        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setFont(theme.font(13))
        lbl.setStyleSheet(f"color:{theme.MUTED}; line-height:1.5;")
        self.body.addWidget(lbl)
        self.add_footer(confirm_text, self.accept, "Cancelar", danger=danger,
                        primary_icon="trash" if danger else "check")


def confirm(parent, title: str, message: str, confirm_text: str = "Eliminar", danger: bool = True) -> bool:
    dlg = ConfirmDialog(parent, title, message, confirm_text, danger)
    return dlg.exec() == QDialog.DialogCode.Accepted


class TextPromptDialog(BaseDialog):
    def __init__(self, parent, title: str, subtitle: str = "", text: str = "", label_text: str = "",
                 placeholder: str = "", save_text: str = "Guardar", multiline: bool = True,
                 width: int = 620):
        super().__init__(parent, title, subtitle, width)
        if label_text:
            l = QLabel(label_text)
            l.setFont(theme.font(11, QFont.Weight.DemiBold))
            l.setStyleSheet(f"color:{theme.MUTED};")
            self.body.addWidget(l)
        if multiline:
            self.edit = QPlainTextEdit(text)
            self.edit.setPlaceholderText(placeholder)
            self.edit.setMinimumHeight(160)
            self.body.addWidget(self.edit)
        else:
            self.edit = QLineEdit(text)
            self.edit.setPlaceholderText(placeholder)
            self.body.addWidget(self.edit)
        self.add_footer(save_text, self._accept)
        self._value = ""

    def _accept(self) -> None:
        self._value = self.edit.toPlainText().strip() if isinstance(self.edit, QPlainTextEdit) else self.edit.text().strip()
        if self._value:
            self.accept()

    def value(self) -> str:
        return self._value


def prompt_text(parent, title: str, subtitle: str = "", text: str = "", label_text: str = "",
                placeholder: str = "", save_text: str = "Guardar", multiline: bool = True,
                width: int = 620) -> str | None:
    dlg = TextPromptDialog(parent, title, subtitle, text, label_text, placeholder, save_text, multiline, width)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.value()
    return None


class FormDialog(BaseDialog):
    """Formulario genérico por campos.

    Cada campo: {"key", "label", "type": text|textarea|combo|checkbox, "value", "options",
                 "placeholder", "height", "hint"}
    """

    def __init__(self, parent, title: str, subtitle: str = "", fields: list[dict[str, Any]] | None = None,
                 save_text: str = "Guardar", width: int = 620, height: int | None = None):
        super().__init__(parent, title, subtitle, width, height)
        self._fields = fields or []
        self._widgets: dict[str, QWidget] = {}
        self._result: dict[str, Any] = {}
        self._build()
        self.add_footer(save_text, self._accept)

    def _build(self) -> None:
        container = QWidget()
        form = QVBoxLayout(container)
        form.setContentsMargins(0, 0, 6, 0)
        form.setSpacing(12)
        for f in self._fields:
            wrap = QVBoxLayout()
            wrap.setSpacing(5)
            key = f["key"]
            ftype = f.get("type", "text")
            if ftype == "checkbox":
                cb = QCheckBox(f.get("label", key))
                cb.setChecked(bool(f.get("value")))
                cb.setFont(theme.font(12.5))
                self._widgets[key] = cb
                form.addWidget(cb)
                if f.get("hint"):
                    hint = QLabel(f["hint"])
                    hint.setWordWrap(True)
                    hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11px; margin-left:24px;")
                    form.addWidget(hint)
                continue
            lbl = QLabel(f.get("label", key))
            lbl.setFont(theme.font(11, QFont.Weight.DemiBold))
            lbl.setStyleSheet(f"color:{theme.MUTED};")
            wrap.addWidget(lbl)
            if ftype == "textarea":
                w = QPlainTextEdit(str(f.get("value") or ""))
                w.setPlaceholderText(f.get("placeholder", ""))
                w.setMinimumHeight(int(f.get("height", 120)))
                w.setTabChangesFocus(True)
                wrap.addWidget(w)
            elif ftype == "combo":
                w = QComboBox()
                options = f.get("options") or []
                for opt in options:
                    if isinstance(opt, tuple):
                        w.addItem(str(opt[0]), opt[1])
                    else:
                        w.addItem(str(opt), opt)
                val = f.get("value")
                if val is not None:
                    idx = w.findData(val)
                    if idx < 0:
                        idx = w.findText(str(val))
                    if idx >= 0:
                        w.setCurrentIndex(idx)
                wrap.addWidget(w)
            else:
                w = QLineEdit(str(f.get("value") or ""))
                w.setPlaceholderText(f.get("placeholder", ""))
                wrap.addWidget(w)
            if f.get("hint"):
                hint = QLabel(f["hint"])
                hint.setWordWrap(True)
                hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
                wrap.addWidget(hint)
            self._widgets[key] = w
            form.addLayout(wrap)
        form.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(container)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.addWidget(scroll, 1)

    def set_field(self, key: str, value: Any) -> None:
        w = self._widgets.get(key)
        if isinstance(w, QLineEdit):
            w.setText(str(value))
        elif isinstance(w, QPlainTextEdit):
            w.setPlainText(str(value))
        elif isinstance(w, QComboBox):
            idx = w.findData(value)
            if idx >= 0:
                w.setCurrentIndex(idx)
        elif isinstance(w, QCheckBox):
            w.setChecked(bool(value))

    def _accept(self) -> None:
        self._result = {}
        for f in self._fields:
            key = f["key"]
            w = self._widgets[key]
            if isinstance(w, QLineEdit):
                self._result[key] = w.text().strip()
            elif isinstance(w, QPlainTextEdit):
                self._result[key] = w.toPlainText().strip()
            elif isinstance(w, QComboBox):
                self._result[key] = w.currentData() if w.currentData() is not None else w.currentText()
            elif isinstance(w, QCheckBox):
                self._result[key] = w.isChecked()
        self.accept()

    def values(self) -> dict[str, Any]:
        return self._result


def form_dialog(parent, title: str, subtitle: str, fields: list[dict[str, Any]],
                save_text: str = "Guardar", width: int = 620, height: int | None = None) -> dict[str, Any] | None:
    dlg = FormDialog(parent, title, subtitle, fields, save_text, width, height)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.values()
    return None


class InfoDialog(BaseDialog):
    def __init__(self, parent, title: str, subtitle: str = "", text: str = "", width: int = 680, height: int = 620):
        super().__init__(parent, title, subtitle, width, height)
        self._text = QPlainTextEdit(text)
        self._text.setReadOnly(True)
        self._text.setFont(QFont("DejaVu Sans Mono", 11))
        self.body.addWidget(self._text, 1)
        self.add_footer("Cerrar", self.accept, "", primary_icon="check")
        self.footer.itemAt(0).widget().setText("")