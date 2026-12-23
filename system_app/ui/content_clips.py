"""Vistas de Contenido: Clips de video y Clips de voz."""
from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import theme
from ..comments_panel import CommentsPanel
from ..dialogs import confirm
from ..ingest import fmt_duration, human_size
from ..media import AudioPlayer, VideoPlayer, compute_peaks
from ..async_tasks import run_async
from ..poster import clip_poster, clip_poster_path
from ..widgets import (
    ClickableFrame, ElidedLabel, EmptyState, Toast, badge, clear_layout, eyebrow, hline,
    icon_button, icon, label, make_button, make_combo, make_search, status_tone,
)
from .content_common import (
    MetaGrid, card_frame, channel_label, copy_text, detail_scroll, edit_asset_dialog,
    human_bps, open_local, open_url,
)
from .versions import VersionHistoryDialog


def clip_row_title(asset: dict) -> str:
    if asset.get("is_own"):
        stem = Path(asset.get("rel_path", "")).stem
        m = re.search(r"(c\d+[a-z]?_\d+)$", stem)
        if m:
            return f"Animación · {m.group(1)}"
        return stem.replace("ep0", "EP0").replace("_", " ")[:44]
    return asset.get("title") or Path(asset.get("rel_path", "")).stem


def origin_tone(asset: dict) -> str:
    return {"own": "amber", "external": "blue", "archive": "purple"}.get(asset.get("origin"), "muted")


class ClipRow(ClickableFrame):
    def __init__(self, asset: dict, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self.asset = asset
        self._on_click = on_click
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(9)
        tile = QLabel()
        tile.setFixedSize(44, 36)
        tone = origin_tone(asset)
        col = {"amber": theme.AMBER, "blue": theme.BLUE, "purple": theme.PURPLE}.get(tone, theme.MUTED)
        tile.setStyleSheet(
            f"background-color: rgba(255,255,255,0.035); border:1px solid {theme.BORDER_SOFT}; border-radius:8px;"
        )
        tile.setPixmap(icon_like_pixmap("film", col, 18))
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)
        col_l = QVBoxLayout()
        col_l.setSpacing(2)
        title = ElidedLabel(clip_row_title(asset))
        title.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        col_l.addWidget(title)
        med = asset.get("media") or {}
        creator = asset.get("creator") or "—"
        sub_text = f"{creator} · {med.get('duration') or fmt_duration(med.get('duration_s'))}"
        sub = ElidedLabel(sub_text)
        sub.setFont(theme.font(11))
        sub.setStyleSheet(f"color:{theme.MUTED};")
        col_l.addWidget(sub)
        lay.addLayout(col_l, 1)
        right = QVBoxLayout()
        right.setSpacing(4)
        orig = {"own": "Propia", "external": "Externa", "archive": "Archivo"}.get(asset.get("origin"), "—")
        right.addWidget(badge(orig, tone, 9, "2px 6px"), 0, Qt.AlignmentFlag.AlignRight)
        res = f"{med.get('height')}p" if med.get("height") else ""
        if res:
            rl = QLabel(res)
            rl.setStyleSheet(f"color:{theme.FAINT}; font-size:10px;")
            rl.setAlignment(Qt.AlignmentFlag.AlignRight)
            right.addWidget(rl)
        lay.addLayout(right)
        self.clicked.connect(lambda: self._on_click(self.asset))


def icon_like_pixmap(name: str, color: str, size: int) -> QPixmap:
    from ..icons import pixmap
    return pixmap(name, color, size)


