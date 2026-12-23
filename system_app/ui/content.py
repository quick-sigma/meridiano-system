"""Sección Contenido: pestañas de materias primas del documental (construcción perezosa)."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from .content_clips import ClipView, VoiceView
from .content_library import MusicView, PaperView, ScriptView
from .tabbar import TabBar


class ContentSection(QWidget):
    """Las vistas de cada pestaña se crean al abrirla por primera vez.

    Antes se instanciaban las 5 vistas (listas, reproductores, guion Markdown completo)
    al entrar al proyecto; ahora solo se construye la pestaña activa y las demás de forma
    perezosa, reduciendo el tiempo de apertura y el trabajo en el hilo de interfaz.
    """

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
        p = project
        self._factories: list[Callable[[], QWidget]] = [
            lambda: ClipView(service, p, self),
            lambda: VoiceView(service, p, self),
            lambda: MusicView(service, p, self),
            lambda: PaperView(service, p, self),
            lambda: ScriptView(service, p, self),
        ]
        self.views: list[QWidget | None] = [None] * len(self._factories)
        self._current = 0
        self.tabs.currentChanged.connect(self._on_tab)
        self.tabs.set_current(0, emit=False)
        self._ensure_view(0)
        self.stack.setCurrentWidget(self.views[0])

    def _ensure_view(self, index: int) -> QWidget:
        view = self.views[index]
        if view is None:
            view = self._factories[index]()
            self.views[index] = view
            self.stack.addWidget(view)
        return view

    def _on_tab(self, index: int) -> None:
        if not (0 <= index < len(self._factories)):
            return
        if 0 <= self._current < len(self.views) and self._current != index:
            old = self.views[self._current]
            if old is not None and hasattr(old, "stop"):
                try:
                    old.stop()
                except Exception:
                    pass
        self._current = index
        view = self._ensure_view(index)
        self.stack.setCurrentWidget(view)

    def stop(self) -> None:
        if 0 <= self._current < len(self.views):
            view = self.views[self._current]
            if view is not None and hasattr(view, "stop"):
                try:
                    view.stop()
                except Exception:
                    pass
