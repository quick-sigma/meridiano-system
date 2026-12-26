"""Sección Marketing: cuentas, redes/publicaciones, estrategia e informes."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import theme
from ..comments_panel import CommentsPanel
from ..db import new_id, now_iso
from ..dialogs import confirm, form_dialog
from ..ingest import fmt_duration, read_json, read_text
from ..widgets import (
    ClickableFrame, ElidedLabel, EmptyState, MarkdownView, Toast, badge, clear_layout,
    eyebrow, friendly_date, hline, icon_button, icon, label, make_button, make_search,
)
from .doc_editor import DocEditor
from .scorecard import ScorecardTab
from .tabbar import TabBar


REPORT_KINDS = {
    "evaluacion": ("Evaluación", "green"),
    "informe_ia": ("Informe IA", "purple"),
    "analisis": ("Análisis", "blue"),
    "acta": ("Acta", "muted"),
    "otro": ("Otro", "muted"),
}

ACCOUNT_TONES = {"YouTube": "red", "TikTok": "blue", "Instagram": "purple", "Reddit": "amber",
                 "X": "muted", "Facebook": "blue", "LinkedIn": "blue", "Pinterest": "red"}


# ============================================================================
# CUENTAS CONECTADAS
# ============================================================================
class AccountsTab(QWidget):
    def __init__(self, service, project: dict, on_changed=None, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.on_changed = on_changed
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        host = QWidget()
        scroll.setWidget(host)
        self.v = QVBoxLayout(host)
        self.v.setContentsMargins(0, 4, 8, 16)
        self.v.setSpacing(14)
        head = QHBoxLayout()
        hc = QVBoxLayout()
        hc.setSpacing(2)
        t = QLabel("Cuentas conectadas")
        t.setFont(theme.display_font(23, QFont.Weight.DemiBold))
        hc.addWidget(t)
        s = QLabel("Canales donde vive MERIDIANO. Las cuentas son del canal y se comparten entre todos los proyectos; se guardan en SQLite.")
        s.setWordWrap(True)
        s.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        hc.addWidget(s)
        head.addLayout(hc, 1)
        head.addWidget(make_button("Añadir cuenta", "plus", "primary", color="#1A1206", on_click=self._add))
        self.v.addLayout(head)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)
        self.v.addLayout(self.grid)
        self.v.addStretch(1)

    def refresh(self) -> None:
        clear_layout(self.grid)
        accounts = self.store.list_accounts()
        if not accounts:
            empty = EmptyState("at", "Sin cuentas conectadas",
                               "Añade YouTube, TikTok u otra plataforma para llevar el control de publicación.",
                               "Añadir cuenta", "plus", self)
            empty.actionClicked.connect(self._add)
            self.grid.addWidget(empty, 0, 0)
            return
        for i, acc in enumerate(accounts):
            self.grid.addWidget(self._card(acc), i // 2, i % 2)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)

    def _card(self, acc: dict) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 14, 14)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(7)
        tone = ACCOUNT_TONES.get(acc.get("platform", ""), "muted")
        top.addWidget(badge(acc.get("platform", "Plataforma").upper(), tone, 10))
        status = acc.get("status", "Conectada")
        st_tone = "green" if "conect" in status.lower() else ("amber" if "dispon" in status.lower() or "pend" in status.lower() else "muted")
        top.addWidget(badge(status, st_tone, 10))
        top.addStretch(1)
        top.addWidget(icon_button("pencil", "Editar cuenta", theme.FAINT, 14, lambda: self._edit(acc)))
        top.addWidget(icon_button("trash", "Eliminar cuenta", theme.FAINT, 14, lambda: self._delete(acc)))
        lay.addLayout(top)
        name = QLabel(acc.get("display_name") or acc.get("platform", ""))
        name.setFont(theme.display_font(21, QFont.Weight.DemiBold))
        lay.addWidget(name)
        handle_row = QHBoxLayout()
        handle_row.setSpacing(8)
        handle = QLabel(acc.get("handle") or "—")
        handle.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        handle.setStyleSheet(f"color:{theme.AMBER_BRIGHT};")
        handle_row.addWidget(handle)
        if acc.get("followers"):
            sep = QLabel("·")
            sep.setStyleSheet(f"color:{theme.FAINT};")
            handle_row.addWidget(sep)
            fl = QLabel(acc["followers"])
            fl.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
            handle_row.addWidget(fl)
        handle_row.addStretch(1)
        lay.addLayout(handle_row)
        if acc.get("notes"):
            notes = QLabel(acc["notes"])
            notes.setWordWrap(True)
            notes.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
            lay.addWidget(notes)
        if acc.get("url"):
            url = ElidedLabel(acc["url"])
            url.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
            lay.addWidget(url)
        foot = QHBoxLayout()
        foot.addStretch(1)
        if acc.get("url"):
            btn = make_button("Abrir perfil", "external", "ghost", color=theme.MUTED, icon_size=13,
                              on_click=lambda: __import__("PyQt6.QtGui", fromlist=["QDesktopServices"]).QDesktopServices.openUrl(__import__("PyQt6.QtCore", fromlist=["QUrl"]).QUrl(acc["url"])))
            btn.setStyleSheet("QPushButton { padding:5px 8px; font-size:11px; }")
            foot.addWidget(btn)
        lay.addLayout(foot)
        return card

    def _form(self, acc: dict | None = None) -> dict | None:
        a = acc or {}
        fields = [
            {"key": "platform", "label": "Plataforma", "type": "combo", "value": a.get("platform", "YouTube"),
             "options": ["YouTube", "TikTok", "Instagram", "Reddit", "X / Twitter", "Facebook", "LinkedIn", "Pinterest", "Newsletter", "Otra"]},
            {"key": "display_name", "label": "Nombre visible", "type": "text", "value": a.get("display_name", ""), "placeholder": "MERIDIANO"},
            {"key": "handle", "label": "Handle / usuario", "type": "text", "value": a.get("handle", ""), "placeholder": "@MeridianoDocumentales"},
            {"key": "url", "label": "URL del perfil", "type": "text", "value": a.get("url", ""), "placeholder": "https://…"},
            {"key": "status", "label": "Estado", "type": "combo", "value": a.get("status", "Conectada"),
             "options": ["Conectada", "Disponible", "Pendiente", "Desconectada"]},
            {"key": "followers", "label": "Métrica / seguidores", "type": "text", "value": a.get("followers", ""), "placeholder": "29 suscriptores"},
            {"key": "notes", "label": "Notas", "type": "textarea", "height": 82, "value": a.get("notes", ""), "placeholder": "Rol de la cuenta, reglas, observaciones…"},
        ]
        return form_dialog(self, "Editar cuenta" if acc else "Añadir cuenta",
                           "Disponible en todos los proyectos del canal.", fields, "Guardar cuenta", 560)

    def _add(self) -> None:
        values = self._form()
        if values:
            if not values.get("display_name"):
                values["display_name"] = values.get("platform", "Cuenta")
            self.service.save_account({**values, "sort_order": len(self.store.list_accounts())})
            self.refresh()
            if self.on_changed:
                self.on_changed()
            Toast.show(self, "Cuenta añadida y guardada en SQLite")

    def _edit(self, acc: dict) -> None:
        values = self._form(acc)
        if values:
            self.service.save_account({**acc, **values})
            self.refresh()
            Toast.show(self, "Cuenta actualizada")

    def _delete(self, acc: dict) -> None:
        if confirm(self, "Eliminar cuenta", f"Se eliminará «{acc.get('display_name', '')}» ({acc.get('platform', '')}) de las cuentas conectadas. No afecta a la plataforma real.",
                   "Eliminar", danger=True):
            self.service.delete_account(acc["id"])
            self.refresh()
            if self.on_changed:
                self.on_changed()
            Toast.show(self, "Cuenta eliminada")


# ============================================================================
# REDES SOCIALES / PUBLICACIONES
# ============================================================================
def extract_publication_links(service, project: dict) -> list[dict]:
    """Deriva enlaces publicados/programados de los documentos del episodio."""
    root = service.root
    ep_dir = root / project.get("dir_rel", "")
    texts = []
    for p in [ep_dir / "README.md", ep_dir / "UPLOAD_PENDING.md", ep_dir / "shorts" / "YOUTUBE_SHORTS.md",
              ep_dir / "export" / "YOUTUBE_DESCRIPCION.md"]:
        if p.is_file():
            texts.append(read_text(p))
    info = service.campaign_info(project)
    if info.get("campaign_doc"):
        texts.append(read_text(root / info["campaign_doc"]))
    blob = "\n".join(texts)
    main_url = project.get("youtube_url") or ""
    links: list[dict] = []
    seen = set()
    if main_url:
        links.append({
            "id": "ln_main", "platform": "YouTube", "kind": "Video largo",
            "title": f"{project.get('title', '')} — documental completo", "url": main_url,
            "status": project.get("status", ""), "date": "",
        })
        seen.add(main_url.rstrip("/"))
    yt_shorts = re.findall(r"https?://(?:www\.)?youtube\.com/shorts/[\w-]+", blob)
    yt_shorts += re.findall(r"https?://youtu\.be/[\w-]+", blob)
    n = 0
    for u in yt_shorts:
        u = u.rstrip(".,;)")
        if u.rstrip("/") in seen or u == main_url:
            continue
        seen.add(u.rstrip("/"))
        n += 1
        links.append({"id": f"ln_yt{n}", "platform": "YouTube", "kind": "Short",
                      "title": f"Short {n:02d} · YouTube", "url": u,
                      "status": "Publicado" if project.get("status") == "Publicado" else (project.get("status") or "Publicado"),
                      "date": ""})
    tts = re.findall(r"https?://(?:www\.)?tiktok\.com/@[\w.]+/video/\d+", blob)
    n = 0
    for u in tts:
        u = u.rstrip(".,;)")
        if u in seen:
            continue
        seen.add(u)
        n += 1
        links.append({"id": f"ln_tk{n}", "platform": "TikTok", "kind": "Short vertical",
                      "title": f"Short {n:02d} · TikTok", "url": u, "status": "Publicado", "date": ""})
    return links


class SocialTab(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._links: list[dict] = []
        self._build()
        self.refresh()

    def _key(self) -> str:
        return f"links:{self.pid}"

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        host = QWidget()
        scroll.setWidget(host)
        self.v = QVBoxLayout(host)
        self.v.setContentsMargins(0, 4, 8, 16)
        self.v.setSpacing(14)
        head = QHBoxLayout()
        hc = QVBoxLayout()
        hc.setSpacing(2)
        t = QLabel("Redes sociales y publicaciones")
        t.setFont(theme.display_font(23, QFont.Weight.DemiBold))
        hc.addWidget(t)
        s = QLabel("Piezas publicadas o programadas de este episodio en cada red. Los enlaces se detectan de la campaña y son editables a mano.")
        s.setWordWrap(True)
        s.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        hc.addWidget(s)
        head.addLayout(hc, 1)
        head.addWidget(make_button("Añadir publicación", "plus", "primary", color="#1A1206", on_click=self._add))
        self.v.addLayout(head)
        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(9)
        self.v.addLayout(self.list_lay)
        self.v.addStretch(1)

    def refresh(self) -> None:
        raw = self.store.kv_get(self._key(), None)
        if raw is None:
            raw = extract_publication_links(self.service, self.project)
            self.store.kv_set(self._key(), raw)
        self._links = raw or []
        clear_layout(self.list_lay)
        if not self._links:
            empty = EmptyState("share", "Sin publicaciones registradas",
                               "Añade el enlace del video largo, Shorts o publicaciones en redes para tenerlos a mano.",
                               "Añadir publicación", "plus", self)
            empty.actionClicked.connect(self._add)
            self.list_lay.addWidget(empty)
            return
        # agrupar por plataforma
        platforms: list[str] = []
        for ln in self._links:
            if ln.get("platform") not in platforms:
                platforms.append(ln.get("platform"))
        for plat in platforms:
            ph = QHBoxLayout()
            ph.setSpacing(8)
            from ..widgets import pixmap
            ic = QLabel()
            ic.setPixmap(pixmap("globe", theme.AMBER, 15))
            ph.addWidget(ic)
            pl = QLabel(plat or "Otras")
            pl.setFont(theme.font(12.5, QFont.Weight.Bold))
            pl.setStyleSheet(f"color:{theme.TEXT};")
            ph.addWidget(pl)
            cnt = len([x for x in self._links if x.get("platform") == plat])
            ph.addWidget(badge(str(cnt), "dark", 9, "1px 6px"))
            ph.addStretch(1)
            self.list_lay.addLayout(ph)
            for ln in [x for x in self._links if x.get("platform") == plat]:
                self.list_lay.addWidget(self._link_row(ln))
            self.list_lay.addSpacing(4)

    def _link_row(self, ln: dict) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card-soft")
        h = QHBoxLayout(card)
        h.setContentsMargins(14, 10, 10, 10)
        h.setSpacing(10)
        kc = QVBoxLayout()
        kc.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(badge(ln.get("kind", "Publicación").upper(), {"Video largo": "amber", "Short": "blue", "Short vertical": "purple"}.get(ln.get("kind"), "muted"), 9))
        status = ln.get("status", "")
        from ..widgets import status_tone
        top.addWidget(badge(status or "—", status_tone(status), 9))
        if ln.get("date"):
            dt = QLabel(ln["date"])
            dt.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
            top.addWidget(dt)
        top.addStretch(1)
        kc.addLayout(top)
        title = QLabel(ln.get("title") or "Publicación")
        title.setFont(theme.font(13, QFont.Weight.DemiBold))
        title.setWordWrap(True)
        kc.addWidget(title)
        url = ElidedLabel(ln.get("url") or "")
        url.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        kc.addWidget(url)
        h.addLayout(kc, 1)
        for name, tip, cb in (
            ("copy", "Copiar enlace", lambda: self._copy(ln)),
            ("external", "Abrir publicación", lambda: self._open(ln)),
            ("pencil", "Editar publicación", lambda: self._edit(ln)),
            ("trash", "Eliminar publicación", lambda: self._delete(ln)),
        ):
            h.addWidget(icon_button(name, tip, theme.MUTED, 14, cb))
        return card

    def _copy(self, ln: dict) -> None:
        from PyQt6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(ln.get("url", ""))
        Toast.show(self, "Enlace copiado al portapapeles")

    def _open(self, ln: dict) -> None:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        if ln.get("url"):
            QDesktopServices.openUrl(QUrl(ln["url"]))

    def _form(self, ln: dict | None = None) -> dict | None:
        x = ln or {}
        fields = [
            {"key": "platform", "label": "Plataforma", "type": "combo", "value": x.get("platform", "YouTube"),
             "options": ["YouTube", "TikTok", "Instagram", "Facebook", "X / Twitter", "Reddit", "LinkedIn", "Pinterest", "Newsletter", "Otra"]},
            {"key": "kind", "label": "Tipo de pieza", "type": "combo", "value": x.get("kind", "Video largo"),
             "options": ["Video largo", "Short", "Short vertical", "Post", "Comunidad", "Artículo", "Newsletter", "Otro"]},
            {"key": "title", "label": "Título", "type": "text", "value": x.get("title", "")},
            {"key": "url", "label": "Enlace", "type": "text", "value": x.get("url", ""), "placeholder": "https://…"},
            {"key": "status", "label": "Estado", "type": "combo", "value": x.get("status", "Publicado"),
             "options": ["Publicado", "Programado", "En revisión", "Borrador", "Listo para publicar", "Archivado"]},
            {"key": "date", "label": "Fecha (texto libre)", "type": "text", "value": x.get("date", ""), "placeholder": "23-dic-2026 · 20:00"},
        ]
        return form_dialog(self, "Editar publicación" if ln else "Añadir publicación",
                           "Se guarda en SQLite para este episodio.", fields, "Guardar publicación", 560)

    def _persist(self) -> None:
        self.store.kv_set(self._key(), self._links)

    def _add(self) -> None:
        values = self._form()
        if values:
            values["id"] = new_id("ln_")
            self._links.insert(0, values)
            self._persist()
            self.refresh()
            Toast.show(self, "Publicación añadida")

    def _edit(self, ln: dict) -> None:
        values = self._form(ln)
        if values:
            ln.update(values)
            self._persist()
            self.refresh()
            Toast.show(self, "Publicación actualizada")

    def _delete(self, ln: dict) -> None:
        if confirm(self, "Eliminar publicación", f"Se quitará «{ln.get('title', '')}» de la lista del episodio. No afecta a la plataforma real.",
                   "Eliminar", danger=True):
            self._links = [x for x in self._links if x.get("id") != ln.get("id")]
            self._persist()
            self.refresh()
            Toast.show(self, "Publicación eliminada")


# ============================================================================
# ESTRATEGIA DE CONTENIDO
# ============================================================================
class StrategyTab(QWidget):
    docSelected = pyqtSignal(str, str)

    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._docs: list[dict] = []
        self._current: str = ""
        self._editor: DocEditor | None = None
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(12)
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(268)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 10, 12)
        pl.setSpacing(8)
        h = QHBoxLayout()
        h.addWidget(eyebrow("Documentos"))
        h.addStretch(1)
        add = icon_button("plus", "Nuevo documento de estrategia", theme.AMBER_BRIGHT, 15, self._new_doc)
        h.addWidget(add)
        pl.addLayout(h)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(4)
        self.scroll.setWidget(self.host)
        pl.addWidget(self.scroll, 1)
        hint = QLabel("Los documentos se leen de Marketing/ y se editan a mano. Cada guardado versiona el contenido anterior en Git.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        pl.addWidget(hint)
        root.addWidget(pane)
        self.right = QVBoxLayout()
        self.right.setContentsMargins(0, 0, 0, 0)
        self.right.setSpacing(0)
        root.addLayout(self.right, 1)

    def refresh(self) -> None:
        self._docs = self.service.find_marketing_docs(self.project)
        self._rebuild_list()
        if self._docs:
            target = self._current if any(d["rel_path"] == self._current for d in self._docs) else self._docs[0]["rel_path"]
            self._open(target)
        else:
            self._current = ""
            self._show_empty()

    def _rebuild_list(self) -> None:
        clear_layout(self.list_lay)
        groups: list[str] = []
        for d in self._docs:
            if d.get("group") not in groups:
                groups.append(d.get("group"))
        if not self._docs:
            e = QLabel("Sin documentos de estrategia todavía.")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:26px 8px;")
            self.list_lay.addWidget(e)
        for g in groups:
            gl = QLabel(g.upper())
            gl.setFont(theme.eyebrow_font(9))
            gl.setStyleSheet(f"color:{theme.FAINT}; padding:8px 4px 2px 4px;")
            self.list_lay.addWidget(gl)
            for d in [x for x in self._docs if x.get("group") == g]:
                row = ClickableFrame(role="selectable")
                rl = QVBoxLayout(row)
                rl.setContentsMargins(10, 8, 10, 8)
                rl.setSpacing(2)
                t = QLabel(d.get("label", "Documento"))
                t.setFont(theme.font(12.5, QFont.Weight.DemiBold))
                t.setWordWrap(True)
                rl.addWidget(t)
                fn = QLabel(Path(d["rel_path"]).name)
                fn.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
                rl.addWidget(fn)
                row.set_selected(d["rel_path"] == self._current)
                row.clicked.connect(lambda rel=d["rel_path"]: self._open(rel))
                self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)

    def _show_empty(self) -> None:
        self.docSelected.emit("doc", "marketing:strategy")
        while self.right.count():
            it = self.right.takeAt(0)
            w = it.widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        empty = EmptyState("target", "Sin estrategia escrita todavía",
                           "Crea un documento de estrategia para este episodio o añade Marketing/ESTRATEGIA_MARKETING_COSTO_0.md.",
                           "Nuevo documento", "plus", self)
        empty.actionClicked.connect(self._new_doc)
        self.right.addWidget(empty)

    def _open(self, rel_path: str) -> None:
        self._current = rel_path
        self._rebuild_list()
        while self.right.count():
            it = self.right.takeAt(0)
            w = it.widget()
            if w:
                w.setParent(None)
                w.deleteLater()
                if hasattr(w, "stop"):
                    pass
        self._editor = DocEditor(self.service, self.service.root, rel_path, project_id=self.pid,
                                 missing_text="# Estrategia de contenido\n\nDocumento nuevo. Pulsa Editar para escribir la estrategia.",
                                 on_saved=lambda _p: None)
        self.right.addWidget(self._editor)
        doc = next((d for d in self._docs if d["rel_path"] == rel_path), None)
        self.docSelected.emit("doc", rel_path)

    def _new_doc(self) -> None:
        ep = self.project.get("episode", self.pid)
        fields = [
            {"key": "name", "label": "Nombre del documento", "type": "text", "value": f"Estrategia {ep}", "placeholder": "Estrategia EP05"},
            {"key": "content", "label": "Contenido inicial (Markdown)", "type": "textarea", "height": 200,
             "value": f"# Estrategia de contenido — {ep}\n\n## Objetivo\n\n## Público\n\n## Canales y piezas\n\n## Calendario\n\n## Medición\n"},
        ]
        values = form_dialog(self, "Nuevo documento de estrategia", "Se crea en Marketing/ y se versiona en Git al editarlo.", fields, "Crear documento", 620, 520)
        if not values:
            return
        name = values.get("name", "Estrategia").strip() or "Estrategia"
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "estrategia"
        rel = f"Marketing/ESTRATEGIA_{slug.upper()}.md"
        path = self.service.root / rel
        if path.exists():
            Toast.show(self, "Ya existe un documento con ese nombre.", "error")
            return
        try:
            self.service.save_text_file(rel, values.get("content", ""), self.pid, "Nuevo documento de estrategia")
        except Exception as exc:
            Toast.show(self, f"No se pudo crear: {exc}", "error", 4200)
            return
        self._current = rel
        Toast.show(self, "Documento creado · edítalo y guarda para versionarlo")
        self.refresh()

    @property
    def current_doc(self) -> tuple[str, str]:
        doc = next((d for d in self._docs if d["rel_path"] == self._current), None)
        return (self._current, doc.get("label", "") if doc else "")


# ============================================================================
# EVALUACIONES E INFORMES IA
# ============================================================================
class ReportsTab(QWidget):
    reportSelected = pyqtSignal(str, str)
    reportsChanged = pyqtSignal()

    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._reports: list[dict] = []
        self._current: dict | None = None
        self._build()
        self._ensure_baseline()
        self.refresh()

    def _ensure_baseline(self) -> None:
        flag = f"baseline_report:{self.pid}"
        if self.store.kv_has(flag):
            return
        info = self.service.campaign_info(self.project)
        base = info.get("baseline")
        if not base:
            return
        if base and not self.store.list_reports(self.pid):
            body_lines = ["# Línea base de campaña", ""]
            def walk(d: dict, depth: int = 0):
                for k, v in d.items():
                    if isinstance(v, dict):
                        body_lines.append("" if depth == 0 else "")
                        body_lines.append(f"## {str(k).replace('_', ' ').capitalize()}" if depth == 0 else f"### {str(k).replace('_', ' ').capitalize()}")
                        walk(v, depth + 1)
                    elif isinstance(v, list) and v and isinstance(v[0], (str, int, float)):
                        body_lines.append(f"- **{k}:** " + ", ".join(str(x) for x in v))
                    elif not isinstance(v, (dict, list)):
                        body_lines.append(f"- **{k.replace('_', ' ')}:** {v}")
            walk(base)
            summary_parts = []
            for key in ("ep01", "video", "youtube_ep01"):
                if isinstance(base.get(key), dict):
                    for mk in ("vistas", "impresiones", "ctr_pct"):
                        if mk in base[key]:
                            summary_parts.append(f"{mk.replace('_', ' ')}: {base[key][mk]}")
            summary = "Instantánea inicial leída de " + info.get("baseline_file", "baseline.json") + (". " + " · ".join(summary_parts) if summary_parts else "")
            self.store.save_report({
                "project_id": self.pid, "title": f"Línea base de campaña · {self.project.get('episode', '')}",
                "kind": "evaluacion", "report_date": str(base.get("capturado_en", ""))[:10],
                "summary": summary[:360], "body": "\n".join(body_lines)[:12000],
            })
        self.store.kv_set(flag, now_iso())

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(12)
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(310)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 10, 12)
        pl.setSpacing(8)
        h = QHBoxLayout()
        h.addWidget(eyebrow("Informes y evaluaciones"))
        h.addStretch(1)
        pl.addLayout(h)
        add = make_button("Nuevo informe", "plus", "primary", color="#1A1206", on_click=self._add)
        add.setStyleSheet("QPushButton { padding:6px 10px; font-size:11.5px; }")
        pl.addWidget(add)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(4)
        self.scroll.setWidget(self.host)
        pl.addWidget(self.scroll, 1)
        root.addWidget(pane)
        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        root.addWidget(self.detail_host, 1)

    def refresh(self, keep_id: str | None = None) -> None:
        self._reports = self.store.list_reports(self.pid)
        self._rebuild_list()
        rid = keep_id or (self._current["id"] if self._current else (self._reports[0]["id"] if self._reports else ""))
        report = next((r for r in self._reports if r["id"] == rid), None)
        if report:
            self._select(report)
        else:
            self._current = None
            self._show_empty()

    def _rebuild_list(self) -> None:
        clear_layout(self.list_lay)
        if not self._reports:
            e = QLabel("Aún no hay evaluaciones ni informes IA para este episodio.")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:26px 8px;")
            self.list_lay.addWidget(e)
        for r in self._reports:
            row = ClickableFrame(role="selectable")
            rl = QVBoxLayout(row)
            rl.setContentsMargins(10, 9, 10, 9)
            rl.setSpacing(4)
            top = QHBoxLayout()
            top.setSpacing(6)
            kind, tone = REPORT_KINDS.get(r.get("kind"), ("Informe", "muted"))
            top.addWidget(badge(kind.upper(), tone, 9, "3px 7px"))
            if r.get("report_date"):
                d = QLabel(r["report_date"])
                d.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
                top.addWidget(d)
            top.addStretch(1)
            rl.addLayout(top)
            t = QLabel(r.get("title", "Sin título"))
            t.setFont(theme.font(12.5, QFont.Weight.DemiBold))
            t.setWordWrap(True)
            rl.addWidget(t)
            if r.get("summary"):
                s = ElidedLabel(r["summary"], Qt.TextElideMode.ElideRight)
                s.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
                rl.addWidget(s)
            row.set_selected(bool(self._current and r["id"] == self._current["id"]))
            row.clicked.connect(lambda rr=r: self._select(rr))
            self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)

    def _show_empty(self) -> None:
        self.reportSelected.emit("section", "marketing:reports")
        clear_layout(self.detail_lay)
        empty = EmptyState("chart", "Evaluaciones e informes pedidos a la IA",
                           "Guarda aquí los análisis, evaluaciones de campaña y respuestas de IA. Puedes escribir Markdown y exportarlo como .md.",
                           "Nuevo informe", "plus", self)
        empty.actionClicked.connect(self._add)
        self.detail_lay.addWidget(empty, 1)

    def _select(self, report: dict) -> None:
        self._current = report
        self._rebuild_list()
        self.reportSelected.emit("report", report["id"])
        clear_layout(self.detail_lay)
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

        top = QHBoxLayout()
        top.setSpacing(7)
        kind, tone = REPORT_KINDS.get(report.get("kind"), ("Informe", "muted"))
        top.addWidget(badge(kind.upper(), tone, 10))
        if report.get("report_date"):
            top.addWidget(badge(report["report_date"], "dark", 10))
        top.addStretch(1)
        host_l.addLayout(top)
        title = QLabel(report.get("title", "Sin título"))
        title.setFont(theme.display_font(24, QFont.Weight.DemiBold))
        title.setWordWrap(True)
        host_l.addWidget(title)
        actions = QHBoxLayout()
        actions.setSpacing(7)
        actions.addWidget(make_button("Editar informe", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14, on_click=lambda: self._edit(report)))
        actions.addWidget(make_button("Exportar .md", "download", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self._export(report)))
        actions.addWidget(make_button("Copiar Markdown", "copy", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self._copy(report)))
        actions.addWidget(make_button("Eliminar", "trash", "ghost", color=theme.RED, icon_size=14, on_click=lambda: self._delete(report)))
        actions.addStretch(1)
        host_l.addLayout(actions)
        if report.get("summary"):
            sc = QFrame()
            sc.setProperty("role", "notice")
            sl = QVBoxLayout(sc)
            sl.setContentsMargins(14, 11, 14, 11)
            sl.setSpacing(3)
            sk = QLabel("RESUMEN EJECUTIVO")
            sk.setFont(theme.eyebrow_font(9))
            sk.setStyleSheet(f"color:{theme.AMBER};")
            sv = QLabel(report["summary"])
            sv.setWordWrap(True)
            sv.setFont(theme.font(13))
            sv.setStyleSheet(f"color:{theme.TEXT};")
            sl.addWidget(sk); sl.addWidget(sv)
            host_l.addWidget(sc)
        card = QFrame()
        card.setProperty("role", "card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(8, 10, 6, 12)
        md = MarkdownView(padding=18)
        md.set_markdown(report.get("body") or "_Sin contenido._")
        md.setMinimumHeight(360)
        cl.addWidget(md)
        host_l.addWidget(card)
        host_l.addStretch(1)

    def _form(self, report: dict | None = None) -> dict | None:
        r = report or {}
        fields = [
            {"key": "title", "label": "Título", "type": "text", "value": r.get("title", ""), "placeholder": "Informe IA · primeras 24 h"},
            {"key": "kind", "label": "Tipo", "type": "combo", "value": r.get("kind", "informe_ia"),
             "options": [("Evaluación", "evaluacion"), ("Informe pedido a la IA", "informe_ia"), ("Análisis", "analisis"), ("Acta", "acta"), ("Otro", "otro")]},
            {"key": "report_date", "label": "Fecha", "type": "text", "value": r.get("report_date", datetime.now().strftime("%Y-%m-%d")), "placeholder": "2026-12-23"},
            {"key": "summary", "label": "Resumen ejecutivo", "type": "textarea", "height": 72, "value": r.get("summary", ""), "placeholder": "Dos o tres frases con la conclusión principal."},
            {"key": "body", "label": "Contenido (Markdown)", "type": "textarea", "height": 200, "value": r.get("body", ""), "placeholder": "# Informe\n\n…"},
        ]
        return form_dialog(self, "Editar informe" if report else "Nuevo informe",
                           "Se guarda en SQLite y se exporta a la bandeja de OpenCode. Acepta Markdown.", fields,
                           "Guardar informe", 660, 660)

    def _add(self) -> None:
        values = self._form()
        if values:
            if not values.get("title"):
                Toast.show(self, "El título es obligatorio.", "error")
                return
            rep = self.service.save_report({"project_id": self.pid, **values})
            Toast.show(self, "Informe guardado")
            self.reportsChanged.emit()
            self.refresh(keep_id=rep["id"])

    def _edit(self, report: dict) -> None:
        values = self._form(report)
        if values:
            self.service.save_report({**report, **values})
            Toast.show(self, "Informe actualizado")
            self.reportsChanged.emit()
            self.refresh(keep_id=report["id"])

    def _delete(self, report: dict) -> None:
        if confirm(self, "Eliminar informe", f"Se eliminará «{report.get('title', '')}» de SQLite y de la bandeja de OpenCode.",
                   "Eliminar", danger=True):
            self.service.delete_report(report["id"])
            self._current = None
            self.reportsChanged.emit()
            self.refresh()
            Toast.show(self, "Informe eliminado")

    def _export(self, report: dict) -> None:
        default = re.sub(r"[^A-Za-z0-9._-]+", "_", report.get("title", "informe"))[:60] + ".md"
        path, _ = QFileDialog.getSaveFileName(self, "Exportar informe", str(Path.home() / default), "Markdown (*.md)")
        if not path:
            return
        text = f"# {report.get('title', '')}\n\n**Tipo:** {REPORT_KINDS.get(report.get('kind'), ('Informe',))[0]} · **Fecha:** {report.get('report_date', '')}\n\n> {report.get('summary', '')}\n\n{report.get('body', '')}\n"
        try:
            Path(path).write_text(text, encoding="utf-8")
            Toast.show(self, f"Informe exportado · {Path(path).name}")
        except Exception as exc:
            Toast.show(self, f"No se pudo exportar: {exc}", "error")

    def _copy(self, report: dict) -> None:
        from PyQt6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(report.get("body", ""))
        Toast.show(self, "Markdown copiado al portapapeles")


# ============================================================================
# SECCIÓN MARKETING
# ============================================================================
class MarketingSection(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._current = 0
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        n_accounts = len(self.store.list_accounts())
        n_reports = len(self.store.list_reports(self.pid))
        # El Scorecard va primero: es la lectura rápida de la campaña; los informes
        # Markdown completos siguen disponibles en la última pestaña.
        self.tabs = TabBar([
            "Scorecard",
            f"Cuentas conectadas · {n_accounts}",
            "Redes sociales",
            "Estrategia de contenido",
            f"Evaluaciones e informes IA · {n_reports}",
        ])
        root.addWidget(self.tabs)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        self.stack = QStackedWidget()
        self.scorecard = ScorecardTab(service, project, parent=self)
        self.accounts = AccountsTab(service, project, on_changed=self._accounts_changed, parent=self)
        self.social = SocialTab(service, project, parent=self)
        self.strategy = StrategyTab(service, project, parent=self)
        self.reports = ReportsTab(service, project, parent=self)
        self._tab_widgets = [self.scorecard, self.accounts, self.social, self.strategy, self.reports]
        for w in self._tab_widgets:
            self.stack.addWidget(w)
        body.addWidget(self.stack, 1)
        self.comments = CommentsPanel(service, self.pid, "marketing", target_type="section",
                                      target_id="marketing:scorecard", target_label="Scorecard de campaña")
        self.comments.setFixedWidth(286)
        body.addWidget(self.comments)
        root.addLayout(body, 1)
        self.tabs.currentChanged.connect(self._on_tab)
        self.strategy.docSelected.connect(self._on_strategy_doc)
        self.reports.reportSelected.connect(self._on_report)
        self.reports.reportsChanged.connect(self._reports_changed)
        self.scorecard.reportRequested.connect(self._open_report)
        self.scorecard.openReportsRequested.connect(self._open_reports_tab)
        self._on_tab(0)

    def _accounts_changed(self) -> None:
        self.tabs.set_label(1, f"Cuentas conectadas · {len(self.store.list_accounts())}")

    def _reports_changed(self) -> None:
        self.tabs.set_label(4, f"Evaluaciones e informes IA · {len(self.store.list_reports(self.pid))}")

    def _open_report(self, report_id: str) -> None:
        """Abre la pestaña de informes y selecciona el informe pedido por el Scorecard."""
        self.tabs.set_current(4)
        if report_id:
            try:
                self.reports.refresh(keep_id=report_id)
            except Exception:
                self.reports.refresh()

    def _open_reports_tab(self) -> None:
        self.tabs.set_current(4)

    def _on_strategy_doc(self, target_type: str, target_id: str) -> None:
        if target_type == "doc":
            _, label = self.strategy.current_doc
            self.comments.set_target("doc", target_id, f"Estrategia · {label or Path(target_id).name}")

    def _on_report(self, target_type: str, target_id: str) -> None:
        if target_type == "report":
            rep = next((r for r in self.store.list_reports(self.pid) if r["id"] == target_id), None)
            self.comments.set_target("report", target_id, f"Informe · {(rep or {}).get('title', '')[:42]}")
        else:
            self.comments.set_target("section", "marketing:reports", "Evaluaciones e informes IA")

    def _on_tab(self, index: int) -> None:
        self._current = index
        self.stack.setCurrentIndex(index)
        if index == 0:
            self.comments.set_target("section", "marketing:scorecard", "Scorecard de campaña")
        elif index == 1:
            self.comments.set_target("section", "marketing:accounts", "Cuentas conectadas")
        elif index == 2:
            self.comments.set_target("section", "marketing:social", "Redes sociales y publicaciones")
        elif index == 3:
            target, label = self.strategy.current_doc
            if target:
                self.comments.set_target("doc", target, f"Estrategia · {label or Path(target).name}")
            else:
                self.comments.set_target("section", "marketing:strategy", "Estrategia de contenido")
        elif index == 4:
            rep = self.reports._current
            if rep:
                self.comments.set_target("report", rep["id"], f"Informe · {rep.get('title', '')[:42]}")
            else:
                self.comments.set_target("section", "marketing:reports", "Evaluaciones e informes IA")

    def stop(self) -> None:
        for w in getattr(self, "_tab_widgets", []):
            if hasattr(w, "stop"):
                try:
                    w.stop()
                except Exception:
                    pass