class ClipView(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._assets: list[dict] = []
        self._filtered: list[dict] = []
        self._rows: dict[str, ClipRow] = {}
        self._current: dict | None = None
        self._limit = 40
        self._player: VideoPlayer | None = None
        self._build()
        self.refresh(reset_selection=True)

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # ---------------------------------------------------------- list pane
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(292)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 8, 10)
        pl.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(eyebrow("Materia prima"))
        head.addStretch(1)
        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        head.addWidget(self.count_lbl)
        pl.addLayout(head)
        self.search = make_search("Buscar clip, autor, archivo…")
        self.search.textChanged.connect(self._on_search)
        pl.addWidget(self.search)
        self.filter = make_combo(["Todos los orígenes", "Solo creación propia", "Material externo", "Archivo · imagen animada"])
        self.filter.currentIndexChanged.connect(self._on_search)
        pl.addWidget(self.filter)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(3)
        self.scroll.setWidget(self.host)
        pl.addWidget(self.scroll, 1)
        self.more_btn = make_button("Mostrar más clips", "chevron-down", "ghost", color=theme.AMBER_BRIGHT, on_click=self._more)
        self.more_btn.hide()
        pl.addWidget(self.more_btn)
        root.addWidget(pane)

        # ------------------------------------------------------------ detail
        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        root.addWidget(self.detail_host, 1)

        # --------------------------------------------------------- comments
        self.comments = CommentsPanel(self.service, self.pid, "content", target_type="asset",
                                      target_id="", target_label="Selecciona un clip")
        self.comments.setFixedWidth(286)
        root.addWidget(self.comments)

    # ---------------------------------------------------------------- data
    def refresh(self, reset_selection: bool = False, keep_id: str | None = None) -> None:
        self._assets = self.store.get_assets(self.pid, "clip")
        self._on_search(reset_limit=True)
        if keep_id:
            aid = keep_id
        elif reset_selection or not self._current:
            aid = self._assets[0]["id"] if self._assets else ""
        else:
            aid = self._current["id"]
        if aid:
            asset = next((a for a in self._assets if a["id"] == aid), None)
            if asset:
                self._select(asset)
                return
        if not self._assets:
            self._show_empty()

    def _on_search(self, *_args, reset_limit: bool = False) -> None:
        if reset_limit:
            self._limit = 40
        q = self.search.text().strip().lower()
        idx = self.filter.currentIndex()
        out = []
        for a in self._assets:
            if idx == 1 and a.get("origin") != "own":
                continue
            if idx == 2 and a.get("origin") != "external":
                continue
            if idx == 3 and a.get("origin") != "archive":
                continue
            if q:
                hay = " ".join(str(a.get(k, "")) for k in ("title", "creator", "rel_path", "description", "source", "chapter_hint", "credit_line")).lower()
                if q not in hay:
                    continue
            out.append(a)
        self._filtered = out
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        clear_layout(self.list_lay)
        self._rows = {}
        shown = self._filtered[: self._limit]
        self.count_lbl.setText(f"{len(self._filtered)} de {len(self._assets)}" if len(self._filtered) != len(self._assets) else f"{len(self._assets)} clips")
        if not shown:
            e = QLabel("Sin clips que coincidan con el filtro.")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:28px 8px;")
            self.list_lay.addWidget(e)
        for a in shown:
            row = ClipRow(a, self._select, self.host)
            row.set_selected(bool(self._current and self._current["id"] == a["id"]))
            self._rows[a["id"]] = row
            self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)
        remaining = len(self._filtered) - len(shown)
        if remaining > 0:
            self.more_btn.setText(f"Mostrar más ({remaining} restantes)")
            self.more_btn.show()
        else:
            self.more_btn.hide()

    def _more(self) -> None:
        self._limit += 40
        self._rebuild_rows()

    def _update_selected(self) -> None:
        for aid, row in self._rows.items():
            row.set_selected(bool(self._current and aid == self._current["id"]))

    # -------------------------------------------------------------- detail
    def _stop_media(self) -> None:
        if self._player is not None:
            try:
                self._player.shutdown()
            except Exception:
                pass
            self._player = None

    def _clear_detail(self) -> None:
        self._stop_media()
        self._poster_token = getattr(self, "_poster_token", 0) + 1
        self._detail_token = getattr(self, "_detail_token", 0) + 1
        clear_layout(self.detail_lay)

    def _show_empty(self) -> None:
        self._clear_detail()
        self._current = None
        self.comments.set_target("section", "section", "Sección completa")
        empty = EmptyState("film", "Sin clips de video en este proyecto",
                           "Cuando existan clips en Videos/ o Imagenes/ del episodio, se indexarán aquí con todos sus metadatos.",
                           parent=self.detail_host)
        self.detail_lay.addWidget(empty, 1)

    def _select(self, asset: dict) -> None:
        self._current = asset
        self._update_selected()
        self._clear_detail()
        self.comments.set_target("asset", asset["id"], f"Clip · {clip_row_title(asset)}")
        self._build_detail(asset)

    def _build_detail(self, a: dict) -> None:
        host = QWidget()
        scroll = detail_scroll(host)
        med = a.get("media") or {}
        is_own = bool(a.get("is_own"))
        v = host.layout()

        # cabecera
        b_row = QHBoxLayout()
        b_row.setSpacing(6)
        b_row.addWidget(badge(a.get("origin_label") or "Clip", origin_tone(a), 10))
        if med.get("duration") or med.get("duration_s"):
            b_row.addWidget(badge(fmt_duration(med.get("duration_s")), "dark", 10))
        if med.get("height"):
            b_row.addWidget(badge(f"{med.get('width')}×{med.get('height')}", "dark", 10))
        if a.get("chapter_hint"):
            b_row.addWidget(badge(a["chapter_hint"], "muted", 10))
        b_row.addStretch(1)
        v.addLayout(b_row)

        if is_own:
            title_text = f"Animación propia · {a.get('chapter_hint') or 'MERIDIANO'}"
            sub_text = Path(a.get("rel_path", "")).name
        else:
            title_text = a.get("title") or "Clip sin título"
            sub_text = a.get("credit_line") or Path(a.get("rel_path", "")).name
        t = QLabel(title_text)
        t.setFont(theme.display_font(23, QFont.Weight.DemiBold))
        t.setWordWrap(True)
        v.addWidget(t)
        st = QLabel(sub_text)
        st.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        st.setWordWrap(True)
        st.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(st)

        # acciones
        actions = QHBoxLayout()
        actions.setSpacing(7)
        actions.addWidget(make_button("Editar metadatos", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14,
                                      on_click=lambda: edit_asset_dialog(self, self.service, a, "clip", lambda aid: self.refresh(keep_id=aid))))
        actions.addWidget(make_button("Versiones", "history", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self._open_versions(a)))
        actions.addWidget(make_button("Abrir archivo", "external", "ghost", color=theme.MUTED, icon_size=14, on_click=lambda: self._open_file(a)))
        actions.addWidget(icon_button("folder", "Abrir carpeta del clip", theme.MUTED, 15, lambda: self._open_folder(a)))
        if a.get("source", "").startswith("http"):
            actions.addWidget(icon_button("link", "Abrir fuente original", theme.MUTED, 15, lambda: open_url(a["source"])))
        attr = a.get("attribution_text") or a.get("credit_line") or ""
        if attr:
            actions.addWidget(icon_button("copy", "Copiar cita / atribución", theme.MUTED, 15, lambda: copy_text(self, attr, "Cita copiada al portapapeles")))
        if a.get("_overrides"):
            actions.addWidget(icon_button("refresh", "Restablecer metadatos originales", theme.FAINT, 14, lambda: self._reset_overrides(a)))
        actions.addStretch(1)
        v.addLayout(actions)

        # Reproductor: se monta en el siguiente ciclo del event loop para que el clic
        # pinte la ficha al instante (la primera inicialización de QMediaPlayer tarda ~0.3 s).
        player_host = QFrame()
        player_host.setMinimumHeight(336)
        player_host.setMaximumHeight(388)
        player_host.setStyleSheet(
            f"QFrame {{ background:#05080B; border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}"
        )
        host_lay = QVBoxLayout(player_host)
        host_lay.setContentsMargins(0, 0, 0, 0)
        host_lay.setSpacing(0)
        v.addWidget(player_host)
        mount_token = getattr(self, "_detail_token", 0)
        aid = a["id"]

        def _mount_player() -> None:
            if mount_token != getattr(self, "_detail_token", -1):
                return
            if not self._current or self._current.get("id") != aid:
                return
            try:
                player = VideoPlayer(player_host)
            except RuntimeError:
                return
            self._player = player
            player.setMinimumHeight(336)
            player.setMaximumHeight(388)
            host_lay.addWidget(player)
            # Póster: si ya está en caché se usa al instante; si no, se extrae en segundo plano
            # (mientras tanto se muestra la miniatura del proyecto como respaldo).
            poster_path = clip_poster_path(self.service, a["rel_path"], a["abs_path"])
            poster = QPixmap(str(poster_path)) if poster_path else None
            if poster is None:
                thumb_rel = (self.project or {}).get("thumbnail") or ""
                tp = self.service.root / thumb_rel if thumb_rel else None
                if tp is not None and tp.is_file():
                    poster = QPixmap(str(tp))
            player.load(a["abs_path"], poster)
            if poster_path is None:
                self._poster_token = getattr(self, "_poster_token", 0) + 1
                token = self._poster_token

                def _poster_done(path_obj) -> None:
                    if token != getattr(self, "_poster_token", -1):
                        return
                    if not self._current or self._current.get("id") != aid or self._player is None:
                        return
                    if path_obj:
                        try:
                            pm = QPixmap(str(path_obj))
                            if not pm.isNull():
                                self._player.surface.set_placeholder(pm)
                        except RuntimeError:
                            pass

                run_async(clip_poster, self.service, a["rel_path"], a["abs_path"], med.get("duration_s"), on_done=_poster_done)
            player.errorOccurred.connect(lambda msg: Toast.show(self, f"Vista previa no disponible: {msg}", "info", 3800))
            player.surfaceClicked.connect(player.toggle_play)

        QTimer.singleShot(0, _mount_player)

        # descripción / procedencia
        if is_own:
            card, cl = card_frame()
            cl.addWidget(eyebrow("Sobre esta creación"))
            dl = QLabel(a.get("description") or "Sin descripción. Puedes añadirla desde «Editar metadatos».")
            dl.setWordWrap(True)
            dl.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
            dl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cl.addWidget(dl)
            cl.addWidget(MetaGrid([
                ("Creador", a.get("creator") or "MERIDIANO"),
                ("Fecha de creación", a.get("date") or (med.get("created_at") or "")[:10]),
                ("Origen", a.get("origin_label") or "Creación propia"),
                ("Licencia", a.get("license") or "—"),
            ]))
            v.addWidget(card)
        else:
            card, cl = card_frame()
            ch = QHBoxLayout()
            ch.addWidget(eyebrow("Procedencia y atribución"))
            ch.addStretch(1)
            attr = a.get("attribution_text") or a.get("credit_line") or ""
            if attr:
                cb = make_button("Copiar cita", "copy", "ghost", color=theme.MUTED, icon_size=13,
                                 on_click=lambda: copy_text(self, attr, "Cita copiada al portapapeles"))
                cb.setStyleSheet("QPushButton { padding:4px 8px; font-size:11px; }")
                ch.addWidget(cb)
            cl.addLayout(ch)
            items = [
                ("Creador / Autor", a.get("creator") or "—"),
                ("Fuente / URL", a.get("source") or "—"),
                ("Licencia", a.get("license") or "—"),
                ("Fecha de consulta", a.get("date") or "—"),
                ("Crédito en pantalla", a.get("credit_line") or "—"),
                ("Cambios", a.get("changes") or "—"),
            ]
            if a.get("description"):
                items.append(("Descripción", a["description"]))
            if a.get("attribution_text"):
                items.append(("Cita sugerida", a["attribution_text"]))
            if a.get("receipt"):
                items.append(("Comprobante", a["receipt"]))
            cl.addWidget(MetaGrid(items, columns=1))
            v.addWidget(card)

        # ficha técnica
        card, cl = card_frame()
        cl.addWidget(eyebrow("Ficha técnica · todos los metadatos del archivo"))
        tech = [
            ("Duración", f"{fmt_duration(med.get('duration_s'))} ({med.get('duration_s', '—')} s)"),
            ("Formato", a.get("format_summary") or "—"),
            ("Resolución", f"{med.get('width', '—')} × {med.get('height', '—')} px"),
            ("Cuadros / s", f"{med.get('fps', '—')} fps" if med.get("fps") else "—"),
            ("Códec de video", (med.get("video_codec") or "—").upper()),
            ("Códec de audio", (med.get("audio_codec") or "sin audio").upper()),
            ("Frecuencia de audio", f"{med.get('sample_rate')} Hz" if med.get("sample_rate") else "—"),
            ("Canales", channel_label(med.get("channels")) if med.get("audio_codec") else "—"),
            ("Bitrate", human_bps(med.get("bitrate_kbps"))),
            ("Tamaño", f"{med.get('size_human') or human_size(med.get('size_bytes'))} ({med.get('size_bytes', 0):,} bytes)".replace(",", ".")),
            ("Contenedor / formato", med.get("container") or "—"),
            ("Píxel format", med.get("pix_fmt") or "—"),
            ("Creado", med.get("created_at") or "—"),
            ("Archivo", a.get("rel_path") or "—"),
        ]
        if a.get("notes"):
            tech.append(("Notas", a["notes"]))
        cl.addWidget(MetaGrid(tech, columns=2))
        v.addWidget(card)
        v.addStretch(1)
        self.detail_lay.addWidget(scroll)

    def _open_versions(self, a: dict) -> None:
        dlg = VersionHistoryDialog(self, self.service, a["rel_path"], self.pid, a["id"],
                                   title=f"Versiones · {clip_row_title(a)}",
                                   on_restore=lambda: self.refresh(keep_id=a["id"]))
        dlg.exec()

    def _open_file(self, a: dict) -> None:
        if not open_local(a["abs_path"]):
            Toast.show(self, "El archivo no está disponible en disco.", "error")

    def _open_folder(self, a: dict) -> None:
        p = Path(a["abs_path"]).parent
        if not open_local(p):
            Toast.show(self, "La carpeta no está disponible.", "error")

    def _reset_overrides(self, a: dict) -> None:
        if confirm(self, "Restablecer metadatos", "Se eliminarán los cambios manuales de metadatos de este clip y volverán los valores leídos del archivo y su sidecar.",
                   "Restablecer", danger=False):
            self.service.reset_asset_overrides(a["id"])
            self.comments.commentsChanged.emit()
            self.refresh(keep_id=a["id"])
            Toast.show(self, "Metadatos originales restablecidos")

    def stop(self) -> None:
        # invalida cualquier montaje diferido del reproductor si salimos de la sección
        self._detail_token = getattr(self, "_detail_token", 0) + 1
        self._stop_media()


