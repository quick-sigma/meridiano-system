"""Sección Comentarios y respuestas: bandeja de comentarios de redes clasificados y respuesta."""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .. import theme
from ..dialogs import confirm, form_dialog
from ..widgets import (
    ClickableFrame, ElidedLabel, EmptyState, Toast, avatar_chip, badge, clear_layout,
    eyebrow, friendly_date, hline, icon_button, icon, label, make_button, make_search,
)
from .tabbar import TabBar

SOCIAL_KINDS = {
    "pregunta": ("Pregunta", "blue"),
    "correccion": ("Corrección", "amber"),
    "sugerencia": ("Sugerencia", "purple"),
    "elogio": ("Elogio", "green"),
    "spam": ("Spam", "red"),
    "otro": ("Otro", "muted"),
}
STATUS_LABELS = {"pendiente": ("Pendiente", "amber"), "respondido": ("Respondido", "green"), "archivado": ("Archivado", "muted")}

TAB_FILTERS = [
    ("Todos", None), ("Preguntas", "pregunta"), ("Correcciones", "correccion"),
    ("Sugerencias", "sugerencia"), ("Elogios", "elogio"), ("Spam / otros", "spam_otros"),
    ("Respondidos", "respondidos"),
]


class SocialRow(ClickableFrame):
    def __init__(self, comment: dict, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self.comment = comment
        self._on_click = on_click
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(9)
        lay.addWidget(avatar_chip(comment.get("author", "?"), theme.AMBER, 34), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        who = ElidedLabel(comment.get("author", "Anónimo"))
        who.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        who.setStyleSheet(f"color:{theme.TEXT};")
        top.addWidget(who, 1)
        st = comment.get("status", "pendiente")
        st_label, st_tone = STATUS_LABELS.get(st, (st, "muted"))
        top.addWidget(badge(st_label, st_tone, 9, "2px 6px"))
        col.addLayout(top)
        meta = QHBoxLayout()
        meta.setSpacing(5)
        kind_label, kind_tone = SOCIAL_KINDS.get(comment.get("kind"), ("Otro", "muted"))
        meta.addWidget(badge(kind_label, kind_tone, 9, "2px 6px"))
        plat = QLabel(f"{comment.get('platform', '')} · {friendly_date(comment.get('published_at'))}")
        plat.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        meta.addWidget(plat)
        meta.addStretch(1)
        col.addLayout(meta)
        body = ElidedLabel(comment.get("body", ""), Qt.TextElideMode.ElideRight)
        body.setFont(theme.font(11.5))
        body.setStyleSheet(f"color:{theme.MUTED};")
        col.addWidget(body)
        if (comment.get("reply_body") or "").strip():
            r = QLabel("↳ " + comment["reply_body"])
            r.setWordWrap(True)
            r.setMaximumHeight(34)
            r.setStyleSheet(f"color:{theme.GREEN}; font-size:10.5px;")
            col.addWidget(r)
        lay.addLayout(col, 1)
        self.clicked.connect(lambda: self._on_click(self.comment["id"]))


class ResponsesSection(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._all: list[dict] = []
        self._filtered: list[dict] = []
        self._current_id: str = ""
        self._dirty = False
        self._build()
        self.refresh(keep_id=None)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(11)
        head = QHBoxLayout()
        s = QLabel("Comentarios de YouTube, TikTok y otras redes clasificados por tipo. Redacta y guarda tu respuesta; la bandeja de OpenCode se actualiza al instante.")
        s.setWordWrap(True)
        s.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        head.addWidget(s, 1)
        head.addWidget(make_button("Añadir comentario", "plus", "primary", color="#1A1206", on_click=self._add))
        root.addLayout(head)
        self.tabs = TabBar([])
        self.tabs.currentChanged.connect(self._on_tab)
        root.addWidget(self.tabs)
        body = QHBoxLayout()
        body.setSpacing(12)
        # lista
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(392)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 8, 10)
        pl.setSpacing(8)
        self.search = make_search("Buscar autor, texto, pieza…")
        self.search.textChanged.connect(self._apply_filter)
        pl.addWidget(self.search)
        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(5)
        self.list_scroll.setWidget(self.host)
        pl.addWidget(self.list_scroll, 1)
        body.addWidget(pane)
        # detalle
        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        body.addWidget(self.detail_host, 1)
        root.addLayout(body, 1)
        self._tab_index = 0

    def _tab_labels(self) -> list[str]:
        def count(pred):
            return sum(1 for c in self._all if pred(c))
        return [
            f"Todos · {len(self._all)}",
            f"Preguntas · {count(lambda c: c.get('kind') == 'pregunta')}",
            f"Correcciones · {count(lambda c: c.get('kind') == 'correccion')}",
            f"Sugerencias · {count(lambda c: c.get('kind') == 'sugerencia')}",
            f"Elogios · {count(lambda c: c.get('kind') == 'elogio')}",
            f"Spam / otros · {count(lambda c: c.get('kind') in ('spam', 'otro'))}",
            f"Respondidos · {count(lambda c: c.get('status') == 'respondido')}",
        ]

    def _current_pred(self, kind_filter):
        if kind_filter == "spam_otros":
            return lambda c: c.get("kind") in ("spam", "otro")
        if kind_filter == "respondidos":
            return lambda c: c.get("status") == "respondido"
        if kind_filter:
            return lambda c: c.get("kind") == kind_filter
        return lambda c: True

    # ------------------------------------------------------------------ data
    def refresh(self, keep_id: str | None = None) -> None:
        self._all = self.store.list_social_comments(self.pid)
        self.tabs.blockSignals(True)
        self.tabs.set_tabs(self._tab_labels())
        idx = min(self._tab_index, len(TAB_FILTERS) - 1)
        self.tabs.set_current(idx, emit=False)
        self.tabs.blockSignals(False)
        self._dirty = False
        self._apply_filter(keep_id=keep_id)

    def _on_tab(self, index: int) -> None:
        if self._dirty:
            self._save_draft(silent=True)
        self._tab_index = index
        self._apply_filter(keep_id=None)

    def _apply_filter(self, *_args, keep_id: str | None = None) -> None:
        kind_filter = TAB_FILTERS[min(self._tab_index, len(TAB_FILTERS) - 1)][1]
        pred = self._current_pred(kind_filter)
        q = self.search.text().strip().lower()
        out = []
        for c in self._all:
            if not pred(c):
                continue
            if q:
                hay = " ".join(str(c.get(k, "")) for k in ("author", "body", "platform", "target_label", "reply_body")).lower()
                if q not in hay:
                    continue
            out.append(c)
        self._filtered = out
        self._rebuild_list()
        # selección
        pick = keep_id if keep_id and any(c["id"] == keep_id for c in self._filtered) else ""
        if not pick:
            if self._current_id and any(c["id"] == self._current_id for c in self._filtered):
                pick = self._current_id
            else:
                pending = [c for c in self._filtered if c.get("status") == "pendiente" and c.get("kind") != "spam"]
                if pending:
                    pick = pending[0]["id"]
                elif self._filtered:
                    pick = self._filtered[0]["id"]
        if pick:
            self._select(pick, save_draft=False)
        else:
            self._current_id = ""
            self._show_empty()

    def _rebuild_list(self) -> None:
        clear_layout(self.list_lay)
        if not self._filtered:
            e = QLabel("Sin comentarios en esta vista.")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:28px 10px;")
            self.list_lay.addWidget(e)
            self.list_lay.addStretch(1)
            return
        for c in self._filtered:
            row = SocialRow(c, self._on_row_clicked, self.host)
            row.set_selected(c["id"] == self._current_id)
            self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)

    def _on_row_clicked(self, cid: str) -> None:
        if cid == self._current_id:
            return
        if self._dirty:
            self._save_draft(silent=True)
        self._select(cid, save_draft=False)

    def _select(self, cid: str, save_draft: bool = True) -> None:
        if save_draft and self._dirty:
            self._save_draft(silent=True)
        c = next((x for x in self._all if x["id"] == cid), None)
        self._current_id = cid if c else ""
        self._rebuild_list()
        if not c:
            self._show_empty()
            return
        self._build_detail(c)

    # ---------------------------------------------------------------- detail
    def _clear_detail(self) -> None:
        clear_layout(self.detail_lay)

    def _show_empty(self) -> None:
        self._clear_detail()
        if not self._all:
            empty = EmptyState(
                "message", "Sin comentarios de la audiencia todavía",
                "Cuando lleguen comentarios de YouTube o TikTok, regístralos aquí para clasificarlos y responderlos. "
                "En el canal de demostración hay una bandeja de ejemplo; en el canal real empieza vacía.",
                "Añadir comentario", "plus", self.detail_host)
            empty.actionClicked.connect(self._add)
            self.detail_lay.addWidget(empty, 1)
        else:
            self._clear_detail()
            self.detail_lay.addWidget(EmptyState("message", "Ningún comentario en esta pestaña",
                                                 "Prueba con otra categoría, limpia la búsqueda o vuelve a «Todos».",
                                                 parent=self.detail_host), 1)

    def _build_detail(self, c: dict) -> None:
        self._clear_detail()
        host = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host_l = QVBoxLayout(host)
        host_l.setContentsMargins(0, 0, 8, 14)
        host_l.setSpacing(12)
        scroll.setWidget(host)
        self.detail_lay.addWidget(scroll)

        # ficha del comentario
        card = QFrame()
        card.setProperty("role", "card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 16, 18, 16)
        cl.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(avatar_chip(c.get("author", "?"), theme.AMBER, 40))
        tc = QVBoxLayout()
        tc.setSpacing(2)
        who = QLabel(c.get("author", "Anónimo"))
        who.setFont(theme.display_font(20, QFont.Weight.DemiBold))
        tc.addWidget(who)
        bits = [c.get("platform", ""), c.get("target_label", ""), friendly_date(c.get("published_at"))]
        meta = QLabel(" · ".join(b for b in bits if b))
        meta.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        meta.setWordWrap(True)
        tc.addWidget(meta)
        top.addLayout(tc, 1)
        kind_label, kind_tone = SOCIAL_KINDS.get(c.get("kind"), ("Otro", "muted"))
        top.addWidget(badge(kind_label, kind_tone, 10))
        st = c.get("status", "pendiente")
        st_label, st_tone = STATUS_LABELS.get(st, (st, "muted"))
        top.addWidget(badge(st_label, st_tone, 10))
        top.addWidget(icon_button("pencil", "Editar datos del comentario", theme.FAINT, 14, lambda: self._edit(c)))
        top.addWidget(icon_button("trash", "Eliminar comentario", theme.FAINT, 14, lambda: self._delete(c)))
        cl.addLayout(top)
        body = QLabel(c.get("body", ""))
        body.setWordWrap(True)
        body.setFont(theme.font(14))
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet(f"color:{theme.TEXT}; line-height:1.5;")
        cl.addWidget(body)
        host_l.addWidget(card)

        # respuesta
        rcard = QFrame()
        rcard.setProperty("role", "card")
        rl = QVBoxLayout(rcard)
        rl.setContentsMargins(18, 16, 18, 16)
        rl.setSpacing(10)
        rh = QHBoxLayout()
        rh.addWidget(eyebrow("Tu respuesta"))
        rh.addStretch(1)
        if c.get("replied_at") and (c.get("reply_body") or "").strip():
            when = QLabel(f"Guardada {friendly_date(c.get('replied_at'))}")
            when.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
            rh.addWidget(when)
        rl.addLayout(rh)

        templates = QHBoxLayout()
        templates.setSpacing(6)
        tl = QLabel("Plantillas:")
        tl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        templates.addWidget(tl)
        for text, kind in (("Agradecer", "gracias"), ("Pedir detalle", "detalle"), ("Aclarar con fuente", "fuente"), ("Invitar al video", "video")):
            b = make_button(text, None, "chip", on_click=lambda _=False, k=kind: self._insert_template(k))
            b.setStyleSheet(f"QPushButton {{ padding:3px 9px; font-size:10.5px; color:{theme.MUTED}; border:1px solid {theme.BORDER};"
                            f"border-radius:11px; background:transparent; font-weight:600; }} QPushButton:hover {{ color:{theme.TEXT}; border-color:#3D4E61; }}")
            templates.addWidget(b)
        templates.addStretch(1)
        rl.addLayout(templates)

        self.reply_edit = QPlainTextEdit()
        self.reply_edit.setPlaceholderText("Escribe aquí la respuesta pública para esta persona…")
        self.reply_edit.setMinimumHeight(150)
        self.reply_edit.setFont(theme.font(13))
        self.reply_edit.setPlainText(c.get("reply_body") or "")
        self.reply_edit.textChanged.connect(self._mark_dirty)
        rl.addWidget(self.reply_edit)
        self._dirty = False

        foot = QHBoxLayout()
        foot.setSpacing(8)
        copy_btn = make_button("Copiar respuesta", "copy", "ghost", color=theme.MUTED, icon_size=14, on_click=self._copy_reply)
        foot.addWidget(copy_btn)
        if c.get("status") == "archivado":
            foot.addWidget(make_button("Reabrir", "refresh", "ghost", color=theme.AMBER_BRIGHT, icon_size=14, on_click=lambda: self._set_status(c, "pendiente")))
        else:
            foot.addWidget(make_button("Archivar", "archive", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self._set_status(c, "archivado")))
        foot.addStretch(1)
        draft_btn = make_button("Guardar borrador", "save", "outline", color=theme.MUTED, icon_size=14, on_click=lambda: self._save_draft(False, c["id"]))
        foot.addWidget(draft_btn)
        save_btn = make_button("Guardar y marcar respondido", "send", "primary", color="#1A1206", icon_size=14, on_click=lambda: self._save_and_respond(c["id"]))
        foot.addWidget(save_btn)
        rl.addLayout(foot)
        if c.get("status") == "respondido":
            note = QLabel("✓ Respuesta registrada como enviada. Si cambias el texto, vuelve a guardar para actualizarla.")
            note.setWordWrap(True)
            note.setStyleSheet(f"color:{theme.GREEN}; font-size:11.5px;")
            rl.addWidget(note)
        host_l.addWidget(rcard)

        tip = QLabel("La respuesta se guarda en SQLite y se incluye en exports/opencode_inbox.md. System no publica en YouTube ni TikTok: copia la respuesta y publícala en la plataforma.")
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        host_l.addWidget(tip)
        host_l.addStretch(1)

    def _mark_dirty(self) -> None:
        self._dirty = True

    def _insert_template(self, kind: str) -> None:
        if not hasattr(self, "reply_edit"):
            return
        name = "hola"
        c = next((x for x in self._all if x["id"] == self._current_id), None)
        if c:
            first = (c.get("author") or "").split()[0]
            name = first or name
        templates = {
            "gracias": f"¡Gracias por verlo y por tu comentario, {name}! Nos alegra mucho que te haya resultado útil.",
            "detalle": f"Gracias por la pregunta, {name}. ¿Podrías contarnos un poco más sobre qué parte quieres que ampliemos?",
            "fuente": f"Gracias por la observación, {name}. Lo revisamos con la fuente original y te confirmamos el dato exacto en cuanto lo tengamos verificado.",
            "video": f"¡Gracias, {name}! Puedes ver el documental completo en el canal de MERIDIANO; ahí desarrollamos esta idea con fuentes y capítulos.",
        }
        addition = templates.get(kind, "")
        current = self.reply_edit.toPlainText().strip()
        self.reply_edit.setPlainText(addition if not current else current + "\n\n" + addition)

    def _copy_reply(self) -> None:
        from PyQt6.QtGui import QGuiApplication
        text = self.reply_edit.toPlainText().strip() if hasattr(self, "reply_edit") else ""
        if not text:
            Toast.show(self, "Escribe una respuesta primero.", "info")
            return
        QGuiApplication.clipboard().setText(text)
        Toast.show(self, "Respuesta copiada al portapapeles")

    def _save_draft(self, silent: bool = False, cid: str | None = None) -> None:
        cid = cid or self._current_id
        if not cid or not hasattr(self, "reply_edit"):
            return
        text = self.reply_edit.toPlainText().strip()
        self.service.update_social(cid, reply_body=text)
        self._dirty = False
        self._all = self.store.list_social_comments(self.pid)
        self._rebuild_list()
        if not silent:
            Toast.show(self, "Borrador guardado")

    def _save_and_respond(self, cid: str) -> None:
        text = self.reply_edit.toPlainText().strip()
        if not text:
            Toast.show(self, "Escribe la respuesta antes de marcarla como respondida.", "info")
            self.reply_edit.setFocus()
            return
        c = next((x for x in self._all if x["id"] == cid), None)
        if not c:
            return
        self.service.update_social(cid, reply_body=text, status="respondido", replied_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        self._dirty = False
        Toast.show(self, "Respuesta guardada · comentario marcado como respondido")
        self.refresh(keep_id=cid)

    def _set_status(self, c: dict, status: str) -> None:
        if hasattr(self, "reply_edit"):
            self.service.update_social(c["id"], reply_body=self.reply_edit.toPlainText().strip())
        self.service.update_social(c["id"], status=status)
        if status == "pendiente":
            self.service.update_social(c["id"], replied_at=None)
        Toast.show(self, "Comentario archivado" if status == "archivado" else "Comentario reabierto")
        self._tab_index = 0 if status == "pendiente" else self._tab_index
        self.refresh(keep_id=c["id"] if status != "archivado" else None)

    # ------------------------------------------------------------------- CRUD
    def _form(self, c: dict | None = None) -> dict | None:
        x = c or {}
        fields = [
            {"key": "platform", "label": "Plataforma", "type": "combo", "value": x.get("platform", "YouTube"),
             "options": ["YouTube", "TikTok", "Instagram", "Facebook", "X / Twitter", "Reddit", "Otro"]},
            {"key": "author", "label": "Autor del comentario", "type": "text", "value": x.get("author", ""), "placeholder": "Nombre o usuario"},
            {"key": "kind", "label": "Tipo de comentario", "type": "combo", "value": x.get("kind", "pregunta"),
             "options": [("Pregunta", "pregunta"), ("Corrección", "correccion"), ("Sugerencia", "sugerencia"), ("Elogio", "elogio"), ("Spam", "spam"), ("Otro", "otro")]},
            {"key": "target_label", "label": "Pieza o video", "type": "text", "value": x.get("target_label", ""), "placeholder": "EP01 · El viaje del silicio"},
            {"key": "published_at", "label": "Fecha del comentario (texto libre)", "type": "text", "value": x.get("published_at", datetime.now().astimezone().isoformat(timespec="seconds"))},
            {"key": "body", "label": "Comentario", "type": "textarea", "height": 100, "value": x.get("body", "")},
            {"key": "status", "label": "Estado", "type": "combo", "value": x.get("status", "pendiente"),
             "options": [("Pendiente", "pendiente"), ("Respondido", "respondido"), ("Archivado", "archivado")]},
        ]
        return form_dialog(self, "Editar comentario" if c else "Añadir comentario de la audiencia",
                           "Se guarda en SQLite. Puedes responderlo después desde esta misma sección.", fields,
                           "Guardar comentario", 620, 660)

    def _add(self) -> None:
        values = self._form()
        if values:
            if not values.get("author") or not values.get("body"):
                Toast.show(self, "Autor y comentario son obligatorios.", "error")
                return
            c = self.service.add_social(self.pid, **values)
            Toast.show(self, "Comentario añadido a la bandeja")
            self.refresh(keep_id=c["id"])

    def _edit(self, c: dict) -> None:
        values = self._form(c)
        if values:
            self.service.update_social(c["id"], **values)
            Toast.show(self, "Comentario actualizado")
            self.refresh(keep_id=c["id"])

    def _delete(self, c: dict) -> None:
        if confirm(self, "Eliminar comentario", f"Se eliminará el comentario de {c.get('author', '')} y su respuesta guardada. No afecta a la plataforma real.",
                   "Eliminar", danger=True):
            self.service.delete_social(c["id"])
            self._current_id = ""
            Toast.show(self, "Comentario eliminado")
            self.refresh()

    def stop(self) -> None:
        pass