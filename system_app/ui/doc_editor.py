"""Editor / visor Markdown reutilizable con historial Git y edición manual."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from .. import theme
from ..icons import icon
from ..ingest import read_text
from ..widgets import MarkdownView, Toast, eyebrow, make_button, icon_button, friendly_date


class DocEditor(QWidget):
    saved = pyqtSignal(str)
    restored = pyqtSignal(str)

    def __init__(self, service, channel_root: Path, rel_path: str, project_id: str | None = None,
                 missing_text: str = "", on_saved=None, parent=None, compact: bool = False):
        super().__init__(parent)
        self.service = service
        self.channel_root = Path(channel_root)
        self.rel_path = rel_path
        self.project_id = project_id
        self.missing_text = missing_text
        self.on_saved = on_saved
        self.compact = compact
        self._editing = False
        self._current_text = ""
        self._build()
        self.reload()

    @property
    def abs_path(self) -> Path:
        return self.channel_root / self.rel_path

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        left = QVBoxLayout()
        left.setSpacing(2)
        self.name_lbl = QLabel(Path(self.rel_path).name)
        self.name_lbl.setFont(theme.font(12, QFont.Weight.DemiBold))
        self.name_lbl.setStyleSheet(f"color:{theme.TEXT};")
        left.addWidget(self.name_lbl)
        self.meta_lbl = QLabel("")
        self.meta_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        left.addWidget(self.meta_lbl)
        bar.addLayout(left)
        bar.addStretch(1)
        self.history_btn = make_button("Historial", "history", "ghost", color=theme.MUTED, on_click=self._open_history, icon_size=15)
        bar.addWidget(self.history_btn)
        self.edit_btn = make_button("Editar", "pen", "outline", color=theme.AMBER_BRIGHT, on_click=self._toggle_edit, icon_size=14)
        bar.addWidget(self.edit_btn)
        root.addLayout(bar)

        self.stack_host = QFrame()
        self.stack_host.setProperty("role", "card")
        self.stack_host.setStyleSheet(
            f"QFrame[role='card'] {{ background-color:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}"
        )
        sl = QVBoxLayout(self.stack_host)
        sl.setContentsMargins(8, 8, 6, 8)
        sl.setSpacing(0)
        root.addWidget(self.stack_host, 1)

        # Vista
        self.view = MarkdownView(padding=18)
        sl.addWidget(self.view, 1)

        # Edición
        self.edit_host = QWidget()
        el = QVBoxLayout(self.edit_host)
        el.setContentsMargins(8, 6, 8, 4)
        el.setSpacing(8)
        self.editor = QPlainTextEdit()
        self.editor.setFont(QFont("DejaVu Sans Mono", 12))
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER}; border-radius:10px;"
            f"padding:14px; color:{theme.TEXT}; selection-background-color:#6B4A1F; }}"
            f"QPlainTextEdit:focus {{ border-color:{theme.AMBER}; }}"
        )
        el.addWidget(self.editor, 1)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        note = QLabel("El contenido anterior se versiona en Git local antes de guardar.")
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        foot.addWidget(note, 1)
        cancel = make_button("Cancelar", None, "ghost", on_click=self._cancel_edit)
        save = make_button("Guardar cambios", "save", "primary", color="#1A1206", on_click=self._save)
        foot.addWidget(cancel)
        foot.addWidget(save)
        el.addLayout(foot)
        self.edit_host.hide()
        sl.addWidget(self.edit_host, 1)

    def reload(self) -> None:
        exists = self.abs_path.is_file()
        if exists:
            self._current_text = read_text(self.abs_path)
            try:
                mtime = friendly_date(self.abs_path.stat().st_mtime and __import__("datetime").datetime.fromtimestamp(self.abs_path.stat().st_mtime).astimezone().isoformat(timespec="seconds"))
            except Exception:
                mtime = ""
        else:
            self._current_text = self.missing_text
            mtime = "sin archivo en disco"
        words = len(self._current_text.split())
        lines = len(self._current_text.splitlines())
        self.meta_lbl.setText(f"{words:,} palabras · {lines:,} líneas · {mtime}".replace(",", ".") + ("" if exists else " · se creará al guardar"))
        self.view.set_markdown(self._current_text or "_Documento vacío._")
        if self._editing:
            self.editor.setPlainText(self._current_text)

    def _toggle_edit(self) -> None:
        if self._editing:
            self._cancel_edit()
            return
        self._editing = True
        self.editor.setPlainText(self._current_text)
        self.view.hide()
        self.edit_host.show()
        self.edit_btn.setText("Viendo")
        self.edit_btn.setIcon(icon("eye", theme.MUTED, 14))
        self.edit_btn.setProperty("role", "ghost")
        self.edit_btn.style().unpolish(self.edit_btn)
        self.edit_btn.style().polish(self.edit_btn)
        self.editor.setFocus()

    def _cancel_edit(self) -> None:
        self._editing = False
        self.edit_host.hide()
        self.view.show()
        self.edit_btn.setText("Editar")
        from ..icons import icon
        self.edit_btn.setIcon(icon("pen", theme.AMBER_BRIGHT, 14))
        self.edit_btn.setProperty("role", "outline")
        self.edit_btn.style().unpolish(self.edit_btn)
        self.edit_btn.style().polish(self.edit_btn)
        self._current_text = read_text(self.abs_path) if self.abs_path.is_file() else self.missing_text
        self.view.set_markdown(self._current_text)

    def _save(self) -> None:
        content = self.editor.toPlainText()
        try:
            self.service.save_text_file(self.rel_path, content, self.project_id, f"Edición manual · {Path(self.rel_path).name}")
        except Exception as exc:
            Toast.show(self, f"No se pudo guardar: {exc}", "error", 4200)
            return
        self._cancel_edit()
        self.reload()
        Toast.show(self, "Documento guardado · versión anterior registrada en Git")
        self.saved.emit(self.rel_path)
        if self.on_saved:
            self.on_saved(self.rel_path)

    def _open_history(self) -> None:
        from .versions import VersionHistoryDialog
        dlg = VersionHistoryDialog(self, self.service, self.rel_path, self.project_id,
                                   title=f"Versiones · {Path(self.rel_path).name}",
                                   on_restore=self._after_restore)
        dlg.exec()

    def _after_restore(self) -> None:
        self._editing = False
        self.edit_host.hide()
        self.view.show()
        self.reload()
        self.restored.emit(self.rel_path)
        if self.on_saved:
            self.on_saved(self.rel_path)