class VoiceRow(ClickableFrame):
    def __init__(self, asset: dict, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self.asset = asset
        self._on_click = on_click
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(9)
        tile = QLabel()
        tile.setFixedSize(36, 36)
        tile.setStyleSheet(f"background:rgba(244,166,58,0.10); border:1px solid rgba(244,166,58,0.22); border-radius:9px;")
        tile.setPixmap(icon_like_pixmap("mic", theme.AMBER, 16))
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)
        c = QVBoxLayout()
        c.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(5)
        bid = QLabel(asset.get("beat_id") or "")
        bid.setFont(theme.font(12.5, QFont.Weight.Bold))
        bid.setStyleSheet(f"color:{theme.TEXT};")
        top.addWidget(bid)
        dur = QLabel(fmt_duration((asset.get("media") or {}).get("duration_s")))
        dur.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:11px; font-weight:600;")
        top.addStretch(1)
        top.addWidget(dur)
        c.addLayout(top)
        ch = ElidedLabel(asset.get("chapter_title") or asset.get("chapter") or "—")
        ch.setFont(theme.font(11))
        ch.setStyleSheet(f"color:{theme.MUTED};")
        c.addWidget(ch)
        snippet = ElidedLabel(f"{(asset.get('text') or '').strip()}")
        snippet.setFont(theme.font(10.5))
        snippet.setStyleSheet(f"color:{theme.FAINT};")
        c.addWidget(snippet)
        lay.addLayout(c, 1)
        self.clicked.connect(lambda: self._on_click(self.asset))


