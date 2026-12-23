"""Nivel superior: rejilla de proyectos con miniaturas y navegación principal."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .. import theme
from ..ingest import fmt_duration, human_size
from ..widgets import (
    ClickableFrame, ElidedLabel, EmptyState, badge, eyebrow, hline, icon_button, label,
    make_button, make_search, stat_block, status_tone, Toast, clear_layout,
)


def format_int(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


class ProjectThumb(QWidget):
    def __init__(self, project: dict, channel_root: Path, parent=None):
        super().__init__(parent)
        self.project = project
        self.channel_root = channel_root
        self._hover = False
        self._pix: QPixmap | None = None
        self.setMinimumHeight(190)
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(max(170, width * 9 / 16))

    def set_hover(self, value: bool) -> None:
        if self._hover != value:
            self._hover = value
            self.update()

    def _pixmap(self) -> QPixmap | None:
        if self._pix is not None:
            return self._pix if not self._pix.isNull() else None
        rel = self.project.get("thumbnail") or ""
        p = self.channel_root / rel if rel else None
        if p and p.is_file():
            self._pix = QPixmap(str(p))
        else:
            self._pix = QPixmap()
        return self._pix if not self._pix.isNull() else None

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(r, 13, 13)
        p.setClipPath(path)
        p.fillRect(r, QColor("#0E141B"))
        pm = self._pixmap()
        if pm is not None:
            scaled = pm.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - self.width()) // 2
            sy = (scaled.height() - self.height()) // 2
            p.drawPixmap(0, 0, scaled, sx, sy, self.width(), self.height())
        else:
            grad = QLinearGradient(0, 0, self.width(), self.height())
            grad.setColorAt(0, QColor("#1C2430"))
            grad.setColorAt(1, QColor("#0B0F14"))
            p.fillRect(r, QBrush(grad))
            p.setPen(QPen(QColor(244, 166, 58, 40), 1))
            cx, cy = self.width() * 0.72, self.height() * 0.45
            for rad in (40, 80, 120, 160):
                p.drawEllipse(int(cx - rad), int(cy - rad), rad * 2, rad * 2)
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.display_font(26, QFont.Weight.DemiBold))
            p.drawText(r.adjusted(22, 0, -22, 0), Qt.AlignmentFlag.AlignCenter, self.project.get("title", "MERIDIANO"))
        # gradiente inferior para legibilidad
        grad = QLinearGradient(0, self.height() * 0.45, 0, self.height())
        grad.setColorAt(0, QColor(11, 15, 20, 0))
        grad.setColorAt(1, QColor(11, 15, 20, 185))
        p.fillRect(r, QBrush(grad))
        # borde
        p.setClipping(False)
        border = QColor(theme.AMBER) if self._hover else QColor(255, 255, 255, 22)
        pen = QPen(border, 1.5 if self._hover else 1)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)

        # chip episodio
        ep = f"EP {self.project.get('episode', '')}"
        f = theme.font(10.5, QFont.Weight.Bold)
        p.setFont(f)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(ep) + 20
        chip = QRectF(12, 12, tw, 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(11, 15, 20, 205))
        p.drawRoundedRect(chip, 12, 12)
        p.setPen(QColor(theme.TEXT))
        p.drawText(chip, Qt.AlignmentFlag.AlignCenter, ep)

        # estado
        status = self.project.get("status", "En producción")
        tone = status_tone(status)
        fg, _, brd = {"green": ("#A7E8CB", "rgba(0,0,0,0)", "#3D7A63"),
                      "amber": ("#FFD08A", "rgba(0,0,0,0)", "#7D5A28"),
                      "blue": ("#A9CBF8", "rgba(0,0,0,0)", "#38557C"),
                      "muted": ("#C3CCD5", "rgba(0,0,0,0)", "#4A5867"),
                      "red": ("#FFB1B1", "rgba(0,0,0,0)", "#7A3A3A")}.get(tone, ("#D5DCE3", "rgba(0,0,0,0)", "#4A5867"))
        # convertir rgba de borde a QColor
        border_colors = {"green": "#3D7A63", "amber": "#7D5A28", "blue": "#38557C", "muted": "#4A5867", "red": "#7A3A3A"}
        p.setFont(theme.font(10.5, QFont.Weight.Bold))
        fm = p.fontMetrics()
        sw = fm.horizontalAdvance(status) + 26
        srect = QRectF(self.width() - sw - 12, 12, sw, 24)
        p.setPen(QPen(QColor(border_colors.get(tone, "#4A5867")), 1))
        p.setBrush(QColor(11, 15, 20, 210))
        p.drawRoundedRect(srect, 12, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(fg))
        p.drawEllipse(QRectF(srect.left() + 8, srect.center().y() - 3, 6, 6))
        p.setPen(QColor(fg))
        p.drawText(srect.adjusted(19, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, status)

        # duración
        dur = self.project.get("estimated_duration") or (fmt_duration(self.project.get("estimated_duration_s")) if self.project.get("estimated_duration_s") else "")
        if dur and dur != "—":
            p.setFont(theme.font(11, QFont.Weight.Bold))
            fm = p.fontMetrics()
            dw = fm.horizontalAdvance(dur) + 20
            drect = QRectF(self.width() - dw - 12, self.height() - 34, dw, 23)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(11, 15, 20, 205))
            p.drawRoundedRect(drect, 8, 8)
            p.setPen(QColor(theme.TEXT))
            p.drawText(drect, Qt.AlignmentFlag.AlignCenter, dur)
        p.end()


class ProjectCard(ClickableFrame):
    def __init__(self, project: dict, channel_root: Path, on_open, parent=None):
        super().__init__(parent, role="card")
        self.project = project
        self.on_open = on_open
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(250)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.setStyleSheet(
            f"QFrame[role='card'] {{ background-color:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:18px; }}"
            f"QFrame[role='card']:hover {{ background-color:#121A23; border:1px solid #33465A; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 14)
        lay.setSpacing(0)
        self.thumb = ProjectThumb(project, channel_root, self)
        lay.addWidget(self.thumb)
        body = QVBoxLayout()
        body.setContentsMargins(6, 13, 6, 2)
        body.setSpacing(7)
        title = QLabel(project.get("title", "Sin título"))
        title.setFont(theme.display_font(22, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        title.setWordWrap(True)
        title.setMinimumHeight(60)
        title.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.addWidget(title)
        question = project.get("question") or ""
        ql = QLabel(question)
        ql.setFont(theme.font(12.5))
        ql.setStyleSheet(f"color:{theme.MUTED}; line-height:1.4;")
        ql.setWordWrap(True)
        ql.setMinimumHeight(70)
        ql.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.addWidget(ql)
        # chips de capítulos y palabras
        meta = QHBoxLayout()
        meta.setSpacing(7)
        n_ch = project.get("n_chapters") or 0
        if n_ch:
            meta.addWidget(badge(f"{n_ch} capítulos", "dark", 10))
        if project.get("total_words"):
            meta.addWidget(badge(f"{format_int(project.get('total_words'))} palabras", "dark", 10))
        mood = (project.get("chapters") or [{}])[0].get("mood") if project.get("chapters") else ""
        if mood:
            meta.addWidget(badge(mood.capitalize(), "amber", 10))
        meta.addStretch(1)
        body.addLayout(meta)
        body.addSpacing(4)
        body.addWidget(hline(theme.BORDER_SOFT))
        body.addSpacing(9)
        # footer: stats + abrir
        foot = QHBoxLayout()
        foot.setSpacing(12)
        counts = project.get("counts") or {}
        for icon_name, n, tip in (("film", counts.get("clip", 0), "clips de video"),
                                  ("mic", counts.get("voice", 0), "clips de voz"),
                                  ("file", counts.get("paper", 0), "fuentes")):
            item = QHBoxLayout()
            item.setSpacing(4)
            ic = QLabel()
            from ..icons import pixmap
            ic.setPixmap(pixmap(icon_name, theme.FAINT, 14))
            ic.setToolTip(f"{n} {tip}")
            item.addWidget(ic)
            lbl = QLabel(str(n))
            lbl.setFont(theme.font(11.5, QFont.Weight.DemiBold))
            lbl.setStyleSheet(f"color:{theme.MUTED};")
            lbl.setToolTip(f"{n} {tip}")
            item.addWidget(lbl)
            foot.addLayout(item)
        foot.addStretch(1)
        open_lbl = QLabel("Abrir proyecto  →")
        open_lbl.setFont(theme.font(12, QFont.Weight.Bold))
        open_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT};")
        foot.addWidget(open_lbl)
        body.addLayout(foot)
        lay.addLayout(body)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w = max(100, self.width() - 24)
        self.thumb.setFixedHeight(int(w * 9 / 16))

    def enterEvent(self, event) -> None:
        self.thumb.set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.thumb.set_hover(False)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.on_open(self.project["id"])
        # no llamar super para evitar doble emisión


class HomePage(QWidget):
    projectOpened = pyqtSignal(str)
    syncRequested = pyqtSignal()
    inboxRequested = pyqtSignal()

    def __init__(self, service, channel_root: Path, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.channel_root = channel_root
        self._filter = "Todos"
        self._search = ""
        self._cards: list[ProjectCard] = []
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
        self.canvas = QWidget()
        scroll.setWidget(self.canvas)
        self.root = QVBoxLayout(self.canvas)
        self.root.setContentsMargins(40, 28, 40, 42)
        self.root.setSpacing(24)

        # ------------------------------------------------------------ hero
        hero = QFrame()
        hero.setProperty("role", "banner")
        hero.setMinimumHeight(188)
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(30, 24, 26, 24)
        hl.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(9)
        erow = QHBoxLayout()
        erow.setSpacing(8)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{theme.AMBER}; font-size:10px;")
        erow.addWidget(dot)
        er = eyebrow("Estudio de contenido · MERIDIANO")
        erow.addWidget(er)
        erow.addStretch(1)
        left.addLayout(erow)
        title = QLabel("Tus documentales, de la idea a la pantalla.")
        title.setFont(theme.display_font(38, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        title.setWordWrap(True)
        left.addWidget(title)
        sub = QLabel("Materias primas, memoria del canal, previsualización y publicación en un mismo lugar. "
                     "Todo editable a mano, versionado en Git local y listo para conversar con OpenCode.")
        sub.setFont(theme.font(13))
        sub.setStyleSheet(f"color:{theme.MUTED}; line-height:1.5;")
        sub.setWordWrap(True)
        sub.setMaximumWidth(780)
        left.addWidget(sub)
        hl.addLayout(left, 1)

        # panel de estado del sistema
        syscard = QFrame()
        syscard.setStyleSheet(
            f"QFrame {{ background-color:rgba(9,13,18,0.72); border:1px solid {theme.BORDER_SOFT}; border-radius:12px; }}"
        )
        syscard.setFixedWidth(292)
        sl = QVBoxLayout(syscard)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(8)
        eh = QHBoxLayout()
        eh.addWidget(eyebrow("Estado del sistema", theme.FAINT))
        eh.addStretch(1)
        self.live_dot = QLabel("● en línea")
        self.live_dot.setStyleSheet(f"color:{theme.GREEN}; font-size:10.5px; font-weight:700;")
        eh.addWidget(self.live_dot)
        sl.addLayout(eh)
        self.sys_db = self._sys_row("layers", "SQLite", "—")
        self.sys_git = self._sys_row("git", "Assets · Git local", "activo")
        self.sys_inbox = self._sys_row("inbox", "Bandeja OpenCode", "—")
        self.sys_mem = self._sys_row("book", "Memorias", "—")
        for r in (self.sys_db, self.sys_git, self.sys_inbox, self.sys_mem):
            sl.addWidget(r)
        sl.addSpacing(2)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.inbox_btn = make_button("Bandeja", "inbox", "outline", color=theme.AMBER_BRIGHT, on_click=self.inboxRequested.emit)
        self.inbox_btn.setStyleSheet(
            f"QPushButton {{ padding:6px 10px; font-size:11.5px; }}"
        )
        self.sync_btn = make_button("Sincronizar", "refresh", "outline", color=theme.MUTED, on_click=self._on_sync)
        self.sync_btn.setStyleSheet("QPushButton { padding:6px 10px; font-size:11.5px; }")
        btn_row.addWidget(self.inbox_btn, 1)
        btn_row.addWidget(self.sync_btn, 1)
        sl.addLayout(btn_row)
        hl.addWidget(syscard, 0, Qt.AlignmentFlag.AlignVCenter)
        self.root.addWidget(hero)

        # ---------------------------------------------------------- stats
        self.stats_row = QHBoxLayout()
        self.stats_row.setContentsMargins(6, 0, 6, 0)
        self.stats_row.setSpacing(26)
        self.root.addLayout(self.stats_row)

        # ------------------------------------------------------ projects header
        prow = QHBoxLayout()
        prow.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        pt = QLabel("Proyectos")
        pt.setFont(theme.display_font(28, QFont.Weight.DemiBold))
        col.addWidget(pt)
        self.proj_sub = QLabel("Episodios del canal")
        self.proj_sub.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        col.addWidget(self.proj_sub)
        prow.addLayout(col)
        prow.addStretch(1)
        self.search = make_search("Buscar por título o pregunta…", 260)
        self.search.textChanged.connect(self._on_search)
        prow.addWidget(self.search)
        self.root.addLayout(prow)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        self.chips: dict[str, QPushButton] = {}
        for name in ("Todos", "Publicado", "Programado", "Listo para publicar", "En producción"):
            b = QPushButton(name)
            b.setProperty("role", "chip")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, n=name: self._set_filter(n))
            self.chips[name] = b
            chips_row.addWidget(b)
        chips_row.addStretch(1)
        self.grid_hint = QLabel("")
        self.grid_hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
        chips_row.addWidget(self.grid_hint)
        self.root.addLayout(chips_row)

        # ------------------------------------------------------ cards grid
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 2, 0, 0)
        self.grid.setHorizontalSpacing(22)
        self.grid.setVerticalSpacing(22)
        self.root.addWidget(self.grid_host)
        self.empty = EmptyState("search", "Sin resultados", "Prueba con otro término o cambia el filtro de estado.")
        self.empty.hide()
        self.root.addWidget(self.empty)
        self.root.addStretch(1)
        self.chips["Todos"].setChecked(True)

    def _sys_row(self, icon_name: str, key: str, value: str) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        ic = QLabel()
        from ..icons import pixmap
        ic.setPixmap(pixmap(icon_name, theme.FAINT, 14))
        lay.addWidget(ic)
        k = QLabel(key)
        k.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        lay.addWidget(k)
        lay.addStretch(1)
        v = QLabel(value)
        v.setObjectName("value")
        v.setStyleSheet(f"color:{theme.TEXT}; font-size:11.5px; font-weight:600;")
        lay.addWidget(v)
        w._value_label = v  # type: ignore[attr-defined]
        return w

    def _update_sys_value(self, row: QWidget, value: str) -> None:
        row._value_label.setText(value)  # type: ignore[attr-defined]

    def _on_sync(self) -> None:
        self.sync_btn.setEnabled(False)
        self.sync_btn.setText("Sincronizando…")
        self.syncRequested.emit()

    def sync_finished(self) -> None:
        self.sync_btn.setEnabled(True)
        self.sync_btn.setText("Sincronizar")
        self.refresh()

    def _on_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._rebuild_grid()

    def _set_filter(self, name: str) -> None:
        self._filter = name
        for k, b in self.chips.items():
            b.setChecked(k == name)
        self._rebuild_grid()

    def refresh(self) -> None:
        projects = self.store.get_projects()
        counts = {"clip": 0, "voice": 0, "music": 0, "paper": 0}
        total_words = 0
        for p in projects:
            for k in counts:
                counts[k] += (p.get("counts") or {}).get(k, 0)
            total_words += int(p.get("total_words") or 0)
        # stats
        clear_layout(self.stats_row)
        stats = [
            (str(len(projects)), "proyectos en el canal", theme.TEXT),
            (format_int(counts["clip"]), "clips de video indexados", theme.TEXT),
            (format_int(counts["voice"]), "clips de voz Qwen3-TTS", theme.TEXT),
            (format_int(counts["paper"]), "fuentes y papers anotados", theme.TEXT),
            (f"{format_int(total_words)}", "palabras de guion", theme.AMBER_BRIGHT),
        ]
        for i, (val, cap, col) in enumerate(stats):
            if i:
                sep = QFrame()
                sep.setFixedWidth(1)
                sep.setStyleSheet(f"background:{theme.BORDER_SOFT};")
                sep.setFixedHeight(38)
                self.stats_row.addWidget(sep)
            self.stats_row.addWidget(stat_block(val, cap, col))
        self.stats_row.addStretch(1)
        # sistema
        self._update_sys_value(self.sys_db, f"{format_int(counts['clip'] + counts['voice'] + counts['music'] + counts['paper'])} assets")
        try:
            n_versions = len(self.store.distinct_versioned())
        except Exception:
            n_versions = 0
        self._update_sys_value(self.sys_git, f"{n_versions} archivos versionados" if n_versions else "listo")
        inbox = self.store.kv_get("_inbox_counts", None)
        open_comments = len([c for c in self.store.list_comments() if c["status"] != "resuelto"])
        open_social = sum(len([s for s in self.store.list_social_comments(p["id"]) if s["status"] == "pendiente"]) for p in projects)
        self._update_sys_value(self.sys_inbox, f"{open_comments + open_social} pendientes")
        self._update_sys_value(self.sys_mem, f"{len(self.store.list_memories())} recuerdos")
        self.proj_sub.setText(f"{len(projects)} episodios · {format_int(total_words)} palabras de guion · datos locales")
        self._projects = projects
        self._rebuild_grid()

    def _filtered(self) -> list[dict]:
        out = []
        for p in getattr(self, "_projects", []):
            if self._filter != "Todos" and p.get("status") != self._filter:
                continue
            if self._search:
                hay = " ".join(str(p.get(k, "")) for k in ("title", "question", "subtitle", "episode", "description")).lower()
                if self._search not in hay:
                    continue
            out.append(p)
        return out

    def _rebuild_grid(self) -> None:
        while self.grid.count():
            it = self.grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        items = self._filtered()
        self.grid_hint.setText(f"{len(items)} de {len(getattr(self, '_projects', []))}" if self._filter != "Todos" or self._search else "")
        if not items:
            self.grid_host.hide()
            self.empty.show()
            return
        self.empty.hide()
        self.grid_host.show()
        cols = self._columns()
        for idx, p in enumerate(items):
            card = ProjectCard(p, self.channel_root, self.projectOpened.emit, self.grid_host)
            self.grid.addWidget(card, idx // cols, idx % cols)
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)

    def _columns(self) -> int:
        w = self.width()
        if w >= 1180:
            return 4
        if w >= 920:
            return 3
        if w >= 640:
            return 2
        return 1

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cols = self._columns()
        if getattr(self, "_last_cols", None) != cols:
            self._last_cols = cols
            if hasattr(self, "_projects"):
                self._rebuild_grid()