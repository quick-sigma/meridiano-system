"""Diálogo de historial y restauración de versiones Git de un asset o documento."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .. import theme
from ..dialogs import BaseDialog, confirm
from ..ingest import fmt_duration, human_size
from ..widgets import badge, clear_layout, friendly_date, make_button, Toast


class VersionHistoryDialog(BaseDialog):
    def __init__(self, parent, service, rel_path: str, project_id: str | None = None,
                 asset_id: str | None = None, title: str = "Versiones del archivo",
                 on_restore=None):
        super().__init__(parent, title, "", 760, 660)
        self.service = service
        self.rel_path = rel_path
        self.project_id = project_id
        self.asset_id = asset_id
        self.on_restore = on_restore
        self._subtitle.hide() if hasattr(self, "_subtitle") else None

        path_lbl = QLabel(rel_path)
        path_lbl.setFont(theme.font(11, QFont.Weight.Medium, "DejaVu Sans Mono"))
        path_lbl.setStyleSheet(f"color:{theme.MUTED}; background:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:7px; padding:7px 10px;")
        path_lbl.setWordWrap(True)
        self.body.addWidget(path_lbl)

        info = QLabel(
            f"Repositorio Git local aislado · <span style='color:{theme.TEXT}'>data/assets.git</span>. "
            "Cada versión es un commit real. Restaurar es reversible: antes de escribir se guarda automáticamente el estado actual."
        )
        info.setWordWrap(True)
        info.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        self.body.addWidget(info)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.msg_edit = QLineEdit()
        self.msg_edit.setPlaceholderText("Mensaje de la nueva versión (ej.: corte v2, metadatos corregidos)…")
        self.msg_edit.returnPressed.connect(self._create_snapshot)
        row.addWidget(self.msg_edit, 1)
        self.snap_btn = make_button("Crear versión", "git-commit", "primary", color="#1A1206", on_click=self._create_snapshot)
        row.addWidget(self.snap_btn)
        self.body.addLayout(row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 6, 2)
        self.list_lay.setSpacing(8)
        self.scroll.setWidget(self.host)
        self.body.addWidget(self.scroll, 1)

        self.footer.addStretch(1)
        close = make_button("Cerrar", None, "outline", on_click=self.accept)
        self.footer.addWidget(close)
        self._refresh()

    def _create_snapshot(self) -> None:
        p = self.service.root / self.rel_path
        if not p.is_file():
            Toast.show(self, "El archivo no existe en disco.", "error")
            return
        size = p.stat().st_size
        if size > 150 * 1024 * 1024:
            if not confirm(self, "Archivo grande",
                           f"«{p.name}» pesa {human_size(size)}. Git guardará una copia completa del archivo como nuevo objeto; "
                           "puede tardar y ocupar espacio en disco. ¿Continuar?",
                           "Crear versión", danger=False):
                return
        msg = self.msg_edit.text().strip() or f"Versión manual · {p.name}"
        try:
            info = self.service.snapshot_asset(self.rel_path, msg, self.project_id, self.asset_id)
        except Exception as exc:
            Toast.show(self, f"No se pudo crear la versión: {exc}", "error", 4200)
            return
        if info.get("unchanged"):
            Toast.show(self, "El archivo no cambió desde la última versión registrada.", "info")
        else:
            self.msg_edit.clear()
            Toast.show(self, f"Versión creada · commit {info.get('commit', '')[:10]}")
        self._refresh()

    def _refresh(self) -> None:
        clear_layout(self.list_lay)
        rows = self.service.versions(self.rel_path)
        count = QLabel(f"{len(rows)} versión{'es' if len(rows) != 1 else ''} registrada{'s' if len(rows) != 1 else ''}")
        count.setStyleSheet(f"color:{theme.FAINT}; font-size:11px; font-weight:600;")
        self.list_lay.addWidget(count)
        if not rows:
            e = QLabel("Aún no hay versiones de este archivo.\nCrea la primera con un mensaje que describa el estado actual.")
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12.5px; padding:36px 10px;")
            self.list_lay.addWidget(e)
            self.list_lay.addStretch(1)
            return
        for i, v in enumerate(rows):
            card = QFrame()
            current = i == 0
            card.setStyleSheet(
                f"QFrame {{ background:{theme.PANEL if not current else '#182028'}; border:1px solid {theme.AMBER if current else theme.BORDER_SOFT};"
                f"border-radius:11px; }}"
            )
            lay = QVBoxLayout(card)
            lay.setContentsMargins(13, 10, 12, 10)
            lay.setSpacing(5)
            top = QHBoxLayout()
            top.setSpacing(7)
            if current:
                top.addWidget(badge("ACTUAL", "green", 9, "3px 8px"))
            if v.get("auto"):
                top.addWidget(badge("AUTO", "muted", 9, "3px 8px"))
            hash_lbl = QLabel(v["short"])
            hash_lbl.setFont(theme.font(11, QFont.Weight.DemiBold, "DejaVu Sans Mono"))
            hash_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT};")
            hash_lbl.setToolTip(v["commit_hash"])
            top.addWidget(hash_lbl)
            msg = QLabel(v.get("message") or "Sin mensaje")
            msg.setFont(theme.font(12.5, QFont.Weight.DemiBold))
            msg.setStyleSheet(f"color:{theme.TEXT};")
            msg.setWordWrap(True)
            top.addWidget(msg, 1)
            restore = make_button("Restaurar", "history", "outline", color=theme.MUTED, on_click=lambda _=False, row=v: self._restore(row))
            restore.setStyleSheet("QPushButton { padding:5px 10px; font-size:11px; }")
            restore.setEnabled(not current)
            top.addWidget(restore)
            lay.addLayout(top)
            meta = QLabel(f"{friendly_date(v.get('created_at'))} · {v.get('author', 'Director')} · {human_size(v.get('size'))} · sha256 {v.get('sha256', '')[:12]}…")
            meta.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
            lay.addWidget(meta)
            self.list_lay.addWidget(card)
        self.list_lay.addStretch(1)

    def _restore(self, version: dict) -> None:
        if not confirm(self, "Restaurar versión",
                       f"Se restaurará el contenido del commit {version['short']} en «{self.rel_path}».\n\n"
                       "Antes de sobrescribir, el estado actual se guarda como versión automática y la restauración queda registrada como un nuevo commit. "
                       "Puedes volver atrás en cualquier momento.",
                       "Restaurar versión", danger=False):
            return
        try:
            self.service.restore_version(self.rel_path, version["commit_hash"], self.project_id, self.asset_id)
        except Exception as exc:
            Toast.show(self, f"No se pudo restaurar: {exc}", "error", 4200)
            return
        self._refresh()
        Toast.show(self, f"Versión {version['short']} restaurada · cambio registrado en Git")
        if self.on_restore:
            try:
                self.on_restore()
            except Exception:
                pass