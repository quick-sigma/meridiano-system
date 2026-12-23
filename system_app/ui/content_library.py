"""Vistas de Contenido: Música, Papers y fuentes, y Guión."""
from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .. import theme
from ..comments_panel import CommentsPanel
from ..dialogs import confirm
from ..ingest import fmt_duration, human_size
from ..media import AudioPlayer
from ..widgets import (
    ClickableFrame, ElidedLabel, EmptyState, Toast, badge, clear_layout, eyebrow, hline,
    icon_button, icon, label, make_button, make_combo, make_search,
)
from .content_common import (
    MetaGrid, card_frame, channel_label, copy_text, detail_scroll, edit_asset_dialog,
    human_bps, open_local, open_url,
)
from .doc_editor import DocEditor
from .tabbar import TabBar
from .versions import VersionHistoryDialog


def _icon_pm(name: str, color: str, size: int) -> QPixmap:
    from ..icons import pixmap
    return pixmap(name, color, size)


MOOD_COLORS = {
    "descubrimiento": ("#1D3A3C", "#2D6A63", "#9BE3D2"),
    "curiosidad": ("#1E3324", "#3C6B46", "#B5E3AD"),
    "asombro": ("#1D2A46", "#3A5792", "#B4CBF7"),
    "precision": ("#3A2F1A", "#7B5B22", "#FFD68A"),
    "tension": ("#3A2023", "#74343C", "#FFB3BA"),
    "frontera": ("#2B2142", "#5A448B", "#D2BDFF"),
    "industria": ("#2F2A25", "#665B4E", "#E5CDAA"),
    "cierre": ("#20303B", "#405F72", "#B8DCEF"),
}


