"""Página de proyecto: sidebar de secciones + contenido en pestañas."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import theme
from ..dialogs import confirm, form_dialog
from ..ingest import fmt_duration
from ..widgets import (
    ClickableFrame, Toast, badge, clear_layout, eyebrow, hline, icon, make_button,
    pixmap, status_tone,
)
from .content import ContentSection
from .home import ProjectThumb
from .marketing import MarketingSection
from .preview import PreviewSection
from .responses import ResponsesSection

SECTIONS = [
    ("01", "Contenido", "Materia prima, fuentes y guión", "film"),
    ("02", "Marketing", "Scorecard, cuentas, redes, estrategia e informes", "megaphone"),
    ("03", "Previsualización", "Video y anotaciones con tiempo", "play-circle"),
    ("04", "Comentarios y respuestas", "Bandeja de la audiencia", "message"),
]


class SidebarNav(ClickableFrame):
    def __init__(self, number: str, title: str, subtitle: str, icon_name: str, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self._on_click = on_click
        self.setMinimumHeight(62)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 9, 8, 9)
        lay.setSpacing(9)
        self.num = QLabel(number)
        self.num.setFont(theme.font(10.5, QFont.Weight.Bold))
        self.num.setStyleSheet(f"color:{theme.FAINT}; background:transparent;")
        self.num.setFixedWidth(20)
        self.num.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.num)
        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(5)
        self.title_lbl = QLabel(title)
        self.title_lbl.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        top.addWidget(self.title_lbl, 1)
        self.badge_lbl = QLabel("")
        self.badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge_lbl.setStyleSheet(
            f"color:{theme.AMBER_BRIGHT}; background:rgba(244,166,58,0.12); border-radius:8px; padding:1px 6px; font-size:9.5px; font-weight:700;"
        )
        self.badge_lbl.hide()
        top.addWidget(self.badge_lbl)
        col.addLayout(top)
        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setFont(theme.font(10.5))
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
        col.addWidget(self.sub_lbl)
        lay.addLayout(col, 1)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: self._on_click())

    def set_selected(self, value: bool) -> None:
        self.set_selected_state(value)

    def set_selected_state(self, value: bool) -> None:
        super().set_selected(value)
        if value:
            self.title_lbl.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            self.num.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; background:transparent;")
            self.sub_lbl.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            self.setStyleSheet(
                f"QFrame {{ background-color:#182028; border:1px solid rgba(244,166,58,0.55); border-radius:11px; }}"
            )
        else:
            self.title_lbl.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            self.num.setStyleSheet(f"color:{theme.FAINT}; background:transparent;")
            self.sub_lbl.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            self.setStyleSheet("")

    def set_badge(self, text: str = "") -> None:
        if text:
            self.badge_lbl.setText(text)
            self.badge_lbl.show()
        else:
            self.badge_lbl.hide()


class ProjectPage(QWidget):
    backRequested = pyqtSignal()
    inboxRequested = pyqtSignal()
    projectChanged = pyqtSignal(str)
    syncRequested = pyqtSignal(str)

    def __init__(self, service, channel_root: Path, project_id: str, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.channel_root = Path(channel_root)
        self.pid = project_id
        self.project = self.store.get_project(project_id) or {}
        self._current_section = -1
        self._views: dict[int, QWidget] = {}
        self._navs: list[SidebarNav] = []
        self._build()
        self.select_section(0)

    # ------------------------------------------------------------------ header
    @property
    def project_dir(self) -> Path:
        return self.channel_root / self.project.get("dir_rel", "")

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ----------------------------------------------------------- sidebar
        side = QFrame()
        side.setProperty("role", "sidebar")
        side.setFixedWidth(262)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 14, 12, 14)
        sl.setSpacing(10)
        back = make_button("Todos los proyectos", "arrow-left", "ghost", color=theme.MUTED, icon_size=15, on_click=self.backRequested.emit)
        back.setStyleSheet("QPushButton { padding:6px 8px; font-size:11.5px; text-align:left; }")
        sl.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)

        self.thumb = ProjectThumb(self.project, self.channel_root, side)
        self.thumb.setFixedHeight(112)
        sl.addWidget(self.thumb)
        self.title_lbl = QLabel(self.project.get("title", "Proyecto"))
        self.title_lbl.setFont(theme.display_font(19, QFont.Weight.DemiBold))
        self.title_lbl.setWordWrap(True)
        sl.addWidget(self.title_lbl)
        self.question_lbl = QLabel(self.project.get("question", ""))
        self.question_lbl.setWordWrap(True)
        self.question_lbl.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.question_lbl.setMaximumHeight(50)
        sl.addWidget(self.question_lbl)
        sl.addWidget(hline(theme.BORDER_SOFT))

        nav_head = QLabel("SECCIONES")
        nav_head.setFont(theme.eyebrow_font(9))
        nav_head.setStyleSheet(f"color:{theme.FAINT}; padding-left:4px;")
        sl.addWidget(nav_head)
        for i, (num, title, subtitle, ic) in enumerate(SECTIONS):
            nav = SidebarNav(num, title, subtitle, ic, lambda idx=i: self.select_section(idx), side)
            self._navs.append(nav)
            sl.addWidget(nav)
        sl.addStretch(1)

        self.inbox_btn = make_button("Bandeja OpenCode", "inbox", "outline", color=theme.AMBER_BRIGHT, icon_size=15, on_click=self.inboxRequested.emit)
        self.inbox_btn.setStyleSheet("QPushButton { padding:8px 9px; font-size:11.5px; text-align:left; }")
        sl.addWidget(self.inbox_btn)
        foot = QLabel(f"SQLite + Git local · System v1.5.2")
        foot.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; padding-left:4px;")
        sl.addWidget(foot)
        root.addWidget(side)

        # ------------------------------------------------------------ main
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(22, 15, 22, 16)
        ml.setSpacing(11)
        head = QHBoxLayout()
        head.setSpacing(10)
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        self.crumb_lbl = QLabel("")
        self.crumb_lbl.setFont(theme.eyebrow_font(9.5))
        self.crumb_lbl.setStyleSheet(f"color:{theme.MUTED};")
        hcol.addWidget(self.crumb_lbl)
        self.section_title = QLabel("Contenido")
        self.section_title.setFont(theme.display_font(28, QFont.Weight.DemiBold))
        hcol.addWidget(self.section_title)
        head.addLayout(hcol, 1)

        self.edit_btn = make_button("Editar proyecto", "pen", "outline", color=theme.MUTED, icon_size=14, on_click=self._edit_project)
        head.addWidget(self.edit_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.sync_btn = make_button("Sincronizar", "refresh", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self.syncRequested.emit(self.pid))
        head.addWidget(self.sync_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        ml.addLayout(head)
        self.stack = QStackedWidget()
        ml.addWidget(self.stack, 1)
        root.addWidget(main, 1)

    # --------------------------------------------------------------- sections
    def _make_section(self, index: int) -> QWidget:
        if index == 0:
            return ContentSection(self.service, self.project, self)
        if index == 1:
            return MarketingSection(self.service, self.project, self)
        if index == 2:
            return PreviewSection(self.service, self.project, self)
        return ResponsesSection(self.service, self.project, self)

    def select_section(self, index: int) -> None:
        if index == self._current_section:
            return
        if self._current_section in self._views:
            old = self._views[self._current_section]
            if hasattr(old, "stop"):
                try:
                    old.stop()
                except Exception:
                    pass
        if index not in self._views:
            view = self._make_section(index)
            self._views[index] = view
            self.stack.addWidget(view)
        self._current_section = index
        for i, nav in enumerate(self._navs):
            nav.set_selected(i == index)
        self.stack.setCurrentWidget(self._views[index])
        self._update_header()
        self.update_counts()

    def _update_header(self) -> None:
        num, title, subtitle, _ = SECTIONS[self._current_section]
        ep = f"EP {self.project.get('episode', '')}"
        self.crumb_lbl.setText(f"{ep}  ·  {self.project.get('status', '').upper()}  ·  {self.project.get('title', '').upper()}")
        self.section_title.setText(title)

    def update_counts(self) -> None:
        counts = {}
        try:
            for kind in ("clip", "voice", "music", "paper"):
                counts[kind] = len(self.store.get_assets(self.pid, kind))
            total_assets = sum(counts.values())
            self._navs[0].set_badge(str(total_assets) if total_assets else "")
            pending_social = len([s for s in self.store.list_social_comments(self.pid) if s.get("status") == "pendiente"])
            self._navs[3].set_badge(str(pending_social) if pending_social else "")
            open_comments = len([c for c in self.store.list_comments(self.pid) if c["status"] != "resuelto"])
            open_anns = len([a for a in self.store.list_annotations(self.pid) if a["status"] != "resuelto"])
            total_open = open_comments + open_anns + pending_social
            self.inbox_btn.setText(f"Bandeja OpenCode · {total_open}" if total_open else "Bandeja OpenCode")
        except Exception:
            pass

    def refresh_after_sync(self) -> None:
        self.project = self.store.get_project(self.pid) or self.project
        self.title_lbl.setText(self.project.get("title", "Proyecto"))
        self.question_lbl.setText(self.project.get("question", ""))
        self._update_header()
        self.update_counts()
        if hasattr(self, "sync_btn"):
            self.sync_btn.setEnabled(True)
            self.sync_btn.setText("Sincronizar")

    # ---------------------------------------------------------- edit project
    def _edit_project(self) -> None:
        p = self.store.get_project(self.pid) or self.project
        fields = [
            {"key": "title", "label": "Título del episodio", "type": "text", "value": p.get("title", "")},
            {"key": "subtitle", "label": "Subtítulo", "type": "text", "value": p.get("subtitle", "")},
            {"key": "question", "label": "Pregunta específica", "type": "textarea", "height": 64, "value": p.get("question", "")},
            {"key": "status", "label": "Estado", "type": "combo", "value": p.get("status", "En producción"),
             "options": ["En producción", "Listo para publicar", "Programado", "Publicado", "Exportado", "Archivado"]},
            {"key": "description", "label": "Descripción", "type": "textarea", "height": 90, "value": p.get("description", "")},
            {"key": "youtube_url", "label": "URL de YouTube", "type": "text", "value": p.get("youtube_url", "")},
            {"key": "estimated_duration", "label": "Duración (texto)", "type": "text", "value": p.get("estimated_duration", "")},
            {"key": "thumbnail", "label": "Miniatura (ruta relativa al canal)", "type": "text", "value": p.get("thumbnail", ""),
             "hint": "Ej.: Documentales/01_El_viaje_del_silicio/export/miniatura_1280x720.png"},
        ]
        values = form_dialog(self, "Editar proyecto", "Los cambios se guardan como overrides en SQLite y se exportan a la bandeja de OpenCode. No modifican los archivos del canal.",
                             fields, "Guardar proyecto", 620, 690)
        if not values:
            return
        if not values.get("title", "").strip():
            Toast.show(self, "El título no puede quedar vacío.", "error")
            return
        self.service.save_project_overrides(self.pid, values)
        self.project = self.store.get_project(self.pid) or self.project
        self.thumb.project = self.project
        self.thumb._pix = None if not self.project.get("thumbnail") else self.thumb._pix
        if self.project.get("thumbnail"):
            pth = self.channel_root / self.project["thumbnail"]
            self.thumb._pix = ProjectThumb(self.project, self.channel_root)._pixmap() if pth.is_file() else None
        self.thumb.update()
        self.refresh_after_sync()
        self.projectChanged.emit(self.pid)
        # recrear la sección activa si es contenido para reflejar capítulos/títulos visuales
        Toast.show(self, "Proyecto actualizado")

    def stop_media(self) -> None:
        if self._current_section in self._views:
            v = self._views[self._current_section]
            if hasattr(v, "stop"):
                try:
                    v.stop()
                except Exception:
                    pass