class VoiceView(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._assets: list[dict] = []
        self._filtered: list[dict] = []
        self._rows: dict[str, VoiceRow] = {}
        self._current: dict | None = None
        self._limit = 40
        self._audio: AudioPlayer | None = None
        self._chapters: list[str] = []
        self._build()
        self.refresh(reset_selection=True)

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(292)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 8, 10)
        pl.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(eyebrow("El Cronista · Qwen3-TTS"))
        head.addStretch(1)
        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        head.addWidget(self.count_lbl)
        pl.addLayout(head)
        self.search = make_search("Buscar beat, texto, capítulo…")
        self.search.textChanged.connect(self._on_search)
        pl.addWidget(self.search)
        self.filter = make_combo(["Todos los capítulos"])
        self.filter.currentIndexChanged.connect(self._on_search)
        pl.addWidget(self.filter)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 2, 4, 4)
        self.list_lay.setSpacing(3)
        self.scroll.setWidget(self.host)
        pl.addWidget(self.scroll, 1)
        self.more_btn = make_button("Mostrar más clips de voz", "chevron-down", "ghost", color=theme.AMBER_BRIGHT, on_click=self._more)
        self.more_btn.hide()
        pl.addWidget(self.more_btn)
        root.addWidget(pane)

        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        root.addWidget(self.detail_host, 1)

        self.comments = CommentsPanel(self.service, self.pid, "content", target_type="asset",
                                      target_id="", target_label="Selecciona un clip de voz")
        self.comments.setFixedWidth(286)
        root.addWidget(self.comments)

    def refresh(self, reset_selection: bool = False, keep_id: str | None = None) -> None:
        self._assets = self.store.get_assets(self.pid, "voice")
        chapters = []
        for a in self._assets:
            label = a.get("chapter_title") or a.get("chapter") or "Sin capítulo"
            if label not in chapters:
                chapters.append(label)
        self._chapters = chapters
        self.filter.blockSignals(True)
        current = self.filter.currentText()
        self.filter.clear()
        self.filter.addItem("Todos los capítulos")
        for c in chapters:
            self.filter.addItem(c)
        idx = self.filter.findText(current)
        self.filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.filter.blockSignals(False)
        self._on_search(reset_limit=True)
        if keep_id:
            aid = keep_id
        elif reset_selection or not self._current:
            aid = self._assets[0]["id"] if self._assets else ""
        else:
            aid = self._current["id"]
        asset = next((a for a in self._assets if a["id"] == aid), None)
        if asset:
            self._select(asset)
        elif not self._assets:
            self._show_empty()

    def _on_search(self, *_args, reset_limit: bool = False) -> None:
        if reset_limit:
            self._limit = 40
        q = self.search.text().strip().lower()
        chap = self.filter.currentText() if self.filter.count() else "Todos los capítulos"
        out = []
        for a in self._assets:
            if chap and chap != "Todos los capítulos" and (a.get("chapter_title") or a.get("chapter") or "Sin capítulo") != chap:
                continue
            if q:
                hay = " ".join(str(a.get(k, "")) for k in ("beat_id", "title", "chapter_title", "text", "tts_text", "engine", "rel_path")).lower()
                if q not in hay:
                    continue
            out.append(a)
        self._filtered = out
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        clear_layout(self.list_lay)
        self._rows = {}
        shown = self._filtered[: self._limit]
        self.count_lbl.setText(f"{len(self._filtered)} de {len(self._assets)}" if len(self._filtered) != len(self._assets) else f"{len(self._assets)} clips de voz")
        if not showed_rows(shown):
            e = QLabel("Sin clips de voz que coincidan.")
            e.setWordWrap(True)
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:28px 8px;")
            self.list_lay.addWidget(e)
        for a in shown:
            row = VoiceRow(a, self._select, self.host)
            row.set_selected(bool(self._current and self._current["id"] == a["id"]))
            self._rows[a["id"]] = row
            self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)
        remaining = len(self._filtered) - len(shown)
        if remaining > 0:
            self.more_btn.setText(f"Mostrar más ({remaining} restantes)")
            self.more_btn.show()
        else:
            self.more_btn.hide()

    def _more(self) -> None:
        self._limit += 40
        self._rebuild_rows()

    def _update_selected(self) -> None:
        for aid, row in self._rows.items():
            row.set_selected(bool(self._current and aid == self._current["id"]))

    def _stop_audio(self) -> None:
        if self._audio is not None:
            try:
                self._audio.stop()
                self._audio.player.setSource(__import__("PyQt6.QtCore", fromlist=["QUrl"]).QUrl())
            except Exception:
                pass
            self._audio = None

    def _clear_detail(self) -> None:
        self._stop_audio()
        clear_layout(self.detail_lay)

    def _show_empty(self) -> None:
        self._clear_detail()
        self._current = None
        self.comments.set_target("section", "section", "Sección completa")
        empty = EmptyState("mic", "Sin clips de voz todavía",
                           "Los WAV generados con Qwen3-TTS en audio/voz/ del episodio aparecerán aquí con su texto, manifiesto y ficha técnica.",
                           parent=self.detail_host)
        self.detail_lay.addWidget(empty, 1)

    def _select(self, asset: dict) -> None:
        self._current = asset
        self._update_selected()
        self._clear_detail()
        self.comments.set_target("asset", asset["id"], f"Voz · {asset.get('beat_id', 'clip')} · {asset.get('chapter_title', '')[:32]}")
        self._build_detail(asset)

    def _build_detail(self, a: dict) -> None:
        host = QWidget()
        scroll = detail_scroll(host)
        v = host.layout()
        med = a.get("media") or {}
        b_row = QHBoxLayout()
        b_row.setSpacing(6)
        b_row.addWidget(badge(a.get("beat_id") or "voz", "amber", 10))
        if a.get("chapter_title"):
            b_row.addWidget(badge(a["chapter_title"], "dark", 10))
        b_row.addWidget(badge(fmt_duration(med.get("duration_s")), "dark", 10))
        if a.get("words"):
            b_row.addWidget(badge(f"{a['words']} palabras", "muted", 10))
        b_row.addStretch(1)
        v.addLayout(b_row)

        t = QLabel(f"{a.get('beat_id', '')} · {a.get('chapter_title') or 'Clip de voz'}")
        t.setFont(theme.display_font(23, QFont.Weight.DemiBold))
        t.setWordWrap(True)
        v.addWidget(t)
        st = QLabel(f"El Cronista · {a.get('engine') or 'Qwen3-TTS'} · {Path(a.get('rel_path', '')).name}")
        st.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        v.addWidget(st)

        actions = QHBoxLayout()
        actions.setSpacing(7)
        actions.addWidget(make_button("Editar metadatos", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14,
                                      on_click=lambda: edit_asset_dialog(self, self.service, a, "voice", lambda aid: self.refresh(keep_id=aid))))
        actions.addWidget(make_button("Versiones", "history", "ghost", color=theme.MUTED, icon_size=14,
                                      on_click=lambda: self._open_versions(a)))
        actions.addWidget(make_button("Abrir WAV", "external", "ghost", color=theme.MUTED, icon_size=14,
                                      on_click=lambda: self._open_file(a)))
        actions.addWidget(icon_button("copy", "Copiar texto narrado", theme.MUTED, 15, lambda: copy_text(self, a.get("text", ""), "Texto narrado copiado")))
        if a.get("_overrides"):
            actions.addWidget(icon_button("refresh", "Restablecer metadatos originales", theme.FAINT, 14, lambda: self._reset_overrides(a)))
        actions.addStretch(1)
        v.addLayout(actions)

        audio = AudioPlayer(self, height=58)
        self._audio = audio
        audio.load(a["abs_path"])
        v.addWidget(audio)

        # texto narrado
        card, cl = card_frame()
        hh = QHBoxLayout()
        hh.addWidget(eyebrow("Texto narrado"))
        hh.addStretch(1)
        if a.get("word_rate"):
            wl = QLabel(str(a.get("word_rate")))
            wl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
            hh.addWidget(wl)
        cl.addLayout(hh)
        text = QLabel(a.get("text") or "Sin texto registrado en el sidecar. Puedes añadirlo con «Editar metadatos».")
        text.setWordWrap(True)
        text.setFont(theme.font(14))
        text.setStyleSheet(f"color:{theme.TEXT};")
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(text)
        if a.get("tts_text") and a.get("tts_text") != a.get("text"):
            tt = QLabel("Texto TTS: " + a["tts_text"])
            tt.setWordWrap(True)
            tt.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px; border-top:1px solid {theme.BORDER_SOFT}; padding-top:8px;")
            cl.addWidget(tt)
        v.addWidget(card)

        # ficha técnica
        card, cl = card_frame()
        cl.addWidget(eyebrow("Ficha técnica de audio"))
        tech = [
            ("Beat", a.get("beat_id") or "—"), ("Capítulo", a.get("chapter_title") or "—"),
            ("Voz", a.get("tts_voice") or "canal-v1"), ("Creador", a.get("creator") or "El Cronista"),
            ("Motor TTS", a.get("engine") or "—"), ("Temperatura", a.get("temp") if a.get("temp") is not None else "—"),
            ("Duración", f"{fmt_duration(med.get('duration_s'))} ({med.get('duration_s', '—')} s)"),
            ("Palabras", a.get("words") if a.get("words") else "—"),
            ("Velocidad", f"{a.get('wps'):.2f} pal/s" if isinstance(a.get("wps"), (int, float)) else (a.get("word_rate") or "—")),
            ("Fragmentos", a.get("n_chunks") if a.get("n_chunks") else "—"),
            ("Muestreo", f"{med.get('sample_rate')} Hz" if med.get("sample_rate") else "—"),
            ("Canales", channel_label(med.get("channels"))),
            ("Resolución", f"{med.get('sample_width', 2) * 8} bits" if med.get("sample_width") else "—"),
            ("Códec", (med.get("audio_codec") or "pcm").upper()),
            ("Bitrate", human_bps(med.get("bitrate_kbps"))),
            ("Tamaño", f"{med.get('size_human') or human_size(med.get('size_bytes'))} ({med.get('size_bytes', 0):,} bytes)".replace(",", ".")),
            ("Generado en", f"{a.get('gen_s'):.1f} s" if isinstance(a.get("gen_s"), (int, float)) else "—"),
            ("Fecha", a.get("date") or "—"),
            ("Licencia", a.get("license") or "—"),
            ("Archivo", a.get("rel_path") or "—"),
        ]
        if a.get("notes"):
            tech.append(("Notas", a["notes"]))
        cl.addWidget(MetaGrid(tech, columns=2))
        v.addWidget(card)
        v.addStretch(1)
        self.detail_lay.addWidget(scroll)

    def _open_versions(self, a: dict) -> None:
        dlg = VersionHistoryDialog(self, self.service, a["rel_path"], self.pid, a["id"],
                                   title=f"Versiones · {a.get('beat_id', 'voz')}",
                                   on_restore=lambda: self.refresh(keep_id=a["id"]))
        dlg.exec()

    def _open_file(self, a: dict) -> None:
        if not open_local(a["abs_path"]):
            Toast.show(self, "El WAV no está disponible en disco.", "error")

    def _reset_overrides(self, a: dict) -> None:
        if confirm(self, "Restablecer metadatos", "Se eliminarán los cambios manuales de metadatos de este clip de voz.",
                   "Restablecer", danger=False):
            self.service.reset_asset_overrides(a["id"])
            self.refresh(keep_id=a["id"])
            Toast.show(self, "Metadatos originales restablecidos")

    def stop(self) -> None:
        self._stop_audio()


def showed_rows(rows) -> bool:
    return bool(rows)