# ============================================================================
# MÚSICA
# ============================================================================
class MusicRow(ClickableFrame):
    def __init__(self, asset: dict, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self.asset = asset
        self._on_click = on_click
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(8)
        tile = QLabel()
        tile.setFixedSize(36, 36)
        used = asset.get("used_in_project")
        color = theme.AMBER if used else theme.MUTED
        tile.setStyleSheet(
            f"background:rgba(244,166,58,{'0.12' if used else '0.04'}); border:1px solid {theme.BORDER_SOFT}; border-radius:9px;"
        )
        tile.setPixmap(_icon_pm("music", color, 16))
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = ElidedLabel(asset.get("title") or "—")
        title.setFont(theme.font(12.5, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        col.addWidget(title)
        sub = ElidedLabel(f"{asset.get('creator', '—')} · {asset.get('mood', '')}")
        sub.setFont(theme.font(11))
        sub.setStyleSheet(f"color:{theme.MUTED};")
        col.addWidget(sub)
        lay.addLayout(col, 1)
        right = QVBoxLayout()
        right.setSpacing(3)
        dur = QLabel((asset.get("media") or {}).get("duration", "—"))
        dur.setFont(theme.font(10.5, QFont.Weight.DemiBold))
        dur.setStyleSheet(f"color:{theme.MUTED};")
        dur.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(dur)
        if used:
            d = QLabel(f"● {asset.get('n_cues', 0)} cues")
            d.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:10px; font-weight:700;")
            d.setAlignment(Qt.AlignmentFlag.AlignRight)
            right.addWidget(d)
        lay.addLayout(right)
        self.clicked.connect(lambda: self._on_click(self.asset))


class MusicView(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._assets: list[dict] = []
        self._filtered: list[dict] = []
        self._rows: dict[str, MusicRow] = {}
        self._current: dict | None = None
        self._audio: AudioPlayer | None = None
        self._build()
        self.refresh()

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
        head.addWidget(eyebrow("Biblioteca musical"))
        head.addStretch(1)
        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        head.addWidget(self.count_lbl)
        pl.addLayout(head)
        self.search = make_search("Buscar pista, autor, mood…")
        self.search.textChanged.connect(self._on_search)
        pl.addWidget(self.search)
        self.filter = make_combo(["Toda la biblioteca", "Solo usadas en este episodio"])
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
        note = QLabel("Solo música sin copyright registrada en Musica/LICENCIAS.md.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; padding:4px 2px 0 2px;")
        pl.addWidget(note)
        root.addWidget(pane)

        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        root.addWidget(self.detail_host, 1)

        self.comments = CommentsPanel(self.service, self.pid, "content", target_type="asset",
                                      target_id="", target_label="Selecciona una pista")
        self.comments.setFixedWidth(286)
        root.addWidget(self.comments)

    def refresh(self, keep_id: str | None = None) -> None:
        self._assets = self.store.get_assets(self.pid, "music")
        self._on_search()
        aid = keep_id or (self._current["id"] if self._current else (self._assets[0]["id"] if self._assets else ""))
        asset = next((a for a in self._assets if a["id"] == aid), None)
        if asset:
            self._select(asset)
        else:
            self._show_empty()

    def _on_search(self, *_args) -> None:
        q = self.search.text().strip().lower()
        only_used = self.filter.currentIndex() == 1
        out = []
        for a in self._assets:
            if only_used and not a.get("used_in_project"):
                continue
            if q:
                hay = " ".join(str(a.get(k, "")) for k in ("title", "creator", "mood", "license", "description", "episodes")).lower()
                if q not in hay:
                    continue
            out.append(a)
        self._filtered = out
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        clear_layout(self.list_lay)
        self._rows = {}
        self.count_lbl.setText(f"{len(self._filtered)} de {len(self._assets)}")
        if not self._filtered:
            e = QLabel("Sin pistas que coincidan.")
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:28px 8px;")
            self.list_lay.addWidget(e)
        for a in self._filtered:
            row = MusicRow(a, self._select, self.host)
            row.set_selected(bool(self._current and self._current["id"] == a["id"]))
            self._rows[a["id"]] = row
            self.list_lay.addWidget(row)
        self.list_lay.addStretch(1)

    def _update_selected(self) -> None:
        for aid, row in self._rows.items():
            row.set_selected(bool(self._current and aid == self._current["id"]))

    def _clear_detail(self) -> None:
        if self._audio is not None:
            try:
                self._audio.stop()
            except Exception:
                pass
            self._audio = None
        clear_layout(self.detail_lay)

    def _show_empty(self) -> None:
        self._clear_detail()
        self._current = None
        self.comments.set_target("section", "section", "Sección completa")
        self.detail_lay.addWidget(EmptyState("music", "Biblioteca musical vacía",
                                             "Añade pistas sin copyright en Musica/ con su sidecar .info.txt y su fila en LICENCIAS.md.",
                                             parent=self.detail_host), 1)

    def _select(self, asset: dict) -> None:
        self._current = asset
        self._update_selected()
        self._clear_detail()
        self.comments.set_target("asset", asset["id"], f"Música · {asset.get('title', '')[:44]}")
        self._build_detail(asset)

    def _build_detail(self, a: dict) -> None:
        host = QWidget()
        scroll = detail_scroll(host)
        v = host.layout()
        med = a.get("media") or {}
        used = bool(a.get("used_in_project"))
        mood = (a.get("mood") or "sin mood").lower()
        c1, c2, accent = MOOD_COLORS.get(mood, ("#242B33", "#3A4654", "#D7DEE6"))

        # banner de mood
        banner = QFrame()
        banner.setObjectName("musicBanner")
        banner.setStyleSheet(
            f"QFrame#musicBanner {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c1}, stop:1 #0E141B);"
            f"border:1px solid {theme.BORDER_SOFT}; border-radius:15px; }}"
        )
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(20, 16, 20, 16)
        bl.setSpacing(14)
        orb = QLabel()
        orb.setFixedSize(58, 58)
        orb.setStyleSheet(f"background:{c2}; border:1px solid {accent}; border-radius:29px;")
        orb.setPixmap(_icon_pm("music", accent, 26))
        orb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(orb)
        bc = QVBoxLayout()
        bc.setSpacing(2)
        ey = eyebrow("Mood · biblioteca reutilizable", accent)
        bc.addWidget(ey)
        bt = QLabel(a.get("title") or "Pista sin título")
        bt.setFont(theme.display_font(25, QFont.Weight.DemiBold))
        bt.setWordWrap(True)
        bc.addWidget(bt)
        ba = QLabel(a.get("creator") or "—")
        ba.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        ba.setWordWrap(True)
        bc.addWidget(ba)
        bl.addLayout(bc, 1)
        bcol = QVBoxLayout()
        bcol.setSpacing(5)
        if used:
            bcol.addWidget(badge("● USADA EN ESTE EPISODIO", "green", 9, "4px 9px"), 0, Qt.AlignmentFlag.AlignRight)
        else:
            bcol.addWidget(badge("EN BIBLIOTECA", "muted", 9, "4px 9px"), 0, Qt.AlignmentFlag.AlignRight)
        bcol.addWidget(badge(fmt_duration(med.get("duration_s")), "dark", 10), 0, Qt.AlignmentFlag.AlignRight)
        bl.addLayout(bcol)
        v.addWidget(banner)

        actions = QHBoxLayout()
        actions.setSpacing(7)
        actions.addWidget(make_button("Editar metadatos", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14,
                                      on_click=lambda: edit_asset_dialog(self, self.service, a, "music", lambda aid: self.refresh(keep_id=aid))))
        actions.addWidget(make_button("Versiones", "history", "ghost", color=theme.MUTED, icon_size=14,
                                      on_click=lambda: self._open_versions(a)))
        actions.addWidget(make_button("Abrir audio", "external", "ghost", color=theme.MUTED, icon_size=14,
                                      on_click=lambda: open_local(a["abs_path"]) or Toast.show(self, "El audio no está disponible.", "error")))
        actions.addWidget(icon_button("copy", "Copiar atribución", theme.AMBER_BRIGHT, 15,
                                      lambda: copy_text(self, a.get("attribution_text") or a.get("credit_line") or "", "Atribución copiada al portapapeles")))
        if a.get("_overrides"):
            actions.addWidget(icon_button("refresh", "Restablecer metadatos originales", theme.FAINT, 14, lambda: self._reset_overrides(a)))
        actions.addStretch(1)
        v.addLayout(actions)

        audio = AudioPlayer(self, height=56)
        self._audio = audio
        audio.load(a["abs_path"])
        v.addWidget(audio)

        # uso en el episodio
        card, cl = card_frame()
        hh = QHBoxLayout()
        hh.addWidget(eyebrow("Uso en este episodio"))
        hh.addStretch(1)
        if used:
            info = QLabel(f"{a.get('n_cues', 0)} cues · {fmt_duration(a.get('cue_total_s'))} de música colocada")
            info.setStyleSheet(f"color:{theme.GREEN}; font-size:11.5px; font-weight:600;")
            hh.addWidget(info)
        cl.addLayout(hh)
        cues = a.get("cues") or []
        if used and cues:
            grid = QHBoxLayout()
            grid.setSpacing(6)
            col = QVBoxLayout()
            col.setSpacing(5)
            half = (len(cues) + 1) // 2
            for chunk, target in ((cues[:half], col), (cues[half:], QVBoxLayout())):
                if chunk is not None and (chunk is cues[half:]):
                    pass
            # construir en dos columnas limpias
            left_host, right_host = QWidget(), QWidget()
            ll, rl = QHBoxLayout(left_host), QHBoxLayout(right_host)
            ll.setContentsMargins(0, 0, 0, 0); rl.setContentsMargins(6, 0, 0, 0)
            ll.setSpacing(8); rl.setSpacing(8)
            for i, cue in enumerate(cues):
                chip = QFrame()
                chip.setObjectName("cueChip")
                chip.setStyleSheet(f"QFrame#cueChip {{ background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:8px; }}")
                chl = QHBoxLayout(chip)
                chl.setContentsMargins(9, 5, 9, 5)
                chl.setSpacing(6)
                t1 = QLabel(f"▶ {cue.get('start', '')}")
                t1.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:11px; font-weight:700;")
                t2 = QLabel(cue.get("dur", ""))
                t2.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
                chl.addWidget(t1); chl.addWidget(t2)
                (ll if i < half else rl).addWidget(chip)
            ll.addStretch(1); rl.addStretch(1)
            grid.addWidget(left_host, 1)
            grid.addWidget(right_host, 1)
            cl.addLayout(grid)
        else:
            note = QLabel("Esta pista está disponible en la biblioteca del canal pero no tiene cues asignados en este episodio."
                          if not used else "Tiene cues asignados, pero no se encontró su desglose.")
            note.setWordWrap(True)
            note.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
            cl.addWidget(note)
        if a.get("episodes"):
            ep_lbl = QLabel(f"Episodios donde aparece según LICENCIAS.md: {a['episodes']}")
            ep_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
            cl.addWidget(ep_lbl)
        v.addWidget(card)

        # atribución
        card, cl = card_frame()
        ch = QHBoxLayout()
        ch.addWidget(eyebrow("Metadatos y atribución"))
        ch.addStretch(1)
        attr = a.get("attribution_text") or ""
        if attr:
            cb = make_button("Copiar cita", "copy", "ghost", color=theme.MUTED, icon_size=13,
                             on_click=lambda: copy_text(self, attr, "Atribución copiada"))
            cb.setStyleSheet("QPushButton { padding:4px 8px; font-size:11px; }")
            ch.addWidget(cb)
        cl.addLayout(ch)
        attr_items = [
            ("Título", a.get("title") or "—"), ("Autor", a.get("creator") or "—"),
            ("Fuente / URL", a.get("source") or "—"), ("Licencia", a.get("license") or "—"),
            ("Mood", a.get("mood") or "—"), ("Episodios", a.get("episodes") or "—"),
            ("Fecha", a.get("date") or "—"), ("Crédito en pantalla", a.get("credit_line") or "—"),
            ("Cita sugerida", attr or "—"), ("Cambios", a.get("changes") or "—"),
            ("Comprobante", a.get("receipt") or "—"),
        ]
        if a.get("description"):
            attr_items.insert(2, ("Descripción", a["description"]))
        if a.get("notes"):
            attr_items.append(("Notas del director", a["notes"]))
        cl.addWidget(MetaGrid(attr_items, columns=1))
        v.addWidget(card)

        # ficha técnica
        card, cl = card_frame()
        cl.addWidget(eyebrow("Ficha técnica de audio"))
        tech = [
            ("Duración", f"{fmt_duration(med.get('duration_s'))} ({med.get('duration_s', '—')} s)"),
            ("Formato", a.get("format_summary") or "—"),
            ("Códec", (med.get("audio_codec") or "—").upper()),
            ("Bitrate", human_bps(med.get("bitrate_kbps"))),
            ("Muestreo", f"{med.get('sample_rate')} Hz" if med.get("sample_rate") else "—"),
            ("Canales", channel_label(med.get("channels"))),
            ("Tamaño", f"{med.get('size_human') or human_size(med.get('size_bytes'))} ({med.get('size_bytes', 0):,} bytes)".replace(",", ".")),
            ("Archivo", a.get("rel_path") or "—"),
        ]
        cl.addWidget(MetaGrid(tech, columns=2))
        v.addWidget(card)
        v.addStretch(1)
        self.detail_lay.addWidget(scroll)

    def _open_versions(self, a: dict) -> None:
        dlg = VersionHistoryDialog(self, self.service, a["rel_path"], self.pid, a["id"],
                                   title=f"Versiones · {a.get('title', 'música')}",
                                   on_restore=lambda: self.refresh(keep_id=a["id"]))
        dlg.exec()

    def _reset_overrides(self, a: dict) -> None:
        if confirm(self, "Restablecer metadatos", "Se eliminarán los cambios manuales de metadatos de esta pista.",
                   "Restablecer", danger=False):
            self.service.reset_asset_overrides(a["id"])
            self.refresh(keep_id=a["id"])
            Toast.show(self, "Metadatos originales restablecidos")

    def stop(self) -> None:
        if self._audio is not None:
            try:
                self._audio.stop()
            except Exception:
                pass


# ============================================================================
# PAPERS Y FUENTES
# ============================================================================
LEVEL_INFO = {
    "A": ("Nivel A · fuente primaria", "green"),
    "B": ("Nivel B · revisión académica", "blue"),
    "C": ("Nivel C · prensa / contexto", "muted"),
    "—": ("Sin nivel asignado", "muted"),
}


class PaperRow(ClickableFrame):
    def __init__(self, asset: dict, on_click, parent=None):
        super().__init__(parent, role="selectable")
        self.asset = asset
        self._on_click = on_click
        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        code = QLabel(asset.get("code") or "·")
        code.setFont(theme.font(10.5, QFont.Weight.Bold))
        code.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; background:rgba(244,166,58,0.10); border-radius:6px; padding:1px 6px;")
        top.addWidget(code)
        level = asset.get("level") or "—"
        tone = {"A": "green", "B": "blue", "C": "muted"}.get(level, "muted")
        top.addWidget(badge(str(level), tone, 9, "1px 6px"))
        top.addStretch(1)
        if asset.get("has_pdf") or asset.get("pdf_rel"):
            top.addWidget(badge("PDF", "green", 9, "1px 6px"))
        elif asset.get("url") or asset.get("urls"):
            top.addWidget(_mini_icon("link", theme.FAINT))
        lay.addLayout(top)
        title = QLabel(asset.get("title") or "Fuente sin título")
        title.setFont(theme.font(12, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color:{theme.TEXT};")
        title.setWordWrap(True)
        lay.addWidget(title)
        grp = ElidedLabel(asset.get("group") or "Sin grupo")
        grp.setFont(theme.font(10.5))
        grp.setStyleSheet(f"color:{theme.FAINT};")
        lay.addWidget(grp)
        self.clicked.connect(lambda: self._on_click(self.asset))


def _mini_icon(name: str, color: str) -> QLabel:
    lbl = QLabel()
    lbl.setPixmap(_icon_pm(name, color, 13))
    return lbl


class PaperView(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._assets: list[dict] = []
        self._filtered: list[dict] = []
        self._rows: dict[str, PaperRow] = {}
        self._current: dict | None = None
        self._limit = 45
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        pane = QFrame()
        pane.setProperty("role", "listpane")
        pane.setFixedWidth(298)
        pl = QVBoxLayout(pane)
        pl.setContentsMargins(12, 12, 8, 10)
        pl.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(eyebrow("Papers y fuentes"))
        head.addStretch(1)
        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
        head.addWidget(self.count_lbl)
        pl.addLayout(head)
        self.search = make_search("Buscar fuente, dato, grupo…")
        self.search.textChanged.connect(self._on_search)
        pl.addWidget(self.search)
        self.level_filter = make_combo(["Todos los niveles", "Nivel A · fuente primaria", "Nivel B · revisión académica", "Nivel C · prensa / contexto", "Sin nivel"])
        self.level_filter.currentIndexChanged.connect(self._on_search)
        pl.addWidget(self.level_filter)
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
        self.more_btn = make_button("Mostrar más fuentes", "chevron-down", "ghost", color=theme.AMBER_BRIGHT, on_click=self._more)
        self.more_btn.hide()
        pl.addWidget(self.more_btn)
        root.addWidget(pane)

        self.detail_host = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_host)
        self.detail_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_lay.setSpacing(0)
        root.addWidget(self.detail_host, 1)

        self.comments = CommentsPanel(self.service, self.pid, "content", target_type="asset",
                                      target_id="", target_label="Selecciona una fuente")
        self.comments.setFixedWidth(286)
        root.addWidget(self.comments)

    def refresh(self, keep_id: str | None = None) -> None:
        self._assets = self.store.get_assets(self.pid, "paper")
        self._on_search(reset_limit=True)
        aid = keep_id or (self._current["id"] if self._current else (self._assets[0]["id"] if self._assets else ""))
        asset = next((a for a in self._assets if a["id"] == aid), None)
        if asset:
            self._select(asset)
        else:
            self._show_empty()

    def _on_search(self, *_args, reset_limit: bool = False) -> None:
        if reset_limit:
            self._limit = 45
        q = self.search.text().strip().lower()
        idx = self.level_filter.currentIndex()
        level_map = {0: None, 1: "A", 2: "B", 3: "C", 4: "—"}
        want = level_map.get(idx)
        out = []
        for a in self._assets:
            if want and (a.get("level") or "—") != want:
                continue
            if q:
                hay = " ".join(str(a.get(k, "")) for k in ("code", "title", "annotation", "group", "url", "value_note", "notes", "level")).lower()
                if q not in hay:
                    continue
            out.append(a)
        self._filtered = out
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        clear_layout(self.list_lay)
        self._rows = {}
        shown = self._filtered[: self._limit]
        self.count_lbl.setText(f"{len(self._filtered)} de {len(self._assets)}" if len(self._filtered) != len(self._assets) else f"{len(self._assets)} fuentes")
        if not shown:
            e = QLabel("Sin fuentes que coincidan.")
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setStyleSheet(f"color:{theme.FAINT}; font-size:12px; padding:28px 8px;")
            self.list_lay.addWidget(e)
        for a in shown:
            row = PaperRow(a, self._select, self.host)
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
        self._limit += 45
        self._rebuild_rows()

    def _update_selected(self) -> None:
        for aid, row in self._rows.items():
            row.set_selected(bool(self._current and aid == self._current["id"]))

    def _clear_detail(self) -> None:
        clear_layout(self.detail_lay)

    def _show_empty(self) -> None:
        self._clear_detail()
        self._current = None
        self.comments.set_target("section", "section", "Sección completa")
        self.detail_lay.addWidget(EmptyState("file", "Sin fuentes anotadas",
                                             "Cuando exista FUENTES.md en el episodio, sus tablas se convertirán en fuentes organizadas por nivel y grupo.",
                                             parent=self.detail_host), 1)

    def _select(self, asset: dict) -> None:
        self._current = asset
        self._update_selected()
        self._clear_detail()
        code = asset.get("code") or "Fuente"
        self.comments.set_target("asset", asset["id"], f"Fuente {code} · {(asset.get('title') or '')[:40]}")
        self._build_detail(asset)

    def _build_detail(self, a: dict) -> None:
        host = QWidget()
        scroll = detail_scroll(host)
        v = host.layout()
        level = a.get("level") or "—"
        level_label, level_tone = LEVEL_INFO.get(level, (f"Nivel {level}", "muted"))
        has_pdf = bool(a.get("has_pdf") or a.get("pdf_rel"))
        pdf_rel = a.get("pdf_rel") or ""
        pdf_abs = (self.service.root / pdf_rel) if pdf_rel else None
        pdf_exists = bool(pdf_abs and pdf_abs.is_file())

        b_row = QHBoxLayout()
        b_row.setSpacing(6)
        b_row.addWidget(badge(a.get("code") or "Fuente", "amber", 10))
        b_row.addWidget(badge(level_label, level_tone, 10))
        b_row.addWidget(badge("PDF adjunto" if (has_pdf and pdf_exists) else ("PDF no encontrado" if has_pdf else "Solo enlace"), "green" if (has_pdf and pdf_exists) else ("red" if has_pdf else "muted"), 10))
        b_row.addStretch(1)
        v.addLayout(b_row)

        title = QLabel(a.get("title") or "Fuente sin título")
        title.setFont(theme.display_font(22, QFont.Weight.DemiBold))
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(title)
        grp = QLabel(a.get("group") or "Sin grupo")
        grp.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        grp.setWordWrap(True)
        v.addWidget(grp)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        if has_pdf and pdf_exists:
            actions.addWidget(make_button("Abrir PDF", "file", "primary", color="#1A1206", icon_size=14,
                                          on_click=lambda: open_local(pdf_abs) or Toast.show(self, "No se pudo abrir el PDF.", "error")))
        if a.get("url"):
            actions.addWidget(make_button("Abrir enlace", "external", "outline", color=theme.AMBER_BRIGHT, icon_size=14,
                                          on_click=lambda: open_url(a["url"]) or Toast.show(self, "No se pudo abrir el enlace.", "error")))
        actions.addWidget(make_button("Editar fuente", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14,
                                      on_click=lambda: edit_asset_dialog(self, self.service, a, "paper", lambda aid: self.refresh(keep_id=aid))))
        actions.addWidget(icon_button("paperclip", "Cambiar PDF adjunto" if has_pdf else "Adjuntar PDF", theme.MUTED if has_pdf else theme.AMBER_BRIGHT, 15,
                                      lambda: self._attach_pdf(a)))
        if a.get("url"):
            actions.addWidget(icon_button("copy", "Copiar enlace", theme.MUTED, 15, lambda: copy_text(self, a["url"], "Enlace copiado")))
        if pdf_rel:
            actions.addWidget(icon_button("history", "Versiones del PDF", theme.MUTED, 15, lambda: self._open_versions(a, pdf_rel)))
        if a.get("_overrides"):
            actions.addWidget(icon_button("refresh", "Restablecer fuente", theme.FAINT, 14, lambda: self._reset_overrides(a)))
        actions.addStretch(1)
        v.addLayout(actions)

        # anotación
        card, cl = card_frame()
        cl.addWidget(eyebrow("Anotación · qué dato sostiene"))
        ann = QLabel(a.get("annotation") or "Sin anotación. Usa «Editar fuente» para añadir qué afirmación sostiene esta fuente.")
        ann.setWordWrap(True)
        ann.setFont(theme.font(14))
        ann.setStyleSheet(f"color:{theme.TEXT if a.get('annotation') else theme.FAINT};")
        ann.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(ann)
        if a.get("value_note"):
            vc = QFrame()
            vc.setObjectName("valueNote")
            vc.setStyleSheet(f"QFrame#valueNote {{ background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:9px; }}")
            vl = QVBoxLayout(vc)
            vl.setContentsMargins(12, 9, 12, 9)
            vl.setSpacing(3)
            k = QLabel("VALOR NARRADO")
            k.setFont(theme.eyebrow_font(9))
            k.setStyleSheet(f"color:{theme.FAINT};")
            val = QLabel(a["value_note"])
            val.setWordWrap(True)
            val.setStyleSheet(f"color:{theme.TEXT}; font-size:12.5px;")
            vl.addWidget(k); vl.addWidget(val)
            cl.addWidget(vc)
        v.addWidget(card)

        # PDF o enlace
        if has_pdf and pdf_exists:
            card, cl = card_frame()
            cl.addWidget(eyebrow("PDF adjunto"))
            try:
                st = pdf_abs.stat()
                size_txt = f"{human_size(st.st_size)} ({st.st_size:,} bytes)".replace(",", ".")
            except Exception:
                size_txt = "—"
            cl.addWidget(MetaGrid([("Archivo PDF", pdf_abs.name), ("Ruta", pdf_rel), ("Tamaño", size_txt)], columns=1))
            v.addWidget(card)
        elif has_pdf and not pdf_exists:
            note = QFrame()
            note.setProperty("role", "notice")
            nl = QVBoxLayout(note)
            nl.setContentsMargins(14, 11, 14, 11)
            nl.setSpacing(4)
            nt = QLabel("El PDF adjunto no está disponible en disco")
            nt.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-weight:700;")
            nm = QLabel(f"Ruta registrada: {pdf_rel}. Vuelve a adjuntarlo o usa el enlace de la fuente.")
            nm.setWordWrap(True)
            nm.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
            nl.addWidget(nt); nl.addWidget(nm)
            v.addWidget(note)
        else:
            note = QFrame()
            note.setProperty("role", "notice")
            nl = QHBoxLayout(note)
            nl.setContentsMargins(14, 12, 12, 12)
            nl.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(_icon_pm("paperclip", theme.AMBER, 20))
            ic.setAlignment(Qt.AlignmentFlag.AlignTop)
            nl.addWidget(ic)
            tc = QVBoxLayout()
            tc.setSpacing(2)
            nt = QLabel("Sin PDF adjunto · la fuente se consulta mediante enlace")
            nt.setStyleSheet(f"color:{theme.TEXT}; font-weight:700; font-size:12.5px;")
            nm = QLabel("Puedes adjuntar un PDF local: se copiará a Documentales/<episodio>/fuentes_pdf/ y se versionará en Git.")
            nm.setWordWrap(True)
            nm.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
            tc.addWidget(nt); tc.addWidget(nm)
            nl.addLayout(tc, 1)
            ab = make_button("Adjuntar PDF", "paperclip", "outline", color=theme.AMBER_BRIGHT, icon_size=14, on_click=lambda: self._attach_pdf(a))
            nl.addWidget(ab, 0, Qt.AlignmentFlag.AlignVCenter)
            v.addWidget(note)

        # metadatos
        card, cl = card_frame()
        cl.addWidget(eyebrow("Metadatos de la fuente"))
        overrides = a.get("_overrides") or {}
        urls = [a["url"]] if "url" in overrides and a.get("url") else (a.get("urls") or ([a["url"]] if a.get("url") else []))
        url_lines = "\n".join(urls) if urls else "—"
        rows = [
            ("Código", a.get("code") or "—"), ("Nivel", level_label),
            ("Grupo", a.get("group") or "—"), ("Fecha de consulta", a.get("date") or "—"),
            ("URL", url_lines), ("PDF adjunto", pdf_rel or "No adjunto"),
            ("Notas del director", a.get("notes") or "—"),
            ("ID interno", a.get("id") or "—"),
        ]
        cl.addWidget(MetaGrid(rows, columns=1))
        v.addWidget(card)
        v.addStretch(1)
        self.detail_lay.addWidget(scroll)

    def _attach_pdf(self, a: dict) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Adjuntar PDF a la fuente", str(Path.home()), "Documentos PDF (*.pdf)")
        if not path:
            return
        try:
            rel = self.service.attach_pdf(a, path)
        except Exception as exc:
            Toast.show(self, f"No se pudo adjuntar el PDF: {exc}", "error", 4200)
            return
        Toast.show(self, f"PDF adjuntado · {Path(rel).name} · versión inicial en Git")
        self.refresh(keep_id=a["id"])

    def _open_versions(self, a: dict, pdf_rel: str) -> None:
        dlg = VersionHistoryDialog(self, self.service, pdf_rel, self.pid, a["id"],
                                   title=f"Versiones · {Path(pdf_rel).name}",
                                   on_restore=lambda: self.refresh(keep_id=a["id"]))
        dlg.exec()

    def _reset_overrides(self, a: dict) -> None:
        if confirm(self, "Restablecer fuente", "Se eliminarán los cambios manuales de esta fuente (incluida la anotación editada). El PDF adjunto permanecerá en disco.",
                   "Restablecer", danger=False):
            self.service.reset_asset_overrides(a["id"])
            self.refresh(keep_id=a["id"])
            Toast.show(self, "Fuente original restablecida")

    def stop(self) -> None:
        pass


# ============================================================================
# GUIÓN
# ============================================================================
class ScriptView(QWidget):
    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._scripts: list[dict] = project.get("scripts") or []
        self._editor: DocEditor | None = None
        self._build()
        self._select_index(0)

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.top_bar = QWidget()
        self.top_bar.setFixedHeight(42)
        tbl = QHBoxLayout(self.top_bar)
        tbl.setContentsMargins(0, 0, 0, 0)
        tbl.setSpacing(8)
        self.tabs = TabBar([s.get("label", s.get("filename", "Guión")) for s in self._scripts])
        self.tabs.currentChanged.connect(self._select_index)
        tbl.addWidget(self.tabs, 1)
        left.addWidget(self.top_bar)
        self.editor_host = QWidget()
        self.editor_lay = QVBoxLayout(self.editor_host)
        self.editor_lay.setContentsMargins(0, 0, 0, 0)
        self.editor_lay.setSpacing(0)
        left.addWidget(self.editor_host, 1)
        self.empty = EmptyState("pen", "Sin guiones en este episodio",
                                "Cuando exista GUION_LITERARIO_ES.md, GUION_ES.md u otro GUION*.md en la carpeta del episodio, podrás leerlo y editarlo aquí.",
                                parent=self.editor_host)
        self.editor_lay.addWidget(self.empty)
        self.empty.hide()
        root.addLayout(left, 1)
        self.comments = CommentsPanel(self.service, self.pid, "content", target_type="script",
                                      target_id="section", target_label="Guión")
        self.comments.setFixedWidth(286)
        root.addWidget(self.comments)

    def _select_index(self, idx: int) -> None:
        if not self._scripts:
            self.top_bar.hide()
            self.empty.show()
            self.comments.set_target("section", "section", "Sección completa")
            return
        if idx < 0 or idx >= len(self._scripts):
            idx = 0
        script = self._scripts[idx]
        self.top_bar.show()
        self.empty.hide()
        if self._editor is not None:
            self._editor.setParent(None)
            self._editor.deleteLater()
            self._editor = None
        self._editor = DocEditor(self.service, self.service.root, script["rel_path"], project_id=self.pid,
                                 missing_text=f"# {script.get('label', 'Guión')}\n\nEl archivo aún no existe. Pulsa Editar para crearlo.",
                                 on_saved=lambda _p: None)
        self.editor_lay.addWidget(self._editor, 1)
        self.comments.set_target("script", script["rel_path"], f"Guión · {script.get('label', script.get('filename', ''))}")

    def refresh(self, *_args) -> None:
        project = self.store.get_project(self.pid) or self.project
        self._scripts = project.get("scripts") or []
        self.project = project
        if self._scripts:
            self.tabs.blockSignals(True)
            self.tabs.set_tabs([s.get("label", s.get("filename", "Guión")) for s in self._scripts])
            idx = min(self.tabs.currentIndex(), len(self._scripts) - 1)
            self.tabs.set_current(idx, emit=False)
            self.tabs.blockSignals(False)
        self._select_index(self.tabs.currentIndex())

    def stop(self) -> None:
        pass