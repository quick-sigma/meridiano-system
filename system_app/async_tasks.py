"""Tareas cortas en segundo plano para no bloquear el hilo de interfaz.

Usa el QThreadPool global con un límite conservador (4 hilos) y un puente QObject
que devuelve el resultado al hilo principal mediante señales encoladas.
"""
from __future__ import annotations

import os
from typing import Any, Callable

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal, pyqtSlot

_ACTIVE: set["_Task"] = set()
_MAX_THREADS = max(2, min(4, os.cpu_count() or 4))


class _Signals(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)


class _Bridge(QObject):
    def __init__(self, task: "_Task", on_done: Callable[[Any], None] | None,
                 on_error: Callable[[str], None] | None):
        super().__init__()
        self._task = task
        self._on_done = on_done
        self._on_error = on_error

    @pyqtSlot(object)
    def handle_done(self, result: Any) -> None:
        _ACTIVE.discard(self._task)
        if self._on_done is not None:
            try:
                self._on_done(result)
            except RuntimeError:
                # el widget que esperaba el resultado ya fue destruido
                pass
        self.deleteLater()

    @pyqtSlot(str)
    def handle_error(self, message: str) -> None:
        _ACTIVE.discard(self._task)
        if self._on_error is not None:
            try:
                self._on_error(message)
            except RuntimeError:
                pass
        self.deleteLater()


class _Task(QRunnable):
    def __init__(self, fn: Callable[..., Any], args: tuple, kwargs: dict):
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = _Signals()
        self.bridge: _Bridge | None = None
        self.setAutoDelete(True)

    def run(self) -> None:  # hilo del pool
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # noqa: BLE001 - se reporta como texto a la UI
            try:
                self.signals.failed.emit(f"{type(exc).__name__}: {exc}")
            except RuntimeError:
                pass
        else:
            try:
                self.signals.finished.emit(result)
            except RuntimeError:
                pass


def run_async(fn: Callable[..., Any], *args, on_done: Callable[[Any], None] | None = None,
              on_error: Callable[[str], None] | None = None, **kwargs) -> "_Task":
    """Ejecuta `fn(*args, **kwargs)` en un hilo del pool y llama a on_done/on_error en el hilo GUI."""
    pool = QThreadPool.globalInstance()
    if pool.maxThreadCount() > _MAX_THREADS:
        pool.setMaxThreadCount(_MAX_THREADS)
    task = _Task(fn, args, kwargs)
    bridge = _Bridge(task, on_done, on_error)
    task.bridge = bridge
    task.signals.finished.connect(bridge.handle_done)
    task.signals.failed.connect(bridge.handle_error)
    _ACTIVE.add(task)
    pool.start(task)
    return task


def active_tasks() -> int:
    """Número de tareas lanzadas pendientes (útil en pruebas/diagnóstico)."""
    return len(_ACTIVE)