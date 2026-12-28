"""Sección Previsualización: reproductor del video del episodio y anotaciones con tiempo/zona."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .. import theme
from ..dialogs import confirm, prompt_text
from ..ingest import fmt_duration
from ..media import VideoPlayer
from ..widgets import (
    ClickableFrame, EmptyState, Toast, badge, clear_layout, eyebrow, friendly_date,
    icon_button, icon, make_button, make_search,
)

ANN_KINDS = {
    "correccion": ("Corrección", "#FF9D6C"),
    "visual": ("Visual", "#77AEF5"),
    "audio": ("Audio", "#B9A2F7"),
    "ritmo": ("Ritmo", "#F4A63A"),
    "idea": ("Idea", "#FFD27A"),
    "elogio": ("Elogio", "#62D3A3"),
    "otro": ("Otro", "#9AA3AD"),
}


def ann_time(t: float) -> str:
    m = int(max(0.0, t) // 60)
    s = max(0.0, t) - m * 60
    return f"{m:02d}:{s:04.1f}"


class AnnotationTimeline(QWidget):
    seekRequested = pyqtSignal(float)
    annotationClicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.duration = 0.0
        self.current = 0.0
        self.annotations: list[dict] = []
        self.selected_id = ""
        self.setMouseTracking(True)
        self._hover_id = ""

    def set_state(self, duration: float, current: float, annotations: list[dict], selected_id: str) -> None:
        self.duration = max(0.0, duration or 0.0)
        self.current = current
        self.annotations = annotations
        self.selected_id = selected_id
        self.update()

    def _x(self, t: float) -> float:
        if self.duration <= 0:
            return 12.0
        return 12.0 + (self.width() - 24.0) * max(0.0, min(1.0, t / self.duration))

    def _nearest(self, x: float) -> dict | None:
        best, dist = None, 12.0
        for a in self.annotations:
            d = abs(self._x(a["t"]) - x)
            if d < dist:
                best, dist = a, d
        return best

    def mouseMoveEvent(self, event) -> None:
        a = self._nearest(event.position().x())
        hid = a["id"] if a else ""
        if hid != self._hover_id:
            self._hover_id = hid
            if a:
                txt = (a.get("body") or "")[:80]
                self.setToolTip(f"{ann_time(a['t'])} · {ANN_KINDS.get(a.get('kind'), ('Nota',))[0]}\n{txt}")
            else:
                self.setToolTip("")
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x = event.position().x()
        a = self._nearest(x)
        if a:
            self.annotationClicked.emit(a["id"])
        elif self.duration > 0:
            frac = max(0.0, min(1.0, (x - 12.0) / max(1.0, self.width() - 24.0)))
            self.seekRequested.emit(frac * self.duration)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0E151D"))
        p.drawRoundedRect(QRectF(0, 0, w, h), 10, 10)
        track_y = h / 2 + 5
        left, right = 12.0, w - 12.0
        p.setBrush(QColor("#2A3746"))
        p.drawRoundedRect(QRectF(left, track_y - 2, right - left, 4), 2, 2)
        # progreso
        if self.duration > 0:
            px = self._x(self.current)
            p.setBrush(QColor(theme.AMBER))
            p.drawRoundedRect(QRectF(left, track_y - 2, max(0.0, px - left), 4), 2, 2)
            # playhead
            p.setBrush(QColor(theme.AMBER_BRIGHT))
            p.drawRoundedRect(QRectF(px - 1.2, track_y - 11, 2.4, 22), 1.2, 1.2)
        # marcadores
        for a in self.annotations:
            x = self._x(a["t"])
            color = QColor(ANN_KINDS.get(a.get("kind"), ("", "#9AA3AD"))[1])
            resolved = a.get("status") == "resuelto"
            selected = a["id"] == self.selected_id
            hover = a["id"] == self._hover_id
            c = QColor(color)
            if resolved:
                c.setAlpha(95)
            top = 8 if selected or hover else 17
            p.setPen(QPen(QColor("#0B0F14"), 2))
            p.setBrush(c)
            p.drawEllipse(QPointF(x, track_y - 1), 7.5 if selected else (6.0 if hover else 4.2), 7.5 if selected else (6.0 if hover else 4.2))
            if selected:
                p.setPen(QPen(QColor(theme.AMBER_BRIGHT), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(x, track_y - 1), 10.5, 10.5)
        # etiqueta de tiempo
        p.setPen(QColor(theme.FAINT))
        p.setFont(theme.font(9.5, QFont.Weight.DemiBold))
        p.drawText(QRectF(left, 2, 100, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "00:00")
        if self.duration > 0:
            p.drawText(QRectF(right - 100, 2, 100, 14), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, fmt_duration(self.duration))
        p.end()


class AnnotationCard(QFrame):
    def __init__(self, section: "PreviewSection", ann: dict, selected: bool, parent=None):
        super().__init__(parent)
        self.section = section
        self.ann = ann
        resolved = ann.get("status") == "resuelto"
        color = ANN_KINDS.get(ann.get("kind"), ("Nota", "#9AA3AD"))[1]
        self.setStyleSheet(
            f"QFrame {{ background:{theme.PANEL if not selected else '#182028'};"
            f"border:1px solid {theme.AMBER if selected else theme.BORDER_SOFT};"
            f"border-left:3px solid {color}; border-radius:10px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(11, 9, 8, 9)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        tb = make_button(ann_time(ann["t"]), "play", "ghost", color=color, icon_size=11,
                         on_click=lambda: self.section._seek_annotation(ann["id"]))
        tb.setStyleSheet(
            f"QPushButton {{ color:{color}; background:rgba(255,255,255,0.04); border:none; border-radius:6px;"
            f"padding:3px 7px; font-size:10.5px; font-weight:700; }} QPushButton:hover {{ background:{theme.PANEL_3}; }}"
        )
        top.addWidget(tb)
        kb = QLabel(ANN_KINDS.get(ann.get("kind"), ("Nota", color))[0])
        kb.setStyleSheet(f"color:{color}; font-size:10px; font-weight:700;")
        top.addWidget(kb)
        if resolved:
            rs = QLabel("resuelta")
            rs.setStyleSheet(f"color:{theme.GREEN}; font-size:10px; font-weight:700;")
            top.addWidget(rs)
        top.addStretch(1)
        edit = icon_button("pencil", "Editar anotación", theme.FAINT, 13, lambda: self.section._edit_annotation(ann["id"]))
        edit.setFixedSize(24, 24)
        done = icon_button("refresh" if resolved else "check", "Reabrir" if resolved else "Marcar como resuelta", theme.FAINT, 13,
                           lambda: self.section._toggle_resolved(ann["id"]))
        done.setFixedSize(24, 24)
        dele = icon_button("trash", "Eliminar anotación", theme.FAINT, 13, lambda: self.section._delete_annotation(ann["id"]))
        dele.setFixedSize(24, 24)
        for b in (edit, done, dele):
            b.setStyleSheet(f"QPushButton {{ border:none; background:transparent; padding:2px; }} QPushButton:hover {{ background:{theme.PANEL_3}; }}")
            top.addWidget(b)
        lay.addLayout(top)
        body = QLabel(ann.get("body", ""))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setFont(theme.font(12))
        body.setStyleSheet(f"color:{theme.MUTED if resolved else theme.TEXT};")
        lay.addWidget(body)
        meta_bits = []
        if ann.get("region"):
            r = ann["region"]
            meta_bits.append(f"zona {int(round(r['x'] * 100))} %, {int(round(r['y'] * 100))} % · {int(round(r['w'] * 100))}×{int(round(r['h'] * 100))} %")
        if not meta_bits:
            meta_bits.append("sin zona marcada")
        meta_bits.append(friendly_date(ann.get("created_at")))
        meta = QLabel(" · ".join(meta_bits))
        meta.setStyleSheet(f"color:{theme.FAINT}; font-size:10px;")
        lay.addWidget(meta)


class PreviewSection(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._annotations: list[dict] = []
        self._selected_id: str = ""
        self._pending_region: dict | None = None
        self._player: VideoPlayer | None = None
        self._current_path: str = ""
        self._current_label: str = ""
        self._candidates: list[dict] = []
        self._build()
        self.refresh()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # ------------------------------------------------------------ left
        left = QVBoxLayout()
        left.setSpacing(9)
        top = QHBoxLayout()
        top.setSpacing(8)
        eyebrow("Previsualización del episodio")
        self.source_combo = QComboBox()
        self.source_combo.setMinimumWidth(240)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        top.addWidget(self.source_combo, 1)
        top.addWidget(make_button("Elegir video…", "folder", "outline", color=theme.MUTED, icon_size=14, on_click=self._pick_video))
        top.addWidget(make_button("Abrir carpeta", "external", "ghost", color=theme.MUTED, icon_size=14, on_click=self._open_folder))
        left.addLayout(top)

        self.player_host = QWidget()
        self.player_lay = QVBoxLayout(self.player_host)
        self.player_lay.setContentsMargins(0, 0, 0, 0)
        self.player_lay.setSpacing(0)
        left.addWidget(self.player_host, 1)

        self.player_placeholder = EmptyState(
            "play-circle", "Aún no hay un video exportado para este episodio",
            "Cuando exista un MP4 en export/ (o los Shorts) aparecerá aquí. También puedes elegir un video manualmente para revisarlo y anotarlo.",
            "Elegir video manualmente", "folder", self.player_host)
        self.player_placeholder.actionClicked.connect(self._pick_video)
        self.player_lay.addWidget(self.player_placeholder, 1)

        self.player: VideoPlayer | None = None
        self.error_lbl = QLabel("")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setStyleSheet(
            f"color:{theme.AMBER_BRIGHT}; background:#1B1A12; border:1px solid #4A3C1C; border-radius:8px; padding:7px 10px; font-size:11.5px;"
        )
        self.error_lbl.hide()
        left.addWidget(self.error_lbl)

        self.timeline = AnnotationTimeline()
        self.timeline.seekRequested.connect(self._seek_seconds)
        self.timeline.annotationClicked.connect(self._seek_annotation)
        left.addWidget(self.timeline)
        hint = QLabel("Haz clic en el video para reproducir o pausar y usar los atajos: Espacio o K (play/pausa), ←/→ ±5 s, Shift+←/→ ±30 s, J/L ±10 s, M silenciar, +/− velocidad (0,5×–2×) y 0 para 1×. Los marcadores del timeline representan anotaciones: haz clic en uno para ir a ese instante.")
        hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        hint.setWordWrap(True)
        left.addWidget(hint)
        root.addLayout(left, 1)

        # ----------------------------------------------------------- right
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(326)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(13, 12, 9, 11)
        pl.setSpacing(9)
        head = QHBoxLayout()
        head.addWidget(eyebrow("Anotaciones"))
        head.addStretch(1)
        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        head.addWidget(self.count_lbl)
        pl.addLayout(head)

        # composer
        comp = QFrame()
        comp.setProperty("role", "card-soft")
        cl = QVBoxLayout(comp)
        cl.setContentsMargins(11, 10, 11, 10)
        cl.setSpacing(6)
        crow = QHBoxLayout()
        self.time_live = QLabel("En 00:00.0")
        self.time_live.setFont(theme.font(11, QFont.Weight.Bold))
        self.time_live.setStyleSheet(f"color:{theme.AMBER_BRIGHT};")
        crow.addWidget(self.time_live)
        crow.addStretch(1)
        self.kind_combo = QComboBox()
        for key, (label, _c) in ANN_KINDS.items():
            self.kind_combo.addItem(label, key)
        self.kind_combo.setFixedHeight(28)
        self.kind_combo.setStyleSheet("QComboBox { padding:3px 20px 3px 8px; font-size:11px; border-radius:7px; }")
        crow.addWidget(self.kind_combo)
        cl.addLayout(crow)
        self.composer = QPlainTextEdit()
        self.composer.setPlaceholderText("¿Qué hay que corregir, revisar o mantener en este plano?")
        self.composer.setFixedHeight(64)
        self.composer.setTabChangesFocus(True)
        cl.addWidget(self.composer)
        self.region_lbl = QLabel("Sin zona marcada")
        self.region_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        cl.addWidget(self.region_lbl)
        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.region_btn = make_button("Dibujar zona", "target", "outline", color=theme.MUTED, icon_size=13, checkable=True)
        self.region_btn.setStyleSheet("QPushButton { padding:5px 8px; font-size:11px; }")
        self.region_btn.clicked.connect(self._toggle_region_mode)
        btns.addWidget(self.region_btn)
        self.clear_region_btn = icon_button("x", "Quitar zona marcada", theme.FAINT, 13, self._clear_region)
        self.clear_region_btn.hide()
        btns.addWidget(self.clear_region_btn)
        btns.addStretch(1)
        self.add_btn = make_button("Anotar", "plus", "primary", color="#1A1206", icon_size=13, on_click=self._add_annotation)
        self.add_btn.setStyleSheet("QPushButton { padding:6px 11px; font-size:11.5px; }")
        btns.addWidget(self.add_btn)
        cl.addLayout(btns)
        pl.addWidget(comp)

        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(7)
        self.list_scroll.setWidget(self.host)
        pl.addWidget(self.list_scroll, 1)
        note = QLabel("Las anotaciones se guardan en SQLite y se exportan a la bandeja de OpenCode para que las lea y ejecute.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
        pl.addWidget(note)
        root.addWidget(pane)

    # -------------------------------------------------------------- sources
    def _valid_candidates(self) -> list[dict]:
        out = []
        for c in self.project.get("video_candidates") or []:
            rel = c.get("rel_path", "")
            abs_p = self.service.root / rel
            if rel and abs_p.exists():
                out.append({"label": c.get("label", Path(rel).stem), "path": str(abs_p), "rel": rel,
                            "group": c.get("group", "")})
        return out

    def _display_label(self, c: dict) -> str:
        group = c.get("group")
        if group == "export":
            return f"Export final · {c['label']}"
        if group == "short":
            return c["label"]
        return f"Video elegido · {c['label']}"

    def _resolve_initial_source(self) -> dict | None:
        self._candidates = self._valid_candidates()
        # fuente guardada
        saved = self.store.kv_get(f"preview_video:{self.pid}", None)
        if saved:
            sp = Path(saved)
            if sp.is_file():
                rel = ""
                try:
                    rel = sp.resolve().relative_to(self.service.root.resolve()).as_posix()
                except Exception:
                    rel = ""
                if not any(c["path"] == str(sp) for c in self._candidates):
                    self._candidates.insert(0, {"label": sp.stem, "path": str(sp), "rel": rel, "group": "manual"})
        if not self._candidates:
            return None
        default_rel = self.project.get("export_video") or ""
        if default_rel:
            for c in self._candidates:
                if c.get("rel") == default_rel:
                    return c
        return self._candidates[0]

    def refresh(self) -> None:
        self._annotations = self.store.list_annotations(self.pid)
        chosen = self._resolve_initial_source()
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        for c in self._candidates:
            self.source_combo.addItem(self._display_label(c), c["path"])
        if chosen:
            idx = self.source_combo.findData(chosen["path"])
            self.source_combo.setCurrentIndex(max(0, idx))
        self.source_combo.blockSignals(False)
        # selección inicial: primera anotación abierta con zona; si no, primera abierta; si no, primera
        if not self._selected_id or not any(a["id"] == self._selected_id for a in self._annotations):
            region_open = [a for a in self._annotations if a["status"] != "resuelto" and a.get("region")]
            open_anns = [a for a in self._annotations if a["status"] != "resuelto"]
            pick = (region_open or open_anns or self._annotations)
            self._selected_id = pick[0]["id"] if pick else ""
        if chosen:
            self._load_video(chosen["path"], chosen.get("rel", ""))
        else:
            self._unload_video()
        self._rebuild_annotations()
        self._update_timeline()
        self._update_overlays()

    def _on_source_changed(self, idx: int) -> None:
        path = self.source_combo.itemData(idx)
        if not path:
            return
        c = next((x for x in self._candidates if x["path"] == path), None)
        if not c:
            return
        self.store.kv_set(f"preview_video:{self.pid}", c["path"])
        self._load_video(c["path"], c.get("rel", ""))

    def _pick_video(self) -> None:
        start = str(self.service.root / self.project.get("dir_rel", ""))
        path, _ = QFileDialog.getOpenFileName(self, "Elegir video para previsualizar", start, "Video (*.mp4 *.mov *.mkv *.webm *.m4v)")
        if not path:
            return
        p = Path(path)
        rel = ""
        try:
            rel = p.resolve().relative_to(self.service.root.resolve()).as_posix()
        except Exception:
            rel = ""
        self._candidates = [c for c in self._candidates if c.get("group") != "manual"]
        c = {"label": p.stem, "path": str(p), "rel": rel, "group": "manual"}
        self._candidates.insert(0, c)
        self.source_combo.blockSignals(True)
        self.source_combo.insertItem(0, self._display_label(c), c["path"])
        self.source_combo.setCurrentIndex(0)
        self.source_combo.blockSignals(False)
        self.store.kv_set(f"preview_video:{self.pid}", c["path"])
        self._load_video(c["path"], rel)
        Toast.show(self, f"Video cargado · {p.name}")

    def _open_folder(self) -> None:
        from ..widgets import pixmap  # noqa
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        if self._current_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self._current_path).parent)))
        else:
            d = self.service.root / self.project.get("dir_rel", "") / "export"
            if d.is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _unload_video(self) -> None:
        if self.player is not None:
            try:
                self.player.unload()
                self.player.setParent(None)
                self.player.deleteLater()
            except Exception:
                pass
            self.player = None
        self._current_path = ""
        self.player_placeholder.show()
        self.timeline.duration = 0.0
        self.timeline.update()
        self.error_lbl.hide()
        self.region_btn.setEnabled(False)
        self.region_btn.setChecked(False)

    def _thumbnail_pixmap(self) -> QPixmap | None:
        rel = self.project.get("thumbnail") or ""
        p = self.service.root / rel if rel else None
        if p and p.is_file():
            pm = QPixmap(str(p))
            if not pm.isNull():
                return pm
        return None

    def _load_video(self, path: str, rel: str = "") -> None:
        if self.player is None:
            self.player_placeholder.hide()
            self.player = VideoPlayer(self.player_host)
            self.player.setMinimumHeight(380)
            self.player.surfaceClicked.connect(self.player.toggle_play)
            self.player.errorOccurred.connect(self._on_player_error)
            self.player.regionDrawn.connect(self._on_region_drawn)
            self.player.positionChanged.connect(self._on_position)
            self.player.durationChanged.connect(self._on_duration)
            self.player_lay.addWidget(self.player, 1)
        self._current_path = path
        self.error_lbl.hide()
        self.region_btn.setEnabled(True)
        self.player.load(path, self._thumbnail_pixmap())
        self._pending_region = None
        self._update_region_label()
        self.player.set_region_mode(False)
        self.region_btn.setChecked(False)
        self._update_timeline()
        self._update_overlays()
        # al cargar, si hay anotación seleccionada, posicionar en su tiempo
        sel = self._selected_ann()
        if sel:
            QTimer.singleShot(400, lambda: self.player and self.player.set_position_seconds(sel["t"]))

    def _on_player_error(self, msg: str) -> None:
        self.error_lbl.setText("No se pudo reproducir el video con el backend multimedia: " + msg +
                               "  ·  Puedes abrirlo con un reproductor externo desde el menú de la carpeta.")
        self.error_lbl.show()

    # ----------------------------------------------------------- playback
    def _on_duration(self, dur: float) -> None:
        self._update_timeline()

    def _on_position(self, pos: float) -> None:
        self.time_live.setText(f"En {ann_time(pos)}")
        self._update_timeline()
        self._update_overlays()

    def _seek_seconds(self, seconds: float) -> None:
        if self.player:
            self.player.set_position_seconds(seconds)
            self._update_timeline()

    def _selected_ann(self) -> dict | None:
        return next((a for a in self._annotations if a["id"] == self._selected_id), None)

    def _update_timeline(self) -> None:
        dur = self.player.duration_seconds() if self.player else 0.0
        cur = self.player.current_seconds() if self.player else 0.0
        self.timeline.set_state(dur, cur, self._annotations, self._selected_id)

    def _update_overlays(self) -> None:
        if not self.player:
            return
        cur = self.player.current_seconds()
        overlays = []
        for a in self._annotations:
            r = a.get("region")
            if not r:
                continue
            selected = a["id"] == self._selected_id
            if selected or abs(cur - float(a.get("t", 0))) <= 1.25:
                color = ANN_KINDS.get(a.get("kind"), ("", "#77AEF5"))[1]
                overlays.append({
                    "rect": r, "color": color, "selected": selected,
                    "resolved": a.get("status") == "resuelto",
                    "label": f"{ANN_KINDS.get(a.get('kind'), ('Nota', color))[0]} · {ann_time(a['t'])}",
                })
        self.player.surface.set_overlays(overlays)

    # --------------------------------------------------------- annotations
    def _rebuild_annotations(self) -> None:
        clear_layout(self.list_lay)
        anns = sorted(self._annotations, key=lambda a: (float(a["t"]), a.get("created_at", "")))
        open_n = sum(1 for a in anns if a["status"] != "resuelto")
        self.count_lbl.setText(f"{open_n} abiertas · {len(anns)}")
        if not anns:
            empty = QWidget()
            el = QVBoxLayout(empty)
            el.setContentsMargins(8, 24, 8, 24)
            el.setSpacing(6)
            el.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
            ic = QLabel()
            from ..widgets import pixmap
            ic.setPixmap(pixmap("message", theme.FAINT, 26))
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            el.addWidget(ic)
            t = QLabel("Sin anotaciones todavía")
            t.setFixedWidth(260)
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px; font-weight:600;")
            el.addWidget(t)
            hint = QLabel("Reproduce o pausa el video en el instante que quieras señalar, escribe tu nota y pulsa «Anotar». "
                          "También puedes dibujar una zona sobre el fotograma para señalar un rótulo, un crédito o un encuadre.")
            hint.setWordWrap(True)
            hint.setFixedWidth(270)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
            el.addWidget(hint)
            self.list_lay.addWidget(empty)
            self.list_lay.addStretch(1)
            return
        for a in anns:
            self.list_lay.addWidget(AnnotationCard(self, a, a["id"] == self._selected_id, self.host))
        self.list_lay.addStretch(1)

    def _refresh_annotations(self, selected_id: str | None = None, rebuild: bool = True) -> None:
        self._annotations = self.store.list_annotations(self.pid)
        if selected_id is not None:
            self._selected_id = selected_id
        if rebuild:
            self._rebuild_annotations()
        self._update_timeline()
        self._update_overlays()

    def _add_annotation(self) -> None:
        body = self.composer.toPlainText().strip()
        if not body:
            self.composer.setFocus()
            Toast.show(self, "Escribe primero la anotación.", "info")
            return
        t = self.player.current_seconds() if self.player and self.player.duration_seconds() > 0 else 0.0
        kind = self.kind_combo.currentData() or "correccion"
        ann = self.service.add_annotation(project_id=self.pid, t=round(t, 2), body=body, kind=kind, region=self._pending_region)
        self.composer.clear()
        self._pending_region = None
        self._update_region_label()
        if self.player:
            self.player.set_region_mode(False)
            self.player.surface.clear_pending()
        self.region_btn.setChecked(False)
        self._refresh_annotations(selected_id=ann["id"])
        Toast.show(self, f"Anotación guardada en {ann_time(t)} · exportada a OpenCode")

    def _seek_annotation(self, aid: str) -> None:
        a = next((x for x in self._annotations if x["id"] == aid), None)
        if not a:
            return
        self._selected_id = aid
        if self.player:
            if not self.player.duration_seconds():
                pass
            self.player.set_position_seconds(float(a["t"]))
        self._refresh_annotations(selected_id=aid)
        self._update_overlays()

    def _edit_annotation(self, aid: str) -> None:
        a = next((x for x in self._annotations if x["id"] == aid), None)
        if not a:
            return
        text = prompt_text(self, "Editar anotación", f"Instante {ann_time(a['t'])} · el cambio se guarda en SQLite y en la bandeja de OpenCode.",
                           a["body"], "Anotación", save_text="Guardar anotación")
        if text:
            self.service.update_annotation(aid, body=text)
            self._refresh_annotations(selected_id=aid)
            Toast.show(self, "Anotación actualizada")

    def _toggle_resolved(self, aid: str) -> None:
        a = next((x for x in self._annotations if x["id"] == aid), None)
        if not a:
            return
        new = "abierto" if a["status"] == "resuelto" else "resuelto"
        self.service.update_annotation(aid, status=new)
        self._refresh_annotations(selected_id=aid)
        Toast.show(self, "Anotación marcada como resuelta" if new == "resuelto" else "Anotación reabierta")

    def _delete_annotation(self, aid: str) -> None:
        if confirm(self, "Eliminar anotación", "La anotación se eliminará de SQLite y de la bandeja de OpenCode. Esta acción no se puede deshacer.",
                   "Eliminar", danger=True):
            self.service.delete_annotation(aid)
            self._selected_id = ""
            self.refresh()
            Toast.show(self, "Anotación eliminada")

    # --------------------------------------------------------------- region
    def _toggle_region_mode(self, checked: bool) -> None:
        if not self.player or not self.player.duration_seconds():
            self.region_btn.setChecked(False)
            if not self.player:
                return
        if self.player:
            if checked:
                self.player.pause()
            self.player.set_region_mode(checked)
        if checked:
            Toast.show(self, "Arrastra sobre el fotograma para marcar una zona.", "info", 3200)

    def _on_region_drawn(self, region: dict) -> None:
        self._pending_region = region
        self.region_btn.setChecked(False)
        if self.player:
            self.player.set_region_mode(False)
        self._update_region_label()
        Toast.show(self, "Zona marcada · pulsa «Anotar» para guardarla con tu nota.")

    def _clear_region(self) -> None:
        self._pending_region = None
        if self.player:
            self.player.surface.clear_pending()
        self._update_region_label()

    def _update_region_label(self) -> None:
        if self._pending_region:
            r = self._pending_region
            self.region_lbl.setText(
                f"Zona marcada: x {int(round(r['x'] * 100))} % · y {int(round(r['y'] * 100))} % · "
                f"{int(round(r['w'] * 100))} × {int(round(r['h'] * 100))} % del cuadro"
            )
            self.region_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:10.5px; font-weight:600;")
            self.clear_region_btn.show()
        else:
            self.region_lbl.setText("Sin zona marcada")
            self.region_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px;")
            self.clear_region_btn.hide()

    def stop(self) -> None:
        if self.player:
            try:
                self.player.pause()
                self.player.set_region_mode(False)
            except Exception:
                pass