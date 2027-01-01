"""Editor de guion con diseños visuales anclados a fragmentos.

Pantalla dividida al editar: a la izquierda el guion editable; a la derecha el
panel de diseños visuales (selección de un trozo del guion → título, tipo,
descripción visual y adjuntos de imagen/video). En modo lectura se conserva la
vista Markdown y el panel lateral permite alternar Diseños / Comentarios.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPixmap, QShortcut, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from .. import theme
from ..async_tasks import run_async
from ..comments_panel import CommentsPanel
from ..dialogs import confirm
from ..icons import icon, pixmap
from ..ingest import human_size, read_text
from ..poster import clip_poster, clip_poster_path
from ..script_designs import (
    IMAGE_EXTENSIONS, SCRIPT_DESIGN_KINDS, SCRIPT_DESIGN_STATUSES, VIDEO_EXTENSIONS,
    anchor_quote, line_numbers_for_range, media_kind, normalize_text,
)
from ..widgets import (
    ClickableFrame, ElidedLabel, MarkdownView, Toast, badge, clear_layout, eyebrow,
    friendly_date, icon_button, make_button,
)
from .script_audit import AuditPanel
from .tabbar import TabBar
from .versions import VersionHistoryDialog

IMAGE_FILTER = "Imágenes (" + " ".join(f"*{e}" for e in sorted(IMAGE_EXTENSIONS)) + ")"
VIDEO_FILTER = "Videos (" + " ".join(f"*{e}" for e in sorted(VIDEO_EXTENSIONS)) + ")"


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


def _with_abs(service, att: dict) -> dict:
    a = dict(att)
    rel = a.get("rel_path", "")
    p = (service.root / rel) if rel else None
    a["abs_path"] = str(p) if p else ""
    a["exists"] = bool(p and p.is_file())
    return a


# ============================================================================
# EDITOR DE TEXTO CON MENÚ DE DISEÑO + ARRASTRE DE ARCHIVOS
# ============================================================================
class DesignTextEdit(QPlainTextEdit):
    createDesignRequested = pyqtSignal()
    filesDropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def contextMenuEvent(self, event) -> None:
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        act = menu.addAction("Crear diseño visual con la selección")
        act.setEnabled(self.textCursor().hasSelection())
        act.triggered.connect(self.createDesignRequested.emit)
        menu.exec(event.globalPos())

    @staticmethod
    def _local_media(urls) -> list[str]:
        out = []
        for u in urls:
            if u.isLocalFile():
                p = Path(u.toLocalFile())
                if p.is_file() and media_kind(p) != "otro":
                    out.append(str(p))
        return out

    def dragEnterEvent(self, event) -> None:
        md = event.mimeData()
        if md.hasUrls() and self._local_media(md.urls()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        md = event.mimeData()
        if md.hasUrls() and self._local_media(md.urls()):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        md = event.mimeData()
        paths = self._local_media(md.urls()) if md.hasUrls() else []
        if paths:
            event.acceptProposedAction()
            self.filesDropped.emit(paths)
            return
        super().dropEvent(event)


class ThumbLabel(QLabel):
    doubleClicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseDoubleClickEvent(self, event) -> None:
        self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)


# ============================================================================
# TARJETA DE LA LISTA
# ============================================================================
class DesignCard(ClickableFrame):
    def __init__(self, design: dict, on_click: Callable[[dict], None], parent=None):
        super().__init__(parent, role="selectable")
        self.design = design
        lay = QVBoxLayout(self)
        lay.setContentsMargins(11, 9, 10, 9)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(5)
        kind = design.get("kind", "visual")
        top.addWidget(badge(SCRIPT_DESIGN_KINDS.get(kind, kind), "amber", 8.5, "2px 7px"))
        status = design.get("status", "abierto")
        tone = {"abierto": "blue", "implementado": "green", "descartado": "muted"}.get(status, "muted")
        top.addWidget(badge(SCRIPT_DESIGN_STATUSES.get(status, status).upper(), tone, 8.5, "2px 7px"))
        if not design.get("anchor_ok", True):
            top.addWidget(badge("ANCLA PERDIDA", "red", 8.5, "2px 7px"))
        top.addStretch(1)
        if design.get("line_start"):
            ls = QLabel(f"L{design['line_start']}–{design.get('line_end', design['line_start'])}")
            ls.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; border:none; background:transparent;")
            top.addWidget(ls)
        lay.addLayout(top)

        title = QLabel(design.get("title") or "Diseño sin título")
        title.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color:{theme.TEXT if design.get('title') else theme.MUTED}; border:none; background:transparent;"
        )
        lay.addWidget(title)

        quote_txt = " ".join((design.get("quote") or "").split())
        if len(quote_txt) > 150:
            quote_txt = quote_txt[:149].rstrip() + "…"
        if quote_txt:
            q = QLabel(f"«{quote_txt}»")
            q.setWordWrap(True)
            q.setStyleSheet(
                f"color:{theme.MUTED}; font-size:11px; font-style:italic; border:none; background:transparent;"
            )
            lay.addWidget(q)

        if design.get("description"):
            desc = " ".join(str(design["description"]).split())
            if len(desc) > 170:
                desc = desc[:169].rstrip() + "…"
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setStyleSheet(f"color:#D9D2C8; font-size:11.5px; border:none; background:transparent;")
            lay.addWidget(d)

        atts = design.get("attachments") or []
        if atts:
            n_img = sum(1 for a in atts if a.get("kind") == "imagen")
            n_vid = sum(1 for a in atts if a.get("kind") == "video")
            parts = []
            if n_img:
                parts.append(f"{n_img} imagen" + ("es" if n_img != 1 else ""))
            if n_vid:
                parts.append(f"{n_vid} video" + ("s" if n_vid != 1 else ""))
            if not parts:
                parts.append(f"{len(atts)} adjunto" + ("s" if len(atts) != 1 else ""))
            fl = QLabel(" · ".join(parts))
            fl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:10.5px; border:none; background:transparent;")
            lay.addWidget(fl)

        self.clicked.connect(lambda: on_click(self.design))


# ============================================================================
# ADJUNTO (MINIATURA + ABRIR + QUITAR)
# ============================================================================
class AttachmentChip(QFrame):
    def __init__(self, service, attachment: dict, on_remove: Callable[[str], None], parent=None):
        super().__init__(parent)
        self.setObjectName("attChip")
        self.service = service
        self.attachment = _with_abs(service, attachment)
        self._on_remove = on_remove
        self.setStyleSheet(
            f"QFrame#attChip {{ background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:9px; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 6, 6, 6)
        lay.setSpacing(8)
        self.thumb = ThumbLabel()
        self.thumb.setFixedSize(74, 50)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setToolTip("Doble clic para abrir")
        self.thumb.setStyleSheet(
            f"background:{theme.BG_DEEP}; border:1px solid {theme.BORDER_SOFT}; border-radius:6px;"
        )
        self.thumb.doubleClicked.connect(self._open)
        lay.addWidget(self.thumb)
        col = QVBoxLayout()
        col.setSpacing(2)
        full_name = self.attachment.get("name") or Path(self.attachment.get("rel_path", "")).name
        name = ElidedLabel(full_name)
        name.setFont(theme.font(11.5, QFont.Weight.DemiBold))
        name.setStyleSheet(f"color:{theme.TEXT}; border:none; background:transparent;")
        name.setToolTip(full_name)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setMinimumWidth(36)
        col.addWidget(name)
        kind = self.attachment.get("kind", "archivo")
        meta_bits = [kind]
        if self.attachment.get("size"):
            meta_bits.append(human_size(self.attachment["size"]))
        if not self.attachment.get("exists"):
            meta_bits.append("archivo faltante")
        meta = QLabel(" · ".join(meta_bits))
        meta.setStyleSheet(
            f"color:{theme.RED if not self.attachment.get('exists') else theme.FAINT}; font-size:10px;"
            f" border:none; background:transparent;"
        )
        meta.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        col.addWidget(meta)
        lay.addLayout(col, 1)
        open_btn = icon_button("external", "Abrir adjunto", theme.MUTED, 14, self._open)
        open_btn.setFixedSize(27, 27)
        open_btn.setStyleSheet(f"QPushButton {{ border:none; background:transparent; padding:3px; }} QPushButton:hover {{ background:{theme.PANEL_3}; }}")
        lay.addWidget(open_btn)
        rm_btn = icon_button("trash", "Quitar adjunto", theme.RED, 13, lambda: self._on_remove(self.attachment.get("id", "")))
        rm_btn.setFixedSize(27, 27)
        rm_btn.setStyleSheet(f"QPushButton {{ border:none; background:transparent; padding:3px; }} QPushButton:hover {{ background:{theme.PANEL_3}; }}")
        lay.addWidget(rm_btn)
        self._load_thumb()

    def _open(self) -> None:
        from .content_common import open_local
        if not open_local(self.attachment.get("abs_path", "")):
            Toast.show(self, "El archivo adjunto no está disponible en disco.", "error")

    def _set_pixmap(self, pm: QPixmap) -> None:
        try:
            self.thumb.setPixmap(pm.scaled(
                70, 46, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        except RuntimeError:
            pass

    def _load_thumb(self) -> None:
        abs_path = Path(self.attachment.get("abs_path", ""))
        if not abs_path.is_file():
            self.thumb.setPixmap(pixmap("alert", theme.RED, 20))
            return
        kind = self.attachment.get("kind")
        if kind == "imagen":
            pm = QPixmap(str(abs_path))
            if not pm.isNull():
                self._set_pixmap(pm)
            else:
                self.thumb.setPixmap(pixmap("image", theme.AMBER, 22))
            return
        rel = self.attachment.get("rel_path", "")
        cached = clip_poster_path(self.service, rel, str(abs_path), width=320)
        if cached is not None:
            pm = QPixmap(str(cached))
            if not pm.isNull():
                self._set_pixmap(pm)
                return
        self.thumb.setPixmap(pixmap("film", theme.AMBER_BRIGHT, 22))
        def done(poster_path):
            if poster_path and Path(poster_path).is_file():
                pm = QPixmap(str(poster_path))
                if not pm.isNull():
                    self._set_pixmap(pm)
        try:
            run_async(clip_poster, self.service, rel, str(abs_path), None, 320,
                      on_done=done, on_error=lambda _m: None)
        except Exception:
            pass


# ============================================================================
# DETALLE EDITABLE DEL DISEÑO SELECCIONADO
# ============================================================================
class DesignDetail(QFrame):
    designSaved = pyqtSignal(dict)
    designDeleted = pyqtSignal(str)
    attachmentsChanged = pyqtSignal(dict)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.setProperty("role", "panel-soft")
        self.service = service
        self._design: dict | None = None
        self._loading = False
        self._build()
        self.clear()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(13, 12, 13, 12)
        root.setSpacing(8)

        self.empty_lbl = QLabel(
            "Selecciona un diseño de la lista o selecciona un fragmento del guion y pulsa «Nuevo» "
            "para crear uno."
        )
        self.empty_lbl.setWordWrap(True)
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px; padding:26px 8px;")
        root.addWidget(self.empty_lbl)

        self.form_host = QWidget()
        fl = QVBoxLayout(self.form_host)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(7)

        head = QHBoxLayout()
        head.addWidget(eyebrow("Diseño seleccionado", theme.AMBER))
        head.addStretch(1)
        self.lines_lbl = QLabel("")
        self.lines_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        head.addWidget(self.lines_lbl)
        fl.addLayout(head)

        self.quote_lbl = QLabel("")
        self.quote_lbl.setWordWrap(True)
        self.quote_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.quote_lbl.setStyleSheet(
            f"background:{theme.BG_DEEP}; border:none; border-left:3px solid {theme.AMBER}; border-radius:6px;"
            f" padding:8px 10px; color:#D7D1C8; font-size:11.5px; font-style:italic;"
        )
        fl.addWidget(self.quote_lbl)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Título breve del diseño visual")
        self.title_edit.setStyleSheet("QLineEdit { padding:7px 9px; font-size:12.5px; }")
        self.title_edit.textChanged.connect(self._on_field_changed)
        fl.addWidget(self.title_edit)

        combo_row = QHBoxLayout()
        combo_row.setSpacing(6)
        self.kind_combo = QComboBox()
        for key, label in SCRIPT_DESIGN_KINDS.items():
            self.kind_combo.addItem(label, key)
        self.kind_combo.setStyleSheet("QComboBox { padding:5px 22px 5px 8px; font-size:11px; border-radius:8px; }")
        self.kind_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.kind_combo.setMinimumContentsLength(5)
        self.kind_combo.currentIndexChanged.connect(self._on_field_changed)
        combo_row.addWidget(self.kind_combo, 1)
        self.status_combo = QComboBox()
        for key, label in SCRIPT_DESIGN_STATUSES.items():
            self.status_combo.addItem(label, key)
        self.status_combo.setStyleSheet("QComboBox { padding:5px 22px 5px 8px; font-size:11px; border-radius:8px; }")
        self.status_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.status_combo.setMinimumContentsLength(5)
        self.status_combo.currentIndexChanged.connect(self._on_field_changed)
        combo_row.addWidget(self.status_combo, 1)
        fl.addLayout(combo_row)

        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText(
            "Descripción visual: plano, encuadre, animación, rótulo, transición, ritmo, referencias…"
        )
        self.desc_edit.setFixedHeight(88)
        self.desc_edit.setTabChangesFocus(True)
        self.desc_edit.setStyleSheet(
            f"QPlainTextEdit {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER}; border-radius:8px;"
            f"padding:7px 9px; font-size:12px; color:{theme.TEXT}; }}"
            f"QPlainTextEdit:focus {{ border-color:{theme.AMBER}; }}"
        )
        self.desc_edit.textChanged.connect(self._on_field_changed)
        fl.addWidget(self.desc_edit)

        att_head = QHBoxLayout()
        att_head.setSpacing(5)
        att_lbl = eyebrow("Adjuntos", theme.MUTED)
        att_lbl.setToolTip("Adjunta imágenes o videos de referencia al diseño visual")
        att_head.addWidget(att_lbl)
        att_head.addStretch(1)
        self.img_btn = make_button("Imagen", "image", "outline", color=theme.AMBER_BRIGHT, icon_size=13,
                                   on_click=lambda: self._pick_files("imagen"))
        self.img_btn.setStyleSheet("QPushButton { padding:4px 8px; font-size:10.5px; border-radius:8px; }")
        att_head.addWidget(self.img_btn)
        self.vid_btn = make_button("Video", "film", "outline", color=theme.AMBER_BRIGHT, icon_size=13,
                                   on_click=lambda: self._pick_files("video"))
        self.vid_btn.setStyleSheet("QPushButton { padding:4px 8px; font-size:10.5px; border-radius:8px; }")
        att_head.addWidget(self.vid_btn)
        fl.addLayout(att_head)

        self.att_host = QWidget()
        self.att_lay = QVBoxLayout(self.att_host)
        self.att_lay.setContentsMargins(0, 0, 0, 0)
        self.att_lay.setSpacing(5)
        fl.addWidget(self.att_host)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.save_btn = make_button("Guardar", "save", "primary", color="#1A1206", icon_size=13,
                                    on_click=lambda: self.commit(silent=False),
                                    tooltip="Guardar el título, la descripción y el estado del diseño")
        self.save_btn.setStyleSheet("QPushButton { padding:6px 10px; font-size:11px; border-radius:8px; }")
        foot.addWidget(self.save_btn)
        self.status_btn = make_button("Implementado", "check-circle", "outline", color=theme.GREEN, icon_size=13,
                                      on_click=self._toggle_status,
                                      tooltip="Marcar el diseño como implementado en el video")
        self.status_btn.setStyleSheet("QPushButton { padding:6px 9px; font-size:10.5px; border-radius:8px; }")
        foot.addWidget(self.status_btn)
        foot.addStretch(1)
        self.del_btn = icon_button("trash", "Eliminar diseño", theme.RED, 14, self._delete)
        foot.addWidget(self.del_btn)
        fl.addLayout(foot)

        self.dirty_lbl = QLabel("")
        self.dirty_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:10.5px;")
        fl.addWidget(self.dirty_lbl)

        root.addWidget(self.form_host)
        root.addStretch(1)

    # ------------------------------------------------------------- lifecycle
    def clear(self) -> None:
        self._design = None
        self.form_host.hide()
        self.empty_lbl.show()

    def set_design(self, design: dict) -> None:
        self._design = dict(design)
        self._loading = True
        try:
            self.empty_lbl.hide()
            self.form_host.show()
            self.quote_lbl.setText(f"«{(design.get('quote') or '').strip()}»")
            self.title_edit.setText(design.get("title") or "")
            self.desc_edit.setPlainText(design.get("description") or "")
            idx = self.kind_combo.findData(design.get("kind", "visual"))
            self.kind_combo.setCurrentIndex(max(0, idx))
            idx = self.status_combo.findData(design.get("status", "abierto"))
            self.status_combo.setCurrentIndex(max(0, idx))
            if design.get("line_start"):
                self.lines_lbl.setText(f"Líneas {design['line_start']}–{design.get('line_end', design['line_start'])}")
            else:
                self.lines_lbl.setText("")
            self._reload_attachments()
            self._update_status_button()
            self._update_dirty_ui(False)
        finally:
            self._loading = False

    def focus_title(self) -> None:
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    @property
    def design(self) -> dict | None:
        return self._design

    def is_dirty(self) -> bool:
        d = self._design
        if not d:
            return False
        return (
            self.title_edit.text().strip() != (d.get("title") or "")
            or self.desc_edit.toPlainText().strip() != (d.get("description") or "")
            or self.kind_combo.currentData() != d.get("kind")
            or self.status_combo.currentData() != d.get("status")
        )

    def _on_field_changed(self, *_args) -> None:
        if self._loading or not self._design:
            return
        self._update_dirty_ui(self.is_dirty())

    def _update_dirty_ui(self, dirty: bool) -> None:
        self.save_btn.setEnabled(bool(dirty))
        self.dirty_lbl.setText("Cambios sin guardar en el diseño." if dirty else "")

    def commit(self, silent: bool = True) -> bool:
        d = self._design
        if not d:
            return True
        if not self.is_dirty():
            if not silent:
                Toast.show(self, "Sin cambios en el diseño.", "info")
            return True
        fields = {
            "title": self.title_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip(),
            "kind": self.kind_combo.currentData(),
            "status": self.status_combo.currentData(),
        }
        try:
            updated = self.service.update_script_design(d["id"], **fields)
        except Exception as exc:
            Toast.show(self, f"No se pudo guardar el diseño: {exc}", "error", 4200)
            return False
        self._design = updated
        self._update_dirty_ui(False)
        if not silent:
            Toast.show(self, "Diseño visual guardado · actualizado en la bandeja de OpenCode")
        self.designSaved.emit(updated)
        return True

    def _toggle_status(self) -> None:
        d = self._design
        if not d:
            return
        if not self.commit(silent=True):
            return
        new_status = "implementado" if d.get("status") == "abierto" else "abierto"
        try:
            updated = self.service.update_script_design(d["id"], status=new_status)
        except Exception as exc:
            Toast.show(self, f"No se pudo cambiar el estado: {exc}", "error", 4200)
            return
        self._design = updated
        self._loading = True
        try:
            idx = self.status_combo.findData(updated.get("status", "abierto"))
            self.status_combo.setCurrentIndex(max(0, idx))
        finally:
            self._loading = False
        self._update_status_button()
        self._update_dirty_ui(False)
        Toast.show(self, "Diseño marcado como implementado" if new_status == "implementado" else "Diseño reabierto")
        self.designSaved.emit(updated)

    def _update_status_button(self) -> None:
        d = self._design or {}
        if d.get("status") == "abierto":
            self.status_btn.setText("Implementado")
            self.status_btn.setToolTip("Marcar el diseño como implementado en el video")
            self.status_btn.setIcon(icon("check-circle", theme.GREEN, 13))
        else:
            self.status_btn.setText("Reabrir")
            self.status_btn.setToolTip("Reabrir el diseño (vuelve a estado abierto)")
            self.status_btn.setIcon(icon("refresh", theme.AMBER_BRIGHT, 13))

    def _delete(self) -> None:
        d = self._design
        if not d:
            return
        if not confirm(
            self, "Eliminar diseño visual",
            "Se eliminará el diseño, su descripción y los adjuntos copiados al episodio. "
            "El historial Git de assets conserva las versiones anteriores. Esta acción no se puede deshacer.",
            "Eliminar", danger=True,
        ):
            return
        try:
            self.service.delete_script_design(d["id"])
        except Exception as exc:
            Toast.show(self, f"No se pudo eliminar: {exc}", "error", 4200)
            return
        self.designDeleted.emit(d["id"])

    # ------------------------------------------------------------ attachments
    def _reload_attachments(self) -> None:
        clear_layout(self.att_lay)
        atts = (self._design or {}).get("attachments") or []
        if not atts:
            hint = QLabel("Sin adjuntos. Añade una imagen de referencia o un video de ejemplo.")
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; padding:2px 0;")
            self.att_lay.addWidget(hint)
            return
        for att in atts:
            chip = AttachmentChip(self.service, att, self._remove_attachment, self.att_host)
            self.att_lay.addWidget(chip)

    def _pick_files(self, kind: str) -> None:
        if not self._design:
            return
        if kind == "imagen":
            paths, _ = QFileDialog.getOpenFileNames(self, "Adjuntar imágenes al diseño", str(Path.home()), IMAGE_FILTER)
        else:
            paths, _ = QFileDialog.getOpenFileNames(self, "Adjuntar videos al diseño", str(Path.home()), VIDEO_FILTER)
        if paths:
            self.attach_files(paths)

    def attach_files(self, paths: list[str]) -> int:
        d = self._design
        if not d:
            return 0
        ok, errors = 0, []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for path in paths:
                try:
                    self.service.attach_design_media(d["id"], path)
                    ok += 1
                except Exception as exc:
                    errors.append(f"{Path(path).name}: {exc}")
        finally:
            QApplication.restoreOverrideCursor()
        fresh = self.service.store.get_script_design(d["id"])
        if fresh:
            self._design = fresh
            self._reload_attachments()
            self.attachmentsChanged.emit(fresh)
        if ok:
            Toast.show(self, f"{ok} adjunto{'s' if ok != 1 else ''} añadido{'s' if ok != 1 else ''} · copiado al episodio y versionado")
        if errors:
            Toast.show(self, "No se pudo adjuntar: " + " · ".join(errors), "error", 5200)
        return ok

    def _remove_attachment(self, attachment_id: str) -> None:
        d = self._design
        if not d or not attachment_id:
            return
        if not confirm(self, "Quitar adjunto", "Se quitará el adjunto del diseño y se borrará la copia del episodio.",
                       "Quitar", danger=True):
            return
        try:
            self.service.remove_design_attachment(d["id"], attachment_id)
        except Exception as exc:
            Toast.show(self, f"No se pudo quitar el adjunto: {exc}", "error", 4200)
            return
        fresh = self.service.store.get_script_design(d["id"])
        if fresh:
            self._design = fresh
            self._reload_attachments()
            self.attachmentsChanged.emit(fresh)


# ============================================================================
# PANEL DE DISEÑOS VISUALES
# ============================================================================
class DesignPanel(QFrame):
    designSelected = pyqtSignal(dict)
    designsChanged = pyqtSignal()

    def __init__(self, service, project_id: str, script_rel: str,
                 get_selection: Callable[[], tuple[str, int, int] | None],
                 is_editing: Callable[[], bool],
                 get_text: Callable[[], str] | None = None, parent=None):
        super().__init__(parent)
        self.setProperty("role", "commentpane")
        self.service = service
        self.project_id = project_id
        self.script_rel = script_rel
        self._get_selection = get_selection
        self._is_editing = is_editing
        self._get_text = get_text
        self._designs: list[dict] = []
        self._cards: dict[str, DesignCard] = {}
        self._current_id: str | None = None
        self._refreshing = False
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 15, 14, 14)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(6)
        title = QLabel("DISEÑOS VISUALES")
        title.setFont(theme.eyebrow_font(10))
        title.setStyleSheet(f"color:{theme.AMBER}; background:transparent; border:none;")
        head.addWidget(title)
        self.count_badge = QLabel("0")
        self.count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_badge.setMinimumWidth(22)
        self.count_badge.setStyleSheet(
            f"color:{theme.AMBER_BRIGHT}; background:rgba(244,166,58,0.12); border:1px solid rgba(244,166,58,0.25);"
            f"border-radius:9px; padding:1px 6px; font-size:10px; font-weight:700;"
        )
        head.addWidget(self.count_badge)
        head.addStretch(1)
        self.new_btn = make_button("Nuevo con selección", "plus", "outline", color=theme.AMBER_BRIGHT, icon_size=13,
                                   on_click=self.create_from_selection)
        self.new_btn.setStyleSheet("QPushButton { padding:4px 9px; font-size:10.5px; border-radius:8px; }")
        head.addWidget(self.new_btn)
        root.addLayout(head)

        self.hint_lbl = QLabel(
            "Edita el guion, selecciona un fragmento y pulsa «Nuevo con selección» (Ctrl+Shift+D) para "
            "describir el diseño visual y adjuntar imágenes o video."
        )
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent; border:none;")
        root.addWidget(self.hint_lbl)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(6)
        self.scroll.setWidget(self.list_host)
        self.splitter.addWidget(self.scroll)

        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.detail = DesignDetail(self.service, self)
        self.detail_scroll.setWidget(self.detail)
        self.splitter.addWidget(self.detail_scroll)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([210, 520])
        root.addWidget(self.splitter, 1)

        self.detail.designSaved.connect(self._on_saved)
        self.detail.designDeleted.connect(self._on_deleted)
        self.detail.attachmentsChanged.connect(self._on_attachments)

    # ------------------------------------------------------------- properties
    @property
    def designs(self) -> list[dict]:
        return self._designs

    @property
    def current_design_id(self) -> str | None:
        return self._current_id

    # --------------------------------------------------------------- refresh
    def refresh(self, select_id: str | None = None) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        try:
            designs = self.service.list_script_designs(self.project_id, self.script_rel)
            self._designs = designs
            ids = {d["id"] for d in designs}
            target = select_id if select_id in ids else (self._current_id if self._current_id in ids else None)
            self._current_id = target
            self._rebuild_cards()
            if target:
                d = next(x for x in designs if x["id"] == target)
                self.detail.set_design(d)
            else:
                self.detail.clear()
            self.count_badge.setText(str(len(designs)))
            opened = sum(1 for d in designs if d.get("status") == "abierto")
            self.count_badge.setToolTip(f"{opened} abiertos de {len(designs)} diseños visuales")
        finally:
            self._refreshing = False

    def _rebuild_cards(self) -> None:
        clear_layout(self.list_lay)
        self._cards = {}
        if not self._designs:
            empty = QLabel("Sin diseños visuales todavía.\nSelecciona un fragmento del guion al editarlo para crear el primero.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px; padding:24px 10px; border:none;")
            self.list_lay.addWidget(empty)
            self.list_lay.addStretch(1)
            return
        for d in self._designs:
            card = DesignCard(d, self._on_card_clicked, self.list_host)
            card.set_selected(d["id"] == self._current_id)
            self._cards[d["id"]] = card
            self.list_lay.addWidget(card)
        self.list_lay.addStretch(1)

    def _on_card_clicked(self, design: dict) -> None:
        did = design["id"]
        if self._current_id != did:
            if not self.detail.commit(silent=True):
                return
        self._current_id = did
        for cid, card in self._cards.items():
            card.set_selected(cid == did)
        fresh = self.service.store.get_script_design(did) or design
        self.detail.set_design(fresh)
        self.detail_scroll.verticalScrollBar().setValue(0)
        self.designSelected.emit(fresh)

    def commit_pending(self) -> bool:
        return self.detail.commit(silent=True)

    def create_from_selection(self) -> dict | None:
        if not self._is_editing():
            Toast.show(self, "Pulsa «Editar guion» para seleccionar un fragmento y crear un diseño.", "info")
            return None
        sel = self._get_selection()
        if not sel or not sel[0].strip():
            Toast.show(self, "Selecciona primero un fragmento del guion en el editor.", "info")
            return None
        quote, start, end = sel
        if not self.detail.commit(silent=True):
            return None
        try:
            source_text = self._get_text() if self._get_text else None
            d = self.service.add_script_design(
                self.project_id, self.script_rel, quote=quote, start_offset=start, end_offset=end,
                kind="visual", source_text=source_text,
            )
        except Exception as exc:
            Toast.show(self, f"No se pudo crear el diseño: {exc}", "error", 4200)
            return None
        self.refresh(select_id=d["id"])
        self.designsChanged.emit()
        self.designSelected.emit(d)
        self.detail.focus_title()
        Toast.show(self, "Diseño creado · escribe la descripción visual y adjunta imágenes o video")
        return d

    def attach_files(self, paths: list[str]) -> int:
        if not paths:
            return 0
        if not self._current_id:
            if not self._is_editing():
                Toast.show(self, "Selecciona un diseño de la lista para adjuntar archivos.", "info")
                return 0
            d = self.create_from_selection()
            if not d:
                return 0
        self.detail.commit(silent=True)
        return self.detail.attach_files(paths)

    # -------------------------------------------------------------- callbacks
    def _on_saved(self, updated: dict) -> None:
        if self._refreshing:
            return
        # sincroniza lista y detalle sin perder campos recién guardados
        self._designs = self.service.list_script_designs(self.project_id, self.script_rel)
        self._current_id = updated.get("id")
        self._rebuild_cards()
        if self.detail.design and self.detail.design.get("id") == updated.get("id"):
            # conserva foco y edición: solo refresca estado/adjuntos del detalle
            self.detail._design = updated
            self.detail._update_status_button()
        self.count_badge.setText(str(len(self._designs)))
        opened = sum(1 for d in self._designs if d.get("status") == "abierto")
        self.count_badge.setToolTip(f"{opened} abiertos de {len(self._designs)} diseños visuales")
        self.designsChanged.emit()

    def _on_deleted(self, design_id: str) -> None:
        if self._current_id == design_id:
            self._current_id = None
        self.refresh()
        Toast.show(self, "Diseño visual eliminado")
        self.designsChanged.emit()

    def _on_attachments(self, updated: dict) -> None:
        self._designs = self.service.list_script_designs(self.project_id, self.script_rel)
        self._rebuild_cards()
        self.designsChanged.emit()


# ============================================================================
# EDITOR DE GUIÓN (VISTA LECTURA + PANTALLA DIVIDIDA AL EDITAR)
# ============================================================================
class GuionEditor(QWidget):
    saved = pyqtSignal(str)
    restored = pyqtSignal(str)

    def __init__(self, service, channel_root: Path, rel_path: str, project_id: str | None = None,
                 missing_text: str = "", on_saved=None, parent=None):
        super().__init__(parent)
        self.service = service
        self.channel_root = Path(channel_root)
        self.rel_path = rel_path
        self.project_id = project_id
        self.missing_text = missing_text
        self.on_saved = on_saved
        self._editing = False
        self._current_text = ""
        self._prev_side = 1
        self._build()
        self.reload()
        # La auditoría es la vista visible por defecto en la pestaña Guión:
        # se lanza en segundo plano al abrir el editor.
        QTimer.singleShot(0, self.audit_panel.ensure_audit)

    @property
    def abs_path(self) -> Path:
        return self.channel_root / self.rel_path

    # --------------------------------------------------------------- build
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
        self.history_btn = make_button("Historial", "history", "ghost", color=theme.MUTED,
                                       on_click=self._open_history, icon_size=15)
        bar.addWidget(self.history_btn)
        self.edit_btn = make_button("Editar guion", "pen", "outline", color=theme.AMBER_BRIGHT,
                                    on_click=self._toggle_edit, icon_size=14)
        bar.addWidget(self.edit_btn)
        root.addLayout(bar)

        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)

        # ------------------------------------------------ izquierda: guion
        self.card = QFrame()
        self.card.setProperty("role", "card")
        self.card.setStyleSheet(
            f"QFrame[role='card'] {{ background-color:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}"
        )
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(8, 8, 6, 8)
        cl.setSpacing(0)
        body.addWidget(self.card, 1)

        self.view = MarkdownView(padding=18)
        cl.addWidget(self.view, 1)

        self.edit_host = QWidget()
        el = QVBoxLayout(self.edit_host)
        el.setContentsMargins(8, 6, 8, 4)
        el.setSpacing(8)
        self.editor = DesignTextEdit()
        self.editor.setFont(QFont("DejaVu Sans Mono", 12))
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER}; border-radius:10px;"
            f"padding:14px; color:{theme.TEXT}; selection-background-color:#6B4A1F; }}"
            f"QPlainTextEdit:focus {{ border-color:{theme.AMBER}; }}"
        )
        self.editor.createDesignRequested.connect(self._create_design_from_editor)
        self.editor.filesDropped.connect(self._on_files_dropped)
        self.editor.selectionChanged.connect(self._on_selection_changed)
        self.editor.textChanged.connect(self._on_text_changed)
        el.addWidget(self.editor, 1)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.sel_lbl = QLabel("Selecciona un fragmento para crear un diseño visual.")
        self.sel_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:11px;")
        foot.addWidget(self.sel_lbl, 1)
        note = QLabel("Versión previa en Git local al guardar.")
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        foot.addWidget(note)
        cancel = make_button("Cancelar", None, "ghost", on_click=self._cancel_edit)
        save = make_button("Guardar cambios", "save", "primary", color="#1A1206", on_click=self._save)
        foot.addWidget(cancel)
        foot.addWidget(save)
        el.addLayout(foot)
        self.edit_host.hide()
        cl.addWidget(self.edit_host, 1)

        # ---------------------------------------- derecha: diseños / comentarios
        side = QFrame()
        side.setFixedWidth(392)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        tab_holder = QWidget()
        th = QHBoxLayout(tab_holder)
        th.setContentsMargins(14, 0, 8, 0)
        self.side_tabs = TabBar(["Diseños · 0", "Auditoría", "Comentarios"])
        th.addWidget(self.side_tabs)
        sl.addWidget(tab_holder)
        self.comments = CommentsPanel(
            self.service, self.project_id or "", "content", target_type="script",
            target_id=self.rel_path, target_label=f"Guión · {Path(self.rel_path).name}",
        )
        self.design_panel = DesignPanel(
            self.service, self.project_id or "", self.rel_path,
            get_selection=self._get_selection, is_editing=lambda: self._editing,
            get_text=lambda: self.editor.toPlainText() if self._editing else self._current_text,
        )
        self.audit_panel = AuditPanel(
            self.service, self.project_id or "", self.rel_path,
        )
        self.side_stack = QStackedWidget()
        self.side_stack.addWidget(self.design_panel)
        self.side_stack.addWidget(self.audit_panel)
        self.side_stack.addWidget(self.comments)
        sl.addWidget(self.side_stack, 1)
        self.side_tabs.currentChanged.connect(self._on_side_tab)
        self.side_tabs.set_current(1, emit=False)
        self.side_stack.setCurrentIndex(1)
        self.design_panel.designSelected.connect(self._on_design_selected)
        self.design_panel.designsChanged.connect(self._on_designs_changed)
        self.audit_panel.locateRequested.connect(self._locate_from_audit)
        body.addWidget(side)

        self._shortcut = QShortcut(QKeySequence("Ctrl+Shift+D"), self)
        self._shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._shortcut.activated.connect(self._create_design_from_shortcut)

    # ------------------------------------------------------------ reload
    def reload(self) -> None:
        exists = self.abs_path.is_file()
        if exists:
            self._current_text = normalize_text(read_text(self.abs_path))
            try:
                mtime = friendly_date(datetime.fromtimestamp(self.abs_path.stat().st_mtime).astimezone().isoformat(timespec="seconds"))
            except Exception:
                mtime = ""
        else:
            self._current_text = self.missing_text
            mtime = "sin archivo en disco"
        words = len(self._current_text.split())
        lines = len(self._current_text.splitlines())
        self.meta_lbl.setText(
            f"{words:,} palabras · {lines:,} líneas · {mtime}".replace(",", ".")
            + ("" if exists else " · se creará al guardar")
        )
        self.view.set_markdown(self._current_text or "_Documento vacío._")
        if self._editing:
            self.editor.setPlainText(self._current_text)
        self.design_panel.refresh()
        self.comments.refresh()
        self._update_side_labels()

    def _update_side_labels(self) -> None:
        try:
            self.side_tabs.set_label(0, f"Diseños · {len(self.design_panel.designs)}")
        except Exception:
            pass

    # ------------------------------------------------------- view / edit mode
    def _on_side_tab(self, index: int) -> None:
        idx = index if index in (0, 1, 2) else 0
        self.side_stack.setCurrentIndex(idx)
        if idx == 1:
            self.audit_panel.ensure_audit()

    def _toggle_edit(self) -> None:
        if self._editing:
            self._cancel_edit()
            return
        self.design_panel.commit_pending()
        self._editing = True
        self._prev_side = self.side_tabs.currentIndex()
        self.editor.setPlainText(self._current_text)
        self.editor.document().setModified(False)
        self.view.hide()
        self.edit_host.show()
        self.edit_btn.setText("Viendo")
        self.edit_btn.setIcon(icon("eye", theme.MUTED, 14))
        self.edit_btn.setProperty("role", "ghost")
        _repolish(self.edit_btn)
        self.side_tabs.set_current(0, emit=True)
        self.design_panel.refresh()
        self._update_side_labels()
        self._on_selection_changed()
        self._update_highlights()
        self.editor.setFocus()

    def _exit_edit_to_view(self) -> None:
        self._editing = False
        self.edit_host.hide()
        self.view.show()
        self.edit_btn.setText("Editar guion")
        self.edit_btn.setIcon(icon("pen", theme.AMBER_BRIGHT, 14))
        self.edit_btn.setProperty("role", "outline")
        _repolish(self.edit_btn)
        self.editor.setExtraSelections([])
        self.side_tabs.set_current(self._prev_side, emit=True)

    def _cancel_edit(self) -> None:
        if self.editor.document().isModified():
            if not confirm(self, "Descartar cambios del guion",
                           "Hay cambios sin guardar en el texto. Se descartarán y se mantendrá la versión guardada en disco.",
                           "Descartar", danger=True):
                return
        self.design_panel.commit_pending()
        self._exit_edit_to_view()
        self.reload()

    def _save(self) -> None:
        if not self.design_panel.commit_pending():
            return
        content = self.editor.toPlainText()
        try:
            self.service.save_text_file(
                self.rel_path, content, self.project_id,
                f"Edición manual · {Path(self.rel_path).name}",
            )
        except Exception as exc:
            Toast.show(self, f"No se pudo guardar: {exc}", "error", 4200)
            return
        self.editor.document().setModified(False)
        self._exit_edit_to_view()
        self.reload()
        self.audit_panel.mark_stale()
        Toast.show(self, "Guion guardado · versión anterior registrada en Git")
        self.saved.emit(self.rel_path)
        if self.on_saved:
            self.on_saved(self.rel_path)

    # ------------------------------------------------------- selection/design
    def _get_selection(self) -> tuple[str, int, int] | None:
        if not self._editing:
            return None
        cur = self.editor.textCursor()
        if not cur.hasSelection():
            return None
        s, e = cur.selectionStart(), cur.selectionEnd()
        text = self.editor.toPlainText()
        return text[s:e], s, e

    def _on_selection_changed(self) -> None:
        if not self._editing:
            self.sel_lbl.setText("Selecciona un fragmento para crear un diseño visual.")
            return
        cur = self.editor.textCursor()
        if cur.hasSelection():
            text = self.editor.toPlainText()
            s, e = cur.selectionStart(), cur.selectionEnd()
            ls, le = line_numbers_for_range(text, s, e)
            words = len(text[s:e].split())
            self.sel_lbl.setText(f"Selección · líneas {ls}–{le} · {words} palabra{'s' if words != 1 else ''}")
            self.sel_lbl.setToolTip("Pulsa «Nuevo con selección» en el panel de diseños o Ctrl+Shift+D")
        else:
            self.sel_lbl.setText("Selecciona un fragmento para crear un diseño visual")
            self.sel_lbl.setToolTip("Selecciona texto y pulsa «Nuevo con selección» o Ctrl+Shift+D")

    def _create_design_from_editor(self) -> None:
        self.design_panel.create_from_selection()

    def _create_design_from_shortcut(self) -> None:
        if self._editing:
            self.design_panel.create_from_selection()
        else:
            Toast.show(self, "Pulsa «Editar guion» para seleccionar un fragmento y crear un diseño.", "info")

    def _on_files_dropped(self, paths: list) -> None:
        if self._editing and self.editor.textCursor().hasSelection() and not self.design_panel.current_design_id:
            self.design_panel.create_from_selection()
        self.design_panel.attach_files(paths)

    def _on_text_changed(self) -> None:
        if self._editing:
            self._on_selection_changed()
            self._update_highlights()

    def _on_design_selected(self, design: dict) -> None:
        if self._editing:
            text = self.editor.toPlainText()
            s, e, _ok = anchor_quote(text, design.get("quote", ""),
                                     design.get("start_offset"), design.get("end_offset"))
            if e > s and e <= len(text):
                cur = QTextCursor(self.editor.document())
                cur.setPosition(s)
                cur.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
                self.editor.setTextCursor(cur)
                self.editor.ensureCursorVisible()
            self._update_highlights()
        else:
            if not self._find_in_view(design):
                Toast.show(self, "No se encontró el fragmento en la vista actual del guion.", "info")

    def _on_designs_changed(self) -> None:
        self._update_side_labels()
        self._update_highlights()

    def _find_in_view(self, design: dict) -> bool:
        import re
        quote = design.get("quote", "") or ""
        collapsed = " ".join(quote.split())
        plain = " ".join(re.sub(r"[*_`#>]+", " ", collapsed).split())
        candidates = [quote, collapsed, plain]
        if len(plain) > 60:
            candidates.append(plain[:60])
        for cand in candidates:
            if cand and self.view.find(cand):
                return True
        return False

    def _update_highlights(self) -> None:
        if not self._editing:
            self.editor.setExtraSelections([])
            return
        text = self.editor.toPlainText()
        current_id = self.design_panel.current_design_id
        selections = []
        for d in self.design_panel.designs:
            quote = d.get("quote", "") or ""
            if not quote.strip():
                continue
            s, e, ok = anchor_quote(text, quote, d.get("start_offset"), d.get("end_offset"))
            if e <= s or e > len(text):
                continue
            if not ok and not quote:
                continue
            sel = QTextEdit.ExtraSelection()
            cur = QTextCursor(self.editor.document())
            cur.setPosition(s)
            cur.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = cur
            fmt = QTextCharFormat()
            is_current = d["id"] == current_id
            fmt.setBackground(QColor(244, 166, 58, 62 if is_current else 24))
            if is_current:
                fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SingleUnderline)
                fmt.setUnderlineColor(QColor(theme.AMBER))
            sel.format = fmt
            selections.append(sel)
        self.editor.setExtraSelections(selections)

    # -------------------------------------------------------------- history
    def _open_history(self) -> None:
        dlg = VersionHistoryDialog(
            self, self.service, self.rel_path, self.project_id,
            title=f"Versiones · {Path(self.rel_path).name}",
            on_restore=self._after_restore,
        )
        dlg.exec()

    def _after_restore(self) -> None:
        self.design_panel.commit_pending()
        self._editing = False
        self.edit_host.hide()
        self.view.show()
        self.edit_btn.setText("Editar guion")
        self.edit_btn.setIcon(icon("pen", theme.AMBER_BRIGHT, 14))
        self.edit_btn.setProperty("role", "outline")
        _repolish(self.edit_btn)
        self.editor.setExtraSelections([])
        self.reload()
        self.audit_panel.mark_stale()
        self.restored.emit(self.rel_path)
        if self.on_saved:
            self.on_saved(self.rel_path)

    # ------------------------------------------------- auditoría -> guion
    def _locate_from_audit(self, beat_id: str, quote: str = "") -> str:
        """Selecciona el fragmento del guion correspondiente a un hallazgo del panel Auditoría.

        Resolución sobre el Markdown crudo del editor:
        1. Localiza el bloque del beat por su encabezado «### Beat <id>».
        2. Busca la cita dentro del bloque (tolera marcas Markdown inline y espacios).
        3. Si la cita ya no coincide (guion editado a mano), selecciona el encabezado del beat
           más cercano y avisa. Si ni el beat existe, busca la cita globalmente o avisa.
        Devuelve "exact" | "beat" | "not_found" (útil para pruebas).
        """
        if not self._editing:
            self._toggle_edit()
        text = self.editor.toPlainText()
        quote = (quote or "").strip()
        if quote.endswith("…"):
            quote = quote[:-1].rstrip()
        heading_re = re.compile(r"^###\s+Beat\s+" + re.escape(beat_id) + r"\b.*$", re.M)
        hmatch = heading_re.search(text)
        if hmatch:
            start = hmatch.start()
            rest = text[hmatch.end():]
            next_heading = re.search(r"^#{2,3}\s+", rest, re.M)
            end = hmatch.end() + next_heading.start() if next_heading else len(text)
            span = self._find_quote_span(text, quote, start, end) if quote else None
            if span is not None:
                self._select_span(span[0], span[1])
                return "exact"
            # Respaldo limpio: enfocar el beat más cercano (encabezado) y avisar.
            self._select_span(hmatch.start(), hmatch.end())
            Toast.show(self, f"El texto del beat {beat_id} cambió respecto a la auditoría; se enfocó el beat.", "info", 3600)
            return "beat"
        # Sin encabezado del beat: último recurso, buscar la cita en todo el guion.
        if quote:
            span = self._find_quote_span(text, quote, 0, len(text))
            if span is not None:
                self._select_span(span[0], span[1])
                Toast.show(self, f"No se encontró el encabezado del beat {beat_id}; se localizó la cita.", "info", 3600)
                return "exact"
        Toast.show(self, f"No se encontró el beat {beat_id} en el guion actual; puede haber cambiado.", "info", 3600)
        return "not_found"

    @staticmethod
    def _find_quote_span(text: str, quote: str, start: int, end: int) -> tuple[int, int] | None:
        """Busca una cita tolerando espacios y marcas Markdown inline (**, *, _, `)."""
        if not quote:
            return None
        seg = text[start:end]
        pos = seg.find(quote)
        if pos >= 0:
            return start + pos, start + pos + len(quote)
        tokens = [re.escape(tok) for tok in quote.split() if tok]
        if not tokens:
            return None
        pattern = r"[\s*_`]+".join(tokens)
        m = re.search(pattern, seg)
        if m is None:
            m = re.search(pattern, seg, re.IGNORECASE)
        if m is None:
            return None
        return start + m.start(), start + m.end()

    def _select_span(self, start: int, end: int) -> None:
        cur = QTextCursor(self.editor.document())
        cur.setPosition(max(0, min(start, len(self.editor.toPlainText()))))
        cur.setPosition(max(start, min(end, len(self.editor.toPlainText()))), QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cur)
        self.editor.ensureCursorVisible()
        self._update_highlights()
