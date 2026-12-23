"""Sección Contenido: pestañas de materias primas del documental."""
from __future__ import annotations

from PyQt6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from .content_clips import ClipView, VoiceView
from .content_library import MusicView, PaperView, ScriptView
from .tabbar import TabBar


class ContentSection(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.project = project
        counts = project.get("counts") or {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        labels = [
            f"Clips de video · {counts.get('clip', 0)}",
            f"Clips de voz · {counts.get('voice', 0)}",
            f"Música · {counts.get('music', 0)}",
            f"Papers y fuentes · {counts.get('paper', 0)}",
            f"Guión · {len(project.get('scripts') or [])}",
        ]
        self.tabs = TabBar(labels)
        root.addWidget(self.tabs)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.views: list[QWidget] = [
            ClipView(service, project, self),
            VoiceView(service, project, self),
            MusicView(service, project, self),
            PaperView(service, project, self),
            ScriptView(service, project, self),
        ]
        for v in self.views:
            self.stack.addWidget(v)
        self._current = 0
        self.tabs.currentChanged.connect(self._on_tab)

    def _on_tab(self, index: int) -> None:
        if 0 <= self._current < len(self.views):
            try:
                self.views[self._current].stop()
            except Exception:
                pass
        self._current = index
        self.stack.setCurrentIndex(index)

    def stop(self) -> None:
        if 0 <= self._current < len(self.views):
            try:
                self.views[self._current].stop()
            except Exception:
                pass
