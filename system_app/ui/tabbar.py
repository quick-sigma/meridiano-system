"""Barra de pestañas reutilizable (botones con subrayado ámbar)."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget


class TabBar(QWidget):
    currentChanged = pyqtSignal(int)

    def __init__(self, tabs: list[str] | None = None, parent=None):
        super().__init__(parent)
        self._buttons: list[QPushButton] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        if tabs:
            self.set_tabs(tabs)

    def set_tabs(self, labels: list[str]) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                self._group.removeButton(w)
                w.setParent(None)
                w.deleteLater()
        self._buttons.clear()
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setProperty("role", "tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, idx=i: self.currentChanged.emit(idx))
            self._group.addButton(b, i)
            self._lay.addWidget(b)
            self._buttons.append(b)
        self._lay.addStretch(1)

    def set_current(self, index: int, emit: bool = True) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setChecked(True)
            if emit:
                self.currentChanged.emit(index)

    def currentIndex(self) -> int:
        for i, b in enumerate(self._buttons):
            if b.isChecked():
                return i
        return 0

    def set_label(self, index: int, text: str) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setText(text)