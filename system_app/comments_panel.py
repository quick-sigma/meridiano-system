"""Panel de comentarios persistidos en SQLite y exportados a la bandeja OpenCode."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal, QEvent
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .dialogs import confirm, prompt_text
from .widgets import (
    ClickableFrame, COMMENT_KINDS, clear_layout, ElidedLabel, friendly_date, icon_button,
    kind_badge, label, make_button, Toast,
)

KIND_OPTIONS = [
    ("Nota", "nota"), ("Corrección", "correccion"), ("Idea", "idea"),
    ("Aprobación", "aprobacion"), ("Pregunta", "pregunta"),
]


class CommentCard(QFrame):
    def __init__(self, panel: "CommentsPanel", comment: dict, show_target: bool):
        super().__init__()
        self.panel = panel
        self.comment = comment
        self.setStyleSheet(
            f"QFrame {{ background-color:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:10px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 10, 9)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(kind_badge(comment["kind"], 9))
        if comment["status"] == "resuelto":
            done = QLabel("resuelto")
            done.setStyleSheet(f"color:{theme.GREEN}; font-size:10px; font-weight:700; padding:2px 4px;")
            top.addWidget(done)
        top.addStretch(1)
        edit_btn = icon_button("pencil", "Editar comentario", theme.FAINT, 13, lambda: self._edit())
        edit_btn.setFixedSize(25, 25)
        done_btn = icon_button("refresh" if comment["status"] == "resuelto" else "check",
                               "Reabrir" if comment["status"] == "resuelto" else "Marcar como resuelto",
                               theme.FAINT, 14, self._toggle_status)
        done_btn.setFixedSize(25, 25)
        del_btn = icon_button("trash", "Eliminar comentario", theme.FAINT, 13, self._delete)
        del_btn.setFixedSize(25, 25)
        for b in (edit_btn, done_btn, del_btn):
            b.setStyleSheet(f"QPushButton {{ border:none; background:transparent; padding:3px; }} QPushButton:hover {{ background:{theme.PANEL_3}; }}")
            top.addWidget(b)
        lay.addLayout(top)
        if show_target:
            tl = QLabel(comment.get("target_label") or "—")
            tl.setFont(theme.font(10.5, QFont.Weight.DemiBold))
            tl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; border:none; background:transparent;")
            tl.setWordWrap(True)
            lay.addWidget(tl)
        body = QLabel(comment["body"])
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setFont(theme.font(12.5))
        dim = comment["status"] == "resuelto"
        body.setStyleSheet(f"color:{theme.MUTED if dim else theme.TEXT}; border:none; background:transparent; line-height:1.45;")
        lay.addWidget(body)
        meta = QLabel(f"{comment.get('author', 'Director')} · {friendly_date(comment.get('created_at'))}")
        meta.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; border:none; background:transparent;")
        lay.addWidget(meta)

    def _edit(self) -> None:
        text = prompt_text(self, "Editar comentario", "Se guarda en SQLite y se actualiza la bandeja de OpenCode.",
                           self.comment["body"], "Comentario", save_text="Guardar cambios")
        if text:
            self.panel.service.update_comment(self.comment["id"], body=text)
            self.panel.refresh()
            self.panel.commentsChanged.emit()

    def _toggle_status(self) -> None:
        new = "abierto" if self.comment["status"] == "resuelto" else "resuelto"
        self.panel.service.update_comment(self.comment["id"], status=new)
        self.panel.refresh()
        self.panel.commentsChanged.emit()

    def _delete(self) -> None:
        if confirm(self, "Eliminar comentario", "El comentario se borrará de la base local y de la bandeja de OpenCode. Esta acción no se puede deshacer.",
                   "Eliminar", danger=True):
            self.panel.service.delete_comment(self.comment["id"])
            self.panel.refresh()
            self.panel.commentsChanged.emit()


class CommentsPanel(QFrame):
    commentsChanged = pyqtSignal()

    def __init__(self, service, project_id: str, section: str, target_type: str = "section",
                 target_id: str = "section", target_label: str = "Sección completa", parent=None,
                 show_toggle: bool = True):
        super().__init__(parent)
        self.setProperty("role", "commentpane")
        self.service = service
        self.project_id = project_id
        self.section = section
        self.target_type = target_type
        self.target_id = target_id
        self.target_label = target_label
        self._section_mode = (target_type == "section" or target_id == "section")
        self._show_toggle = show_toggle
        self.setMinimumWidth(272)
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 15, 14, 14)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(6)
        title = QLabel("COMENTARIOS")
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
        root.addLayout(head)

        self.target_lbl = ElidedLabel(self.target_label)
        self.target_lbl.setFont(theme.font(12, QFont.Weight.DemiBold))
        self.target_lbl.setStyleSheet(f"color:{theme.TEXT}; background:transparent; border:none;")
        root.addWidget(self.target_lbl)

        self.scope_btn = QPushButton("Ver toda la sección")
        self.scope_btn.setProperty("role", "chip")
        self.scope_btn.setCheckable(True)
        self.scope_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scope_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:1px solid {theme.BORDER}; color:{theme.MUTED};"
            f"border-radius:11px; padding:4px 9px; font-size:10.5px; font-weight:600; text-align:left; }}"
            f"QPushButton:hover {{ color:{theme.TEXT}; border-color:#3D4E61; }}"
            f"QPushButton:checked {{ color:{theme.AMBER_BRIGHT}; border-color:rgba(244,166,58,0.6); background:rgba(244,166,58,0.08); }}"
        )
        self.scope_btn.setChecked(self._section_mode)
        self.scope_btn.clicked.connect(self._toggle_scope)
        if self._show_toggle:
            root.addWidget(self.scope_btn, 0, Qt.AlignmentFlag.AlignLeft)
        else:
            self.scope_btn.hide()

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 4, 4, 4)
        self.list_lay.setSpacing(8)
        self.list_lay.addStretch(1)
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color:{theme.BORDER_SOFT}; border:none;")
        root.addWidget(sep)

        self.composer = QPlainTextEdit()
        self.composer.setPlaceholderText("Añadir comentario para el director…")
        self.composer.setFixedHeight(62)
        self.composer.setTabChangesFocus(True)
        self.composer.setStyleSheet(
            f"QPlainTextEdit {{ background-color:{theme.BG_DEEP}; border:1px solid {theme.BORDER}; border-radius:9px;"
            f"padding:7px 9px; font-size:12px; color:{theme.TEXT}; }}"
            f"QPlainTextEdit:focus {{ border-color:{theme.AMBER}; }}"
        )
        self.composer.installEventFilter(self)
        root.addWidget(self.composer)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.kind_combo = QComboBox()
        for text, value in KIND_OPTIONS:
            self.kind_combo.addItem(text, value)
        self.kind_combo.setFixedHeight(30)
        self.kind_combo.setStyleSheet("QComboBox { padding:4px 22px 4px 8px; font-size:11px; border-radius:8px; }")
        row.addWidget(self.kind_combo, 1)
        self.add_btn = make_button("Comentar", "send", "primary", icon_size=13, on_click=self._add)
        self.add_btn.setStyleSheet(
            f"QPushButton {{ background:{theme.AMBER}; color:#1A1206; border:none; border-radius:8px;"
            f"padding:6px 11px; font-size:11.5px; font-weight:700; }}"
            f"QPushButton:hover {{ background:{theme.AMBER_BRIGHT}; }}"
        )
        row.addWidget(self.add_btn)
        root.addLayout(row)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.composer and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self._add()
                return True
        return super().eventFilter(obj, event)

    def _toggle_scope(self, checked: bool) -> None:
        self._section_mode = checked or self.target_type == "section"
        self.refresh()

    def set_target(self, target_type: str, target_id: str, target_label: str) -> None:
        self.target_type = target_type
        self.target_id = target_id
        self.target_label = target_label
        self.target_lbl.setFullText(target_label)
        if target_type == "section" or target_id == "section":
            self._section_mode = True
            self.scope_btn.setChecked(True)
            self.scope_btn.hide()
        else:
            self._section_mode = False
            self.scope_btn.setChecked(False)
            if self._show_toggle:
                self.scope_btn.show()
        self.refresh()

    def _add(self) -> None:
        body = self.composer.toPlainText().strip()
        if not body:
            self.composer.setFocus()
            return
        kind = self.kind_combo.currentData() or "nota"
        self.service.add_comment(
            project_id=self.project_id, section=self.section, target_type=self.target_type,
            target_id=self.target_id, target_label=self.target_label, body=body, kind=kind,
        )
        self.composer.clear()
        self.refresh()
        self.commentsChanged.emit()
        Toast.show(self, "Comentario guardado · añadido a la bandeja de OpenCode")

    def refresh(self) -> None:
        all_comments = self.service.store.list_comments(self.project_id, self.section)
        if self._section_mode or self.target_type == "section":
            visible = all_comments
        else:
            visible = [c for c in all_comments if c["target_id"] == self.target_id]
        open_count = sum(1 for c in visible if c["status"] != "resuelto")
        total = len(visible)
        self.count_badge.setText(str(open_count if open_count else total))
        self.count_badge.setToolTip(f"{open_count} abiertos de {total} comentarios")
        section_total = len(all_comments)
        if self.target_type == "section":
            self.target_lbl.setFullText("Sección completa")
            self.scope_btn.setText(f"Todos los comentarios de la sección ({section_total})")
        else:
            self.target_lbl.setFullText(self.target_label)
            self.scope_btn.setText(f"Ver toda la sección ({section_total})" if not self._section_mode else f"Solo este elemento")
        # rebuild list
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not visible:
            empty = QWidget()
            el = QVBoxLayout(empty)
            el.setContentsMargins(6, 26, 6, 26)
            el.setSpacing(8)
            el.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
            ic = QLabel()
            from .icons import pixmap
            ic.setPixmap(pixmap("message", theme.FAINT, 26))
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(ic)
            t = QLabel("Sin comentarios todavía")
            t.setFixedWidth(232)
            t.setFont(theme.font(12.5, QFont.Weight.DemiBold))
            t.setStyleSheet(f"color:{theme.MUTED}; border:none; background:transparent;")
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(t)
            hint_text = ("Escribe una corrección, una idea o una pregunta para OpenCode. Se guarda al instante en disco."
                         if self.target_type != "section" else
                         "Aún no hay comentarios en esta sección. Puedes dejar una nota general o seleccionar un elemento.")
            hint = QLabel(hint_text)
            hint.setWordWrap(True)
            hint.setFixedWidth(236)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px; border:none; background:transparent;")
            el.addWidget(hint)
            self.list_lay.addWidget(empty)
            self.list_lay.addStretch(1)
            return
        show_target = self._section_mode
        for c in visible:
            self.list_lay.addWidget(CommentCard(self, c, show_target=show_target))
        self.list_lay.addStretch(1)