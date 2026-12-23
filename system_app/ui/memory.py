"""Nivel superior: Memoria del canal (recuerdos, identidad, mascota y tratado)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import theme
from ..dialogs import confirm, form_dialog
from ..ingest import read_text
from ..service import DEFAULT_MASCOT, parse_identity_from_docs
from ..widgets import (
    ClickableFrame, ElidedLabel, Toast, badge, clear_layout, eyebrow, friendly_date,
    hline, icon_button, icon, label, make_button, make_search, pixmap,
)
from .doc_editor import DocEditor
from .tabbar import TabBar


class ImageTile(QWidget):
    """Imagen recortada con esquinas redondeadas."""
    def __init__(self, image_path: Path | None, width: int, height: int, radius: int = 16,
                 fallback_icon: str = "image", parent=None):
        super().__init__(parent)
        self._path = image_path
        self._radius = radius
        self._fallback_icon = fallback_icon
        self.setFixedSize(width, height)

    def set_image(self, path: Path | None) -> None:
        self._path = path
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)
        p.setClipPath(path)
        p.fillRect(r, QColor("#121A22"))
        drawn = False
        if self._path and Path(self._path).is_file():
            pm = QPixmap(str(self._path))
            if not pm.isNull():
                scaled = pm.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
                sx = (scaled.width() - self.width()) // 2
                sy = (scaled.height() - self.height()) // 2
                p.drawPixmap(0, 0, scaled, sx, sy, self.width(), self.height())
                drawn = True
        if not drawn:
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.font(11))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Sin imagen")
        p.setClipping(False)
        p.setPen(QColor(255, 255, 255, 26))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)
        p.end()


class MemoryCard(QFrame):
    def __init__(self, page: "MemoryPage", memory: dict, parent=None):
        super().__init__(parent)
        self.page = page
        self.memory = memory
        pinned = bool(memory.get("pinned"))
        self.setObjectName("memoryCard")
        self.setStyleSheet(
            f"QFrame#memoryCard {{ background-color:{theme.PANEL}; border:1px solid {'rgba(244,166,58,0.42)' if pinned else theme.BORDER_SOFT};"
            f"border-radius:14px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 12, 13)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(7)
        cat_tone = "amber" if pinned else "muted"
        top.addWidget(badge(memory.get("category", "Dirección"), cat_tone, 10, "4px 9px"))
        if pinned:
            top.addWidget(badge("FIJADA", "amber", 9, "3px 7px"))
        top.addStretch(1)
        pin_btn = icon_button("pin", "Quitar de fijadas" if pinned else "Fijar arriba",
                              theme.AMBER if pinned else theme.FAINT, 15, self._toggle_pin)
        pin_btn.setStyleSheet("QPushButton { border:none; background:transparent; } QPushButton:hover { background:%s; }" % theme.PANEL_3)
        top.addWidget(pin_btn)
        edit_btn = icon_button("pencil", "Editar memoria", theme.FAINT, 14, self._edit)
        edit_btn.setStyleSheet("QPushButton { border:none; background:transparent; } QPushButton:hover { background:%s; }" % theme.PANEL_3)
        top.addWidget(edit_btn)
        del_btn = icon_button("trash", "Eliminar memoria", theme.FAINT, 14, self._delete)
        del_btn.setStyleSheet("QPushButton { border:none; background:transparent; } QPushButton:hover { background:%s; }" % theme.PANEL_3)
        top.addWidget(del_btn)
        lay.addLayout(top)
        title = QLabel(memory.get("title", "Sin título"))
        title.setFont(theme.display_font(20, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        title.setWordWrap(True)
        lay.addWidget(title)
        body = QLabel(memory.get("body", ""))
        body.setWordWrap(True)
        body.setFont(theme.font(13))
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet(f"color:#D6D0C7; line-height:1.5;")
        lay.addWidget(body)
        tags = [t.strip() for t in (memory.get("tags") or "").split(",") if t.strip()]
        if tags:
            tr = QHBoxLayout()
            tr.setSpacing(6)
            for t in tags[:5]:
                tl = QLabel(f"#{t}")
                tl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px; font-weight:600;")
                tr.addWidget(tl)
            tr.addStretch(1)
            lay.addLayout(tr)
        meta = QLabel(f"{memory.get('source', 'Director')} · actualizado {friendly_date(memory.get('updated_at'))}")
        meta.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        lay.addWidget(meta)

    def _toggle_pin(self) -> None:
        self.page.service.save_memory({**self.memory, "pinned": 0 if self.memory.get("pinned") else 1})
        self.page.refresh_memories()
        Toast.show(self, "Memoria fijada" if not self.memory.get("pinned") else "Memoria desfijada")

    def _edit(self) -> None:
        values = self.page._memory_form(self, self.memory)
        if values:
            self.page.service.save_memory({**self.memory, **values})
            self.page.refresh_memories()
            Toast.show(self, "Memoria actualizada")

    def _delete(self) -> None:
        if confirm(self, "Eliminar memoria", f"Se eliminará «{self.memory.get('title', '')}» de la base local y del archivo de memoria para OpenCode.",
                   "Eliminar", danger=True):
            self.page.service.delete_memory(self.memory["id"])
            self.page.refresh_memories()
            Toast.show(self, "Memoria eliminada")


class MemoryPage(QWidget):
    inboxRequested = pyqtSignal()

    def __init__(self, service, channel_root: Path, parent=None):
        super().__init__(parent)
        self.service = service
        self.channel_root = Path(channel_root)
        self._all_memories: list[dict] = []
        self._identity_fields: dict[str, QWidget] = {}
        self._mascot_fields: dict[str, QWidget] = {}
        self._build()
        self.refresh_all()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 24, 36, 18)
        root.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(14)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(eyebrow("Nivel superior · Memoria"))
        title = QLabel("Memoria del canal")
        title.setFont(theme.display_font(36, QFont.Weight.DemiBold))
        col.addWidget(title)
        sub = QLabel("Lo que me pides recordar, la identidad de MERIDIANO, Pedernal, el tratado editorial y las preferencias del director. "
                     "Cada campo es editable a mano y se exporta para OpenCode.")
        sub.setStyleSheet(f"color:{theme.MUTED}; font-size:13px;")
        sub.setWordWrap(True)
        col.addWidget(sub)
        head.addLayout(col, 1)
        self.export_btn = make_button("Exportar memoria", "download", "outline", color=theme.AMBER_BRIGHT, on_click=self._export)
        self.inbox_btn = make_button("Bandeja OpenCode", "inbox", "outline", color=theme.MUTED, on_click=self.inboxRequested.emit)
        head.addWidget(self.export_btn, 0, Qt.AlignmentFlag.AlignBottom)
        head.addWidget(self.inbox_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(head)

        self.tabs = TabBar(["Recuerdos", "Identidad del canal", "Pedernal", "Tratado del canal", "Preferencias de contenido"])
        self.tabs.currentChanged.connect(self._on_tab)
        root.addWidget(self.tabs)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stack.addWidget(self._build_memories_tab())
        self.stack.addWidget(self._build_identity_tab())
        self.stack.addWidget(self._build_mascot_tab())
        self.tratado_editor = DocEditor(
            self.service, self.channel_root, "Brand/TRATADO_DEL_CANAL.md",
            missing_text="# Tratado del canal\n\nEl documento no existe todavía en Brand/TRATADO_DEL_CANAL.md. Pulsa Editar para crearlo.",
            on_saved=lambda _p: None,
        )
        _tratado_wrap = QWidget()
        _tw = QVBoxLayout(_tratado_wrap)
        _tw.setContentsMargins(0, 8, 0, 0)
        _tw.addWidget(self.tratado_editor, 1)
        self.stack.addWidget(_tratado_wrap)
        self.preferencias_editor = DocEditor(
            self.service, self.channel_root, "memory/preferencias_contenido.md",
            missing_text="# Preferencias de contenido\n\nEl documento no existe todavía en memory/preferencias_contenido.md. Pulsa Editar para crearlo.",
        )
        _pref_wrap = QWidget()
        _pw = QVBoxLayout(_pref_wrap)
        _pw.setContentsMargins(0, 8, 0, 0)
        _pw.addWidget(self.preferencias_editor, 1)
        self.stack.addWidget(_pref_wrap)

    def _wrap_scroll(self, widget: QWidget, margins=(0, 0, 0, 0)) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(*margins)
        lay.setSpacing(0)
        lay.addWidget(widget, 1)
        scroll.setWidget(host)
        return scroll

    # ------------------------------------------------------------- recuerdos
    def _build_memories_tab(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(12)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.mem_search = make_search("Buscar en recuerdos, etiquetas o categorías…", 340)
        self.mem_search.textChanged.connect(self._render_memories)
        bar.addWidget(self.mem_search)
        self.mem_cat = QComboBox()
        self.mem_cat.setMinimumWidth(170)
        self.mem_cat.currentIndexChanged.connect(self._render_memories)
        bar.addWidget(self.mem_cat)
        bar.addStretch(1)
        self.mem_count = QLabel("")
        self.mem_count.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
        bar.addWidget(self.mem_count)
        add_btn = make_button("Nueva memoria", "plus", "primary", color="#1A1206", on_click=self._new_memory)
        bar.addWidget(add_btn)
        left.addLayout(bar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mem_host = QWidget()
        self.mem_list = QVBoxLayout(self.mem_host)
        self.mem_list.setContentsMargins(0, 2, 6, 12)
        self.mem_list.setSpacing(10)
        scroll.setWidget(self.mem_host)
        left.addWidget(scroll, 1)
        lay.addLayout(left, 1)

        # panel lateral
        side = QVBoxLayout()
        side.setSpacing(12)
        tip = QFrame()
        tip.setProperty("role", "card")
        tl = QVBoxLayout(tip)
        tl.setContentsMargins(16, 15, 16, 15)
        tl.setSpacing(8)
        tl.addWidget(eyebrow("Cómo funciona"))
        t1 = QLabel("Los recuerdos se guardan en SQLite y se exportan a dos archivos de texto que OpenCode puede leer:")
        t1.setWordWrap(True)
        t1.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        tl.addWidget(t1)
        for name in ("exports/memoria_para_opencode.md", "exports/opencode_inbox.md"):
            code = QLabel(name)
            code.setFont(theme.font(11, QFont.Weight.Medium, "DejaVu Sans Mono"))
            code.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; background:{theme.BG_DEEP}; border:1px solid {theme.BORDER_SOFT}; border-radius:6px; padding:6px 8px;")
            code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            tl.addWidget(code)
        t2 = QLabel("Pide en el chat «recuerda que…» y quedará aquí como una memoria fijada. También puedes añadirla a mano.")
        t2.setWordWrap(True)
        t2.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
        tl.addWidget(t2)
        side.addWidget(tip)

        stats_card = QFrame()
        stats_card.setProperty("role", "card")
        sc = QVBoxLayout(stats_card)
        sc.setContentsMargins(16, 15, 16, 15)
        sc.setSpacing(9)
        sc.addWidget(eyebrow("Resumen", theme.FAINT))
        self.mem_stats = QLabel("")
        self.mem_stats.setWordWrap(True)
        self.mem_stats.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px; line-height:1.6;")
        sc.addWidget(self.mem_stats)
        export2 = make_button("Exportar memoria para OpenCode", "download", "outline", color=theme.AMBER_BRIGHT, on_click=self._export)
        sc.addWidget(export2)
        side.addWidget(stats_card)
        side.addStretch(1)
        side_host = QWidget()
        side_host.setLayout(side)
        side_host.setFixedWidth(292)
        lay.addWidget(side_host)
        return page

    def _memory_form(self, parent, memory: dict | None = None) -> dict | None:
        m = memory or {}
        fields = [
            {"key": "title", "label": "Título breve", "type": "text", "value": m.get("title", ""), "placeholder": "Ej.: Cómo quiero cerrar cada episodio"},
            {"key": "category", "label": "Categoría", "type": "text", "value": m.get("category", "Dirección"), "placeholder": "Marca, Guion, Voz, Edición, Marketing, Operación…"},
            {"key": "body", "label": "Recuerdo", "type": "textarea", "value": m.get("body", ""), "height": 150, "placeholder": "Escribe el recuerdo con tus palabras…"},
            {"key": "tags", "label": "Etiquetas (separadas por coma)", "type": "text", "value": m.get("tags", ""), "placeholder": "tono, cierre, estructura"},
            {"key": "pinned", "label": "Fijar arriba como recuerdo prioritario", "type": "checkbox", "value": bool(m.get("pinned"))},
        ]
        values = form_dialog(parent, "Editar memoria" if memory else "Nueva memoria",
                             "Se guarda en SQLite y se exporta para OpenCode.", fields,
                             save_text="Guardar memoria", width=600)
        if values and not values.get("title"):
            Toast.show(parent, "El título es obligatorio.", "error")
            return None
        return values

    def _new_memory(self) -> None:
        values = self._memory_form(self)
        if values:
            self.service.save_memory({**values, "source": "Director"})
            self.refresh_memories()
            Toast.show(self, "Memoria guardada · añadida a memoria_para_opencode.md")

    def refresh_memories(self) -> None:
        self._all_memories = self.service.store.list_memories()
        cats = ["Todas las categorías"] + sorted({m.get("category", "Dirección") for m in self._all_memories})
        current = self.mem_cat.currentText() if self.mem_cat.count() else "Todas las categorías"
        self.mem_cat.blockSignals(True)
        self.mem_cat.clear()
        self.mem_cat.addItems(cats)
        idx = self.mem_cat.findText(current)
        self.mem_cat.setCurrentIndex(idx if idx >= 0 else 0)
        self.mem_cat.blockSignals(False)
        self._render_memories()

    def _render_memories(self, *_args) -> None:
        clear_layout(self.mem_list)
        q = self.mem_search.text().strip().lower()
        cat = self.mem_cat.currentText()
        visible = []
        for m in self._all_memories:
            if cat and cat != "Todas las categorías" and m.get("category") != cat:
                continue
            if q and q not in " ".join([m.get("title", ""), m.get("body", ""), m.get("tags", ""), m.get("category", "")]).lower():
                continue
            visible.append(m)
        self.mem_count.setText(f"{len(visible)} de {len(self._all_memories)}")
        if not visible:
            empty = QFrame()
            empty.setProperty("role", "card")
            el = QVBoxLayout(empty)
            el.setContentsMargins(24, 34, 24, 34)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic = QLabel()
            ic.setPixmap(pixmap("book", theme.FAINT, 30))
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(ic)
            t = QLabel("Sin recuerdos que coincidan")
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setStyleSheet(f"color:{theme.MUTED}; font-size:13px; font-weight:600;")
            el.addWidget(t)
            hint = QLabel("Añade una memoria nueva o limpia el filtro.")
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color:{theme.FAINT}; font-size:12px;")
            el.addWidget(hint)
            self.mem_list.addWidget(empty)
            self.mem_list.addStretch(1)
        else:
            for m in visible:
                self.mem_list.addWidget(MemoryCard(self, m, self.mem_host))
            self.mem_list.addStretch(1)
        pinned = sum(1 for m in self._all_memories if m.get("pinned"))
        cats_n = len({m.get("category") for m in self._all_memories})
        self.mem_stats.setText(
            f"<b style='color:{theme.TEXT}'>{len(self._all_memories)}</b> recuerdos guardados<br>"
            f"<b style='color:{theme.TEXT}'>{pinned}</b> fijados como prioritarios<br>"
            f"<b style='color:{theme.TEXT}'>{cats_n}</b> categorías activas<br>"
            f"Actualizado {friendly_date(self._all_memories[0]['updated_at']) if self._all_memories else '—'}"
        )

    # -------------------------------------------------------------- identidad
    def _form_text(self, value: str = "", multiline: bool = False, height: int = 74) -> QWidget:
        if multiline:
            w = QPlainTextEdit(value)
            w.setFixedHeight(height)
            w.setTabChangesFocus(True)
            return w
        w = QLineEdit(value)
        return w

    @staticmethod
    def _field_value(w: QWidget) -> str:
        if isinstance(w, QPlainTextEdit):
            return w.toPlainText().strip()
        if isinstance(w, QLineEdit):
            return w.text().strip()
        return ""

    def _form_field(self, parent_layout: QGridLayout, row: int, col: int, label_text: str,
                    widget: QWidget, colspan: int = 1) -> None:
        box = QVBoxLayout()
        box.setSpacing(5)
        lbl = QLabel(label_text)
        lbl.setFont(theme.font(11, QFont.Weight.DemiBold))
        lbl.setStyleSheet(f"color:{theme.MUTED};")
        box.addWidget(lbl)
        box.addWidget(widget)
        parent_layout.addLayout(box, row, col, 1, colspan)

    def _build_identity_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 4, 6, 16)
        lay.setSpacing(16)

        self.identity_hero = QFrame()
        self.identity_hero.setProperty("role", "banner")
        hl = QHBoxLayout(self.identity_hero)
        hl.setContentsMargins(22, 20, 22, 20)
        hl.setSpacing(18)
        avatar_path = self.channel_root / "Brand/avatar/meridiano_avatar_1024.png"
        if not avatar_path.is_file():
            avatar_path = Path(__file__).resolve().parent.parent.parent / "assets" / "brand" / "avatar.png"
        hl.addWidget(ImageTile(avatar_path, 86, 86, 43))
        hc = QVBoxLayout()
        hc.setSpacing(3)
        self.id_hero_name = QLabel("MERIDIANO")
        self.id_hero_name.setFont(theme.display_font(30, QFont.Weight.DemiBold))
        hc.addWidget(self.id_hero_name)
        self.id_hero_tag = QLabel("")
        self.id_hero_tag.setFont(theme.display_font(16, QFont.Weight.Medium, italic=True))
        self.id_hero_tag.setStyleSheet(f"color:{theme.AMBER_BRIGHT};")
        self.id_hero_tag.setWordWrap(True)
        hc.addWidget(self.id_hero_tag)
        self.id_hero_desc = QLabel("")
        self.id_hero_desc.setWordWrap(True)
        self.id_hero_desc.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        self.id_hero_desc.setMaximumWidth(820)
        hc.addWidget(self.id_hero_desc)
        hl.addLayout(hc, 1)
        self.id_hero_badges = QHBoxLayout()
        self.id_hero_badges.setSpacing(6)
        hl.addLayout(self.id_hero_badges)
        lay.addWidget(self.identity_hero)

        form_card = QFrame()
        form_card.setProperty("role", "card")
        fl = QVBoxLayout(form_card)
        fl.setContentsMargins(20, 18, 20, 18)
        fl.setSpacing(14)
        fr = QHBoxLayout()
        fr.addWidget(eyebrow("Identidad editable"))
        fr.addStretch(1)
        reset_btn = make_button("Leer de nuevo desde Brand", "refresh", "ghost", color=theme.MUTED, on_click=self._restore_identity)
        fr.addWidget(reset_btn)
        fl.addLayout(fr)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(12)
        fields_left = [
            ("name", "Nombre del canal"), ("tagline", "Lema"), ("tagline_en", "Lema en inglés"),
            ("handle", "Handle principal"), ("youtube_url", "URL de YouTube"), ("tiktok_url", "URL de TikTok"),
            ("voice", "Voz"), ("mascot", "Mascota"), ("duration", "Duración"),
            ("languages", "Idiomas"), ("cadence", "Cadencia"), ("typefaces", "Tipografías"),
        ]
        for i, (key, lab) in enumerate(fields_left):
            w = QLineEdit()
            w.setPlaceholderText(lab)
            self._identity_fields[key] = w
            self._form_field(grid, i // 2, i % 2, lab, w)
        r = len(fields_left) // 2 + 1
        for key, lab, h in (("description", "Descripción del canal", 76), ("audience", "Audiencia", 62), ("purpose", "Propósito y método", 78)):
            w = self._form_text("", multiline=True, height=h)
            self._identity_fields[key] = w
            self._form_field(grid, r, 0, lab, w, 2)
            r += 1
        fl.addLayout(grid)

        # paleta
        pal_title = QLabel("Paleta e identidad visual")
        pal_title.setFont(theme.font(11, QFont.Weight.DemiBold))
        pal_title.setStyleSheet(f"color:{theme.MUTED};")
        fl.addWidget(pal_title)
        self.palette_row = QHBoxLayout()
        self.palette_row.setSpacing(10)
        fl.addLayout(self.palette_row)
        actions = QHBoxLayout()
        hint = QLabel("Los cambios se guardan en SQLite (identidad) y se exportan a la bandeja de OpenCode. Los documentos se versionan en Git al editarlos.")
        hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        hint.setWordWrap(True)
        actions.addWidget(hint, 1)
        save = make_button("Guardar identidad", "save", "primary", color="#1A1206", on_click=self._save_identity)
        actions.addWidget(save)
        fl.addLayout(actions)
        lay.addWidget(form_card)
        lay.addStretch(1)
        scroll.setWidget(host)
        return scroll

    def _load_identity_into_fields(self, identity: dict) -> None:
        for key, widget in self._identity_fields.items():
            val = str(identity.get(key, "") or "")
            if isinstance(widget, QPlainTextEdit):
                widget.setPlainText(val)
            elif isinstance(widget, QLineEdit):
                widget.setText(val)
                widget.setCursorPosition(0)
        self.id_hero_name.setText(identity.get("name", "MERIDIANO"))
        tag = (identity.get("tagline", "") or "").split(" · EN")[0].strip().strip("«»").strip()
        self.id_hero_tag.setText(f"«{tag}»" if tag else "")
        self.id_hero_desc.setText(identity.get("description", ""))
        clear_layout(self.id_hero_badges)
        for text, tone in ((identity.get("languages", "").split("+")[0].strip(), "amber"),
                           (identity.get("cadence", "").split("(")[0].strip(), "dark")):
            if text:
                self.id_hero_badges.addWidget(badge(text[:28], tone, 10))
        clear_layout(self.palette_row)
        for c in identity.get("colors", []):
            sw = QFrame()
            sw.setStyleSheet(
                f"QFrame {{ background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:10px; }}"
            )
            sl = QHBoxLayout(sw)
            sl.setContentsMargins(9, 8, 12, 8)
            sl.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(24, 24)
            dot.setStyleSheet(f"background:{c.get('hex', '#000')}; border:1px solid rgba(255,255,255,0.2); border-radius:12px;")
            sl.addWidget(dot)
            txt = QVBoxLayout()
            txt.setSpacing(0)
            n = QLabel(c.get("name", ""))
            n.setStyleSheet(f"color:{theme.TEXT}; font-size:11.5px; font-weight:700;")
            hx = QLabel(f"{c.get('hex', '')} · {c.get('role', '')}")
            hx.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
            txt.addWidget(n)
            txt.addWidget(hx)
            sl.addLayout(txt)
            self.palette_row.addWidget(sw)
        pal = identity.get("palette") if isinstance(identity.get("palette"), list) else None
        _ = pal

    def _restore_identity(self) -> None:
        parsed = parse_identity_from_docs(self.channel_root)
        colors = self.service.get_identity().get("colors", [])
        parsed["colors"] = colors
        self._load_identity_into_fields(parsed)
        Toast.show(self, "Campos recargados desde Brand. Pulsa Guardar para conservar los cambios.", "info")

    def _save_identity(self) -> None:
        identity = dict(self.service.get_identity())
        for key, widget in self._identity_fields.items():
            identity[key] = self._field_value(widget)
        if not identity.get("name"):
            Toast.show(self, "El nombre del canal no puede estar vacío.", "error")
            return
        self.service.save_identity(identity)
        self._load_identity_into_fields(identity)
        Toast.show(self, "Identidad guardada en SQLite y exportada a OpenCode")

    # ---------------------------------------------------------------- mascota
    def _build_mascot_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 4, 6, 16)
        lay.setSpacing(16)
        hero = QFrame()
        hero.setProperty("role", "banner")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(20, 18, 22, 18)
        hl.setSpacing(20)
        self.mascot_image = ImageTile(self.channel_root / "Brand/mascota/pedernal_ref_1024.png", 214, 214, 18)
        if not (self.channel_root / "Brand/mascota/pedernal_ref_1024.png").is_file():
            self.mascot_image.set_image(Path(__file__).resolve().parent.parent.parent / "assets" / "brand" / "pedernal.png")
        hl.addWidget(self.mascot_image)
        mc = QVBoxLayout()
        mc.setSpacing(6)
        mc.addWidget(eyebrow("Mascota oficial · cara visible de El Cronista"))
        self.mascot_hero_name = QLabel("Pedernal")
        self.mascot_hero_name.setFont(theme.display_font(34, QFont.Weight.DemiBold))
        mc.addWidget(self.mascot_hero_name)
        self.mascot_hero_species = QLabel("Búho de pedernal")
        self.mascot_hero_species.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:12px; font-weight:700;")
        mc.addWidget(self.mascot_hero_species)
        self.mascot_hero_essence = QLabel("")
        self.mascot_hero_essence.setFont(theme.display_font(16, QFont.Weight.Normal, italic=True))
        self.mascot_hero_essence.setWordWrap(True)
        self.mascot_hero_essence.setStyleSheet(f"color:{theme.TEXT}; line-height:1.45;")
        mc.addWidget(self.mascot_hero_essence)
        self.mascot_hero_rel = QLabel("")
        self.mascot_hero_rel.setWordWrap(True)
        self.mascot_hero_rel.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        mc.addWidget(self.mascot_hero_rel)
        mc.addStretch(1)
        hl.addLayout(mc, 1)
        lay.addWidget(hero)

        card = QFrame()
        card.setProperty("role", "card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(12)
        cl.addWidget(eyebrow("Ficha editable de Pedernal"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(12)
        simple = [("name", "Nombre"), ("species", "Especie")]
        for i, (key, lab) in enumerate(simple):
            w = QLineEdit()
            self._mascot_fields[key] = w
            self._form_field(grid, 0, i, lab, w)
        r = 1
        for key, lab, h in (("material", "Material", 56), ("features", "Rasgos y atributos", 56), ("essence", "Esencia", 68), ("personality", "Personalidad", 62),
                            ("relation", "Relación con la voz", 62), ("uses", "Dónde aparece", 70),
                            ("rules", "Reglas de consistencia", 74)):
            w = self._form_text("", multiline=True, height=h)
            self._mascot_fields[key] = w
            self._form_field(grid, r, 0, lab, w, 2)
            r += 1
        prompt = QPlainTextEdit()
        prompt.setFixedHeight(112)
        prompt.setFont(QFont("DejaVu Sans Mono", 11))
        self._mascot_fields["canonical_prompt"] = prompt
        self._form_field(grid, r, 0, "Prompt canónico de referencia (EN)", prompt, 2)
        cl.addLayout(grid)
        actions = QHBoxLayout()
        hint = QLabel("Se guarda en SQLite y se exporta a la memoria de OpenCode. La imagen de referencia vive en Brand/mascota/.")
        hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        hint.setWordWrap(True)
        actions.addWidget(hint, 1)
        actions.addWidget(make_button("Guardar ficha", "save", "primary", color="#1A1206", on_click=self._save_mascot))
        cl.addLayout(actions)
        lay.addWidget(card)
        lay.addStretch(1)
        scroll.setWidget(host)
        return scroll

    def _load_mascot_into_fields(self, mascot: dict) -> None:
        for key, widget in self._mascot_fields.items():
            val = str(mascot.get(key, "") or "")
            if isinstance(widget, QPlainTextEdit):
                widget.setPlainText(val)
            elif isinstance(widget, QLineEdit):
                widget.setText(val)
                widget.setCursorPosition(0)
        self.mascot_hero_name.setText(mascot.get("name", "Pedernal"))
        self.mascot_hero_species.setText(mascot.get("species", ""))
        self.mascot_hero_essence.setText(mascot.get("essence", ""))
        self.mascot_hero_rel.setText(mascot.get("relation", ""))
        img_rel = mascot.get("image_rel") or DEFAULT_MASCOT["image_rel"]
        img = self.channel_root / img_rel
        if img.is_file():
            self.mascot_image.set_image(img)

    def _save_mascot(self) -> None:
        mascot = dict(self.service.get_mascot())
        for key, widget in self._mascot_fields.items():
            mascot[key] = self._field_value(widget)
        self.service.save_mascot(mascot)
        self._load_mascot_into_fields(mascot)
        Toast.show(self, "Ficha de Pedernal guardada y exportada")

    # ----------------------------------------------------------------- tabs
    def _on_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index == 0:
            self.refresh_memories()
        elif index == 3:
            self.tratado_editor.reload()
        elif index == 4:
            self.preferencias_editor.reload()

    def _export(self) -> None:
        self.service.export_inbox()
        path = self.service.exports_dir / "memoria_para_opencode.md"
        Toast.show(self, f"Memoria exportada · {path.name}")
        self.inboxRequested.emit()

    def refresh_all(self) -> None:
        self.refresh_memories()
        identity = self.service.get_identity()
        self._load_identity_into_fields(identity)
        self._load_mascot_into_fields(self.service.get_mascot())