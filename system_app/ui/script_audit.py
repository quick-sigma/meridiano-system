"""Panel nativo «Auditoría» para la pestaña Guión (scriptviz en MERIDIANO System).

Vistas: Resumen, Hallazgos (paginados y filtrables), Ritmo, Esqueleto, Claims,
Grafo y dispersión. La auditoría se ejecuta en segundo plano (QThreadPool) y se
sirve de la caché del adaptador ``system_app.scriptviz_service``. Un clic en un
hallazgo/beat/claim emite ``locateRequested(beat_id, quote)`` para que el editor
seleccione el fragmento en el guion.
"""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QScrollArea,
    QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .. import theme
from ..async_tasks import run_async
from ..scriptviz_service import (
    AuditBundle, audit_project_script, current_signature, save_audit_report,
)
from ..widgets import EmptyState, Toast, badge, clear_layout, eyebrow, make_button
from ..widgets import icon_button

VIEWS: list[tuple[str, str]] = [
    ("Resumen", "scorecard"),
    ("Hallazgos", "findings"),
    ("Ritmo", "timeline"),
    ("Esqueleto", "scouting"),
    ("Claims", "claims"),
    ("Grafo y dispersión", "graph"),
]
SEVERITIES = ["Todos", "CRIT", "WARN", "INFO"]
SEV_TONE = {"CRIT": "red", "WARN": "amber", "INFO": "blue"}
LABEL_COLORS = {
    "ficha": theme.BLUE,
    "historia": theme.PURPLE,
    "ejemplo_cotidiano": theme.GREEN,
    "transicion_meta": theme.AMBER,
    "concepto": theme.AMBER_BRIGHT,
}
PAGE_SIZE = 25


class _ClickCard(QFrame):
    """Tarjeta clicable para filas del panel."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("auditCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#auditCard {{ background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:9px; }}"
            f"QFrame#auditCard:hover {{ border-color:{theme.AMBER}; background:{theme.PANEL_3}; }}"
        )

    def mouseReleaseEvent(self, event):  # noqa: N802 (Qt)
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.activate()
        super().mouseReleaseEvent(event)

    def activate(self) -> None:
        self.clicked.emit()


def _small(text: str, color: str = theme.MUTED, wrap: bool = False, italic: bool = False, size: int = 11) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:{color}; background:transparent; font-size:{size}px; font-style:{'italic' if italic else 'normal'};")
    lbl.setWordWrap(wrap)
    return lbl


def _trim(text: str, limit: int = 220) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


class AuditPanel(QWidget):
    locateRequested = pyqtSignal(str, str)
    auditUpdated = pyqtSignal()

    def __init__(self, service, project_id: str, script_rel: str, parent=None):
        super().__init__(parent)
        self.setObjectName("auditPanel")
        self.service = service
        self.project_id = project_id
        self.script_rel = script_rel
        self._bundle: AuditBundle | None = None
        self._report: dict[str, Any] | None = None
        self._loading = False
        self._stale = False
        self._error: str | None = None
        self._view = "scorecard"
        self._last_save: dict[str, Any] | None = None
        # filtros y paginación
        self._find_sev = "Todos"
        self._find_rule = "Todas"
        self._find_page = 1
        self._claim_status = "Todos"
        self._claim_risk = "Todos"
        self._claim_page = 1
        self._term: str | None = None
        self.finding_cards: list[_ClickCard] = []
        self.claim_cards: list[_ClickCard] = []
        self._build()
        self._update_summary()
        self._render_view()

    # --------------------------------------------------------------- build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        left = QVBoxLayout()
        left.setSpacing(1)
        left.addWidget(eyebrow("Auditoría scriptviz"))
        self.status_lbl = _small("Sin auditar", theme.FAINT)
        self.status_lbl.setObjectName("auditStatus")
        left.addWidget(self.status_lbl)
        head.addLayout(left, 1)
        self.reaudit_btn = make_button("Reauditar", "refresh", "outline", color=theme.AMBER_BRIGHT,
                                       icon_size=13, on_click=self.reaudit)
        self.reaudit_btn.setToolTip("Ejectua de nuevo la auditoría ignorando la caché")
        head.addWidget(self.reaudit_btn)
        self.dashboard_btn = icon_button("external", "Abrir dashboard.html en el navegador", theme.MUTED, 15,
                                         on_click=self.open_dashboard)
        head.addWidget(self.dashboard_btn)
        root.addLayout(head)

        self.summary = QFrame()
        self.summary.setProperty("role", "card")
        self.summary.setStyleSheet(
            f"QFrame[role='card'] {{ background:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:11px; }}"
        )
        self.summary_lay = QVBoxLayout(self.summary)
        self.summary_lay.setContentsMargins(11, 9, 11, 9)
        self.summary_lay.setSpacing(5)
        root.addWidget(self.summary)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.view_combo = QComboBox()
        for label, _key in VIEWS:
            self.view_combo.addItem(label)
        self.view_combo.setToolTip("Vista de la auditoría")
        self.view_combo.currentIndexChanged.connect(self._on_view_changed)
        controls.addWidget(self.view_combo, 1)
        self.save_btn = make_button("Guardar", "save", "ghost", color=theme.AMBER_BRIGHT, icon_size=13,
                                    on_click=self.save_report,
                                    tooltip="Guardar informe versionado en Documentales/<ep>/auditoria/")
        controls.addWidget(self.save_btn)
        root.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content_host = QWidget()
        self.content_lay = QVBoxLayout(self.content_host)
        self.content_lay.setContentsMargins(0, 0, 4, 8)
        self.content_lay.setSpacing(6)
        self.scroll.setWidget(self.content_host)
        root.addWidget(self.scroll, 1)

    # ------------------------------------------------------------- estado
    @property
    def report(self) -> dict[str, Any] | None:
        return self._report

    @property
    def bundle(self) -> AuditBundle | None:
        return self._bundle

    @property
    def loading(self) -> bool:
        return self._loading

    def _set_status(self, text: str, color: str = theme.MUTED) -> None:
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(f"color:{color}; background:transparent; font-size:11px;")

    def _set_loading(self, busy: bool) -> None:
        self._loading = busy
        self.reaudit_btn.setEnabled(not busy)
        self.view_combo.setEnabled(True)
        self.dashboard_btn.setEnabled(bool(self._bundle) and not busy)
        self.save_btn.setEnabled(bool(self._report) and not busy)

    def ensure_audit(self, force: bool = False) -> None:
        """Lanza la auditoría en segundo plano si no hay resultado vigente o si force=True."""
        if self._loading:
            return
        if not force and self._bundle is not None and not self._stale:
            try:
                if current_signature(self.service, self.project_id, self.script_rel) == self._bundle.cache_key:
                    return
            except Exception:
                pass  # si falla la detección, deja que el worker reporte el error
        self._start_audit(refresh=force)

    def reaudit(self) -> None:
        """Botón «Reauditar»: recalcula ignorando la caché."""
        if self._loading:
            return
        self._start_audit(refresh=True)

    def _start_audit(self, refresh: bool) -> None:
        self._error = None
        self._set_loading(True)
        self._set_status("Auditando…", theme.AMBER_BRIGHT)
        self._render_view()
        run_async(
            audit_project_script, self.service, self.project_id, self.script_rel,
            refresh=refresh, on_done=self._on_audit_done, on_error=self._on_audit_error,
        )

    def mark_stale(self) -> None:
        """El guion cambió (p. ej. se guardó): el resultado actual queda desactualizado."""
        if self._report is None:
            return
        self._stale = True
        self._set_status("Guion modificado · pulsa Reauditar", theme.AMBER_BRIGHT)
        self._update_summary()

    def _on_audit_done(self, bundle: AuditBundle) -> None:
        self._set_loading(False)
        self._bundle = bundle
        self._report = bundle.report
        self._stale = False
        self._find_page = 1
        self._claim_page = 1
        self._error = None
        if self._term is None:
            terms = (self._report.get("dispersion") or {}).get("terms") or []
            if terms:
                self._term = terms[0].get("lemma")
        mode = "caché" if bundle.cache_hit else "recién auditado"
        self._set_status(f"Listo · {mode} · {self._report.get('generated_at', '')}", theme.MUTED)
        self._update_summary()
        self._render_view()
        self.auditUpdated.emit()

    def _on_audit_error(self, message: str) -> None:
        self._set_loading(False)
        self._error = message
        self._set_status("Error al auditar", theme.RED)
        self._update_summary()
        self._render_view()

    # ---------------------------------------------------------- guardar
    def save_report(self) -> None:
        """Guarda versión explícita en Documentales/<ep>/auditoria/ (en segundo plano)."""
        if self._bundle is None or self._loading:
            return
        self._set_loading(True)
        self._set_status("Guardando informe…", theme.AMBER_BRIGHT)
        run_async(
            save_audit_report, self.service, self.project_id, self.script_rel,
            bundle=self._bundle, on_done=self._on_save_done, on_error=self._on_save_error,
        )

    def _on_save_done(self, result: dict[str, Any]) -> None:
        self._set_loading(False)
        self._last_save = result
        if result.get("deduplicated"):
            msg = f"Ya estaba guardado como {result.get('version')} ({result.get('version_label')})"
            self._set_status(msg, theme.MUTED)
            Toast.show(self, msg, "info")
        else:
            msg = f"Guardado {result.get('version_label')} · {result.get('rel_dir')}"
            self._set_status(msg, theme.GREEN)
            Toast.show(self, f"Informe guardado · {result.get('version_label')} · versión en Git local")
        self._update_summary()

    def _on_save_error(self, message: str) -> None:
        self._set_loading(False)
        self._set_status("No se pudo guardar el informe", theme.RED)
        Toast.show(self, f"No se pudo guardar el informe: {message}", "error", 4200)

    def open_dashboard(self) -> bool:
        if self._bundle is None:
            Toast.show(self, "Audita el guion antes de abrir el dashboard.", "info")
            return False
        path = self._bundle.cache_dir / "dashboard.html"
        if not path.is_file():
            Toast.show(self, "No se encontró dashboard.html en la caché.", "error")
            return False
        return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))

    # ---------------------------------------------------------- resumen
    def _update_summary(self) -> None:
        clear_layout(self.summary_lay)
        if self._error and self._report is None:
            self.summary_lay.addWidget(_small("No se pudo completar la auditoría.", theme.RED, wrap=True, size=12))
            self.summary_lay.addWidget(_small(self._error, theme.MUTED, wrap=True))
            return
        if self._report is None:
            if self._loading:
                self.summary_lay.addWidget(_small("Auditando guion…", theme.AMBER_BRIGHT, size=12))
            else:
                self.summary_lay.addWidget(_small("Sin auditoría todavía.", theme.FAINT, size=12))
            return
        sc = self._report.get("scorecard") or {}
        top = QHBoxLayout()
        top.setSpacing(8)
        score = QLabel(f"{float(sc.get('global', 0)):.1f}")
        score.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:26px; font-weight:700; background:transparent;")
        top.addWidget(score)
        qcol = QVBoxLayout()
        qcol.setSpacing(2)
        band_text = str(sc.get("band", "—"))
        qcol.addWidget(badge(band_text.upper(), "amber" if band_text in ("solido", "atencion") else "red", 9))
        counts = sc.get("counts") or {}
        brow = QHBoxLayout()
        brow.setSpacing(4)
        for sev in ("CRIT", "WARN", "INFO"):
            brow.addWidget(badge(f"{sev} {counts.get(sev, 0)}", SEV_TONE[sev], 9, "2px 6px"))
        if self._stale:
            brow.addWidget(badge("DESACTUALIZADO", "purple", 9, "2px 6px"))
        brow.addStretch(1)
        qcol.addLayout(brow)
        top.addLayout(qcol, 1)
        self.summary_lay.addLayout(top)
        fp = str(self._report.get("fingerprint", ""))[:12]
        self.summary_lay.addWidget(_small(f"fingerprint {fp}… · {self._report.get('generated_at', '')}", theme.FAINT, wrap=True))
        caps = sc.get("caps_applied") or []
        for cap in caps:
            note = f"Techo {cap.get('cap')}: {cap.get('reason')}" + (" (redujo el score)" if cap.get("reduced") else " (sin efecto)")
            self.summary_lay.addWidget(_small(note, theme.AMBER_BRIGHT, wrap=True))
        na = sc.get("na_dimensions") or []
        if na:
            self.summary_lay.addWidget(_small("N/A: " + ", ".join(na) + " · pesos renormalizados", theme.FAINT, wrap=True))

    # ---------------------------------------------------------- vistas
    def _on_view_changed(self, idx: int) -> None:
        if 0 <= idx < len(VIEWS):
            self._view = VIEWS[idx][1]
            self._render_view()

    def set_view(self, key: str) -> None:
        for i, (_label, k) in enumerate(VIEWS):
            if k == key:
                self.view_combo.blockSignals(True)
                self.view_combo.setCurrentIndex(i)
                self.view_combo.blockSignals(False)
                self._view = key
                self._render_view()
                return

    def _reset_content(self) -> None:
        self.finding_cards = []
        self.claim_cards = []
        clear_layout(self.content_lay)

    def _render_view(self) -> None:
        self._reset_content()
        if self._error and self._report is None:
            box = QVBoxLayout()
            box.addWidget(_small("Error: " + self._error, theme.RED, wrap=True, size=12))
            retry = make_button("Reintentar", "refresh", "outline", color=theme.AMBER_BRIGHT, on_click=self.reaudit)
            box.addWidget(retry)
            holder = QWidget()
            holder.setLayout(box)
            self.content_lay.addWidget(holder)
            self.content_lay.addStretch(1)
            return
        if self._report is None:
            if self._loading:
                lbl = _small("Auditando guion…", theme.MUTED, size=12)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.content_lay.addWidget(lbl)
            else:
                empty = EmptyState("chart", "Audita este guion",
                                   "Pulsa «Reauditar» para calcular el scorecard, los hallazgos, la cola de verificación y la dispersión.",
                                   parent=self.content_host)
                empty.actionClicked.connect(self.reaudit)
                self.content_lay.addWidget(empty)
            self.content_lay.addStretch(1)
            return
        view = self._view
        if view == "scorecard":
            self._render_scorecard()
        elif view == "findings":
            self._render_findings()
        elif view == "timeline":
            self._render_timeline()
        elif view == "scouting":
            self._render_scouting()
        elif view == "claims":
            self._render_claims()
        else:
            self._render_graph()
        self.content_lay.addStretch(1)

    # ---- resumen / scorecard
    def _render_scorecard(self) -> None:
        sc = self._report.get("scorecard") or {}
        sub = sc.get("subindices") or {}
        for dim, data in sub.items():
            card = QFrame()
            card.setStyleSheet(f"background:{theme.PANEL_2}; border:1px solid {theme.BORDER_SOFT}; border-radius:9px;")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(3)
            top = QHBoxLayout()
            top.addWidget(QLabel(dim))
            top.itemAt(0).widget().setStyleSheet(f"color:{theme.TEXT}; font-size:11.5px; font-weight:600; background:transparent;")
            top.addStretch(1)
            score = data.get("score")
            top.addWidget(badge("N/A" if score is None else f"{float(score):.1f}", "muted" if score is None else ("green" if score >= 80 else ("amber" if score >= 60 else "red")), 9))
            lay.addLayout(top)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0 if score is None else int(round(score)))
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setStyleSheet(f"QProgressBar {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER_SOFT}; border-radius:3px; }} QProgressBar::chunk {{ background:{theme.AMBER}; border-radius:3px; }}")
            lay.addWidget(bar)
            det = data.get("deduction")
            meta = f"peso {float(data.get('weight', 0)):.2f} · usado {float(data.get('weight_used', 0)):.3f}"
            if det is not None:
                meta += f" · −{float(det):.1f} pts"
            lay.addWidget(_small(meta, theme.MUTED))
            if data.get("status") == "na" and data.get("reason"):
                lay.addWidget(_small(str(data["reason"]), theme.AMBER_BRIGHT, wrap=True))
            for item in (data.get("breakdown") or [])[:4]:
                rid = item.get("rule_id") or item.get("metric") or "?"
                pts = item.get("points")
                cnt = item.get("count")
                txt = f"· {rid}" + (f" ({cnt})" if cnt is not None else "") + (f" −{float(pts):.1f}" if pts is not None else "")
                lay.addWidget(_small(txt, theme.FAINT, wrap=True))
            self.content_lay.addWidget(card)

    # ---- hallazgos
    def _render_findings(self) -> None:
        findings = list(self._report.get("findings") or [])
        rules = sorted({f.get("rule_id", "") for f in findings})
        top = QHBoxLayout()
        top.setSpacing(5)
        sev_cb = QComboBox()
        sev_cb.addItems(SEVERITIES)
        sev_cb.setCurrentText(self._find_sev)
        sev_cb.setToolTip("Filtrar por severidad")
        sev_cb.currentTextChanged.connect(self._on_find_sev)
        top.addWidget(sev_cb)
        rule_cb = QComboBox()
        rule_cb.addItem("Todas")
        rule_cb.addItems(rules)
        rule_cb.setCurrentText(self._find_rule if self._find_rule in rules else "Todas")
        rule_cb.setToolTip("Filtrar por regla")
        rule_cb.currentTextChanged.connect(self._on_find_rule)
        top.addWidget(rule_cb, 1)
        self.content_lay.addLayout(top)

        filtered = [f for f in findings
                    if (self._find_sev == "Todos" or f.get("severity") == self._find_sev)
                    and (self._find_rule == "Todas" or f.get("rule_id") == self._find_rule)]
        if not filtered:
            self.content_lay.addWidget(_small("Sin hallazgos con estos filtros.", theme.FAINT, wrap=True, size=12))
            return
        pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._find_page = max(1, min(self._find_page, pages))
        self._pager(filtered, self._find_page, pages,
                    lambda p: self._set_find_page(p), "hallazgos")
        start = (self._find_page - 1) * PAGE_SIZE
        for f in filtered[start:start + PAGE_SIZE]:
            card = self._finding_card(f)
            self.finding_cards.append(card)
            self.content_lay.addWidget(card)
        self._pager(filtered, self._find_page, pages, lambda p: self._set_find_page(p), "hallazgos")

    def _on_find_sev(self, value: str) -> None:
        self._find_sev = value
        self._find_page = 1
        self._render_view()

    def _on_find_rule(self, value: str) -> None:
        self._find_rule = value
        self._find_page = 1
        self._render_view()

    def _set_find_page(self, page: int) -> None:
        self._find_page = page
        self._render_view()

    def _pager(self, items: list[Any], page: int, pages: int, on_page, noun: str) -> None:
        row = QHBoxLayout()
        row.setSpacing(5)
        prev = make_button("←", None, "ghost", color=theme.MUTED, on_click=lambda: on_page(page - 1))
        prev.setEnabled(page > 1)
        next_btn = make_button("→", None, "ghost", color=theme.MUTED, on_click=lambda: on_page(page + 1))
        next_btn.setEnabled(page < pages)
        row.addWidget(prev)
        row.addWidget(_small(f"{len(items)} {noun} · pág. {page}/{pages}", theme.FAINT), 1)
        row.addWidget(next_btn)
        self.content_lay.addLayout(row)

    def _finding_card(self, f: dict[str, Any]) -> _ClickCard:
        card = _ClickCard(self.content_host)
        card.setProperty("findingId", f.get("id"))
        card._beat_id = f.get("beat_id", "")
        card._quote = f.get("quote", "")
        card._severity = f.get("severity", "")
        card._rule_id = f.get("rule_id", "")
        card.setToolTip("Clic para ir al fragmento en el guion")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(5)
        sev = f.get("severity", "WARN")
        top.addWidget(badge(sev, SEV_TONE.get(sev, "muted"), 9, "2px 6px"))
        rid = QLabel(str(f.get("rule_id", "")))
        rid.setStyleSheet(f"color:{theme.TEXT}; font-size:11px; font-weight:700; background:transparent;")
        top.addWidget(rid)
        top.addStretch(1)
        top.addWidget(_small(f"{f.get('beat_id', '')} · {f.get('dimension', '')}", theme.FAINT))
        lay.addLayout(top)
        ev = _small(_trim(f.get("evidence", ""), 200), theme.MUTED, wrap=True)
        lay.addWidget(ev)
        quote = _trim(f.get("quote", ""), 180)
        if quote:
            lay.addWidget(_small("«" + quote + "»", theme.TEXT, wrap=True, italic=True))
        card.clicked.connect(lambda bid=f.get("beat_id", ""), q=f.get("quote", ""): self._emit_locate(bid, q))
        return card

    def _emit_locate(self, beat_id: str, quote: str) -> None:
        self.locateRequested.emit(beat_id or "", quote or "")

    # ---- timeline / ritmo
    def _render_timeline(self) -> None:
        beats = list(self._report.get("beats") or [])
        if not beats:
            self.content_lay.addWidget(_small("Sin beats en el reporte.", theme.FAINT))
            return
        max_w = max((int(b.get("word_count_actual") or 0) for b in beats), default=1) or 1
        self.content_lay.addWidget(_small("Color = función narrativa · barra ∝ palabras del beat · umbral 220", theme.FAINT, wrap=True))
        for b in beats:
            card = _ClickCard(self.content_host)
            card._beat_id = b.get("id", "")
            card._quote = ""
            card.setToolTip("Clic para enfocar este beat en el guion")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(8, 5, 8, 5)
            lay.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(5)
            bid = QLabel(str(b.get("id", "")))
            bid.setStyleSheet(f"color:{theme.TEXT}; font-size:11px; font-weight:600; background:transparent;")
            top.addWidget(bid)
            label = str(b.get("label") or "concepto")
            top.addWidget(_small(label, theme.MUTED))
            top.addStretch(1)
            top.addWidget(_small(f"{int(b.get('word_count_actual') or 0)} pal", theme.FAINT))
            lay.addLayout(top)
            bar = QProgressBar()
            bar.setRange(0, max_w)
            bar.setValue(int(b.get("word_count_actual") or 0))
            bar.setTextVisible(False)
            bar.setFixedHeight(7)
            color = LABEL_COLORS.get(label, theme.AMBER)
            bar.setStyleSheet(
                f"QProgressBar {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER_SOFT}; border-radius:3px; }}"
                f"QProgressBar::chunk {{ background:{color}; border-radius:3px; }}"
            )
            lay.addWidget(bar)
            card.clicked.connect(lambda bid_=b.get("id", ""): self._emit_locate(bid_, ""))
            self.content_lay.addWidget(card)

    # ---- esqueleto / scouting
    def _render_scouting(self) -> None:
        beats = list(self._report.get("beats") or [])
        alerts: dict[str, dict[str, int]] = {}
        for f in self._report.get("findings") or []:
            e = alerts.setdefault(f.get("beat_id", ""), {"CRIT": 0, "WARN": 0, "INFO": 0})
            e[f.get("severity", "WARN")] = e.get(f.get("severity", "WARN"), 0) + 1
        for b in beats:
            card = _ClickCard(self.content_host)
            card._beat_id = b.get("id", "")
            card._quote = ""
            card.setToolTip("Clic para enfocar este beat en el guion")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(9, 7, 9, 7)
            lay.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(5)
            bid = QLabel(str(b.get("id", "")))
            bid.setStyleSheet(f"color:{theme.TEXT}; font-size:11px; font-weight:700; background:transparent;")
            top.addWidget(bid)
            top.addWidget(badge(str(b.get("label") or "—"), "amber", 9, "2px 6px"))
            if b.get("ambiguous"):
                top.addWidget(badge("ambiguo", "purple", 9, "2px 6px"))
            top.addStretch(1)
            top.addWidget(_small(f"{int(b.get('word_count_actual') or 0)} pal", theme.FAINT))
            lay.addLayout(top)
            first = _trim(b.get("first_sentence", ""), 150)
            last = _trim(b.get("last_sentence", ""), 150)
            if first:
                lay.addWidget(_small(first, theme.TEXT, wrap=True))
            if last and last != first:
                lay.addWidget(_small("… " + last, theme.MUTED, wrap=True, italic=True))
            alert_row = QHBoxLayout()
            alert_row.setSpacing(4)
            a = alerts.get(b.get("id", ""), {})
            for sev in ("CRIT", "WARN", "INFO"):
                if a.get(sev):
                    alert_row.addWidget(badge(f"{sev} {a[sev]}", SEV_TONE[sev], 9, "2px 6px"))
            if alert_row.count():
                lay.addLayout(alert_row)
            card.clicked.connect(lambda bid_=b.get("id", ""): self._emit_locate(bid_, ""))
            self.content_lay.addWidget(card)

    # ---- claims
    def _render_claims(self) -> None:
        claims_block = self._report.get("claims") or {}
        claims = list(claims_block.get("claims") or [])
        counts = claims_block.get("counts") or {}
        statuses = ["Todos"] + sorted({c.get("source_status", "") for c in claims if c.get("source_status")})
        risks = ["Todos", "CRIT", "WARN"]
        controls = QHBoxLayout()
        controls.setSpacing(5)
        st_cb = QComboBox()
        st_cb.addItems(statuses)
        st_cb.setCurrentText(self._claim_status if self._claim_status in statuses else "Todos")
        st_cb.setToolTip("Filtrar por estado de fuente")
        st_cb.currentTextChanged.connect(self._on_claim_status)
        controls.addWidget(st_cb, 1)
        rk_cb = QComboBox()
        rk_cb.addItems(risks)
        rk_cb.setCurrentText(self._claim_risk if self._claim_risk in risks else "Todos")
        rk_cb.setToolTip("Filtrar por riesgo")
        rk_cb.currentTextChanged.connect(self._on_claim_risk)
        controls.addWidget(rk_cb)
        self.content_lay.addLayout(controls)
        if not claims_block.get("sources_provided"):
            self.content_lay.addWidget(_small("Sin fuentes: todos los candidatos quedan NO_SOURCES_PROVIDED y verifiability es N/A.", theme.AMBER_BRIGHT, wrap=True))
        summary = f"total {len(claims)} · UNMATCHED {counts.get('UNMATCHED', 0)} · MATCHED {counts.get('MATCHED_CANDIDATE', 0)}"
        self.content_lay.addWidget(_small(summary, theme.FAINT))
        filtered = [c for c in claims
                    if (self._claim_status == "Todos" or c.get("source_status") == self._claim_status)
                    and (self._claim_risk == "Todos" or c.get("risk") == self._claim_risk)]
        filtered.sort(key=lambda c: (0 if c.get("risk") == "CRIT" else 1,
                                     0 if c.get("source_status") == "UNMATCHED" else 1))
        if not filtered:
            self.content_lay.addWidget(_small("Sin claims con estos filtros.", theme.FAINT, wrap=True, size=12))
            return
        pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._claim_page = max(1, min(self._claim_page, pages))
        self._pager(filtered, self._claim_page, pages, lambda p: self._set_claim_page(p), "claims")
        start = (self._claim_page - 1) * PAGE_SIZE
        for c in filtered[start:start + PAGE_SIZE]:
            card = _ClickCard(self.content_host)
            card._beat_id = c.get("beat_id", "")
            card._quote = c.get("quote", "")
            card._source_status = c.get("source_status", "")
            card.setToolTip("Clic para ir a la cita en el guion")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(9, 7, 9, 7)
            lay.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(4)
            top.addWidget(badge(str(c.get("risk", "WARN")), SEV_TONE.get(c.get("risk", "WARN"), "amber"), 9, "2px 6px"))
            top.addWidget(_small(str(c.get("type", "")), theme.TEXT))
            st = str(c.get("source_status", ""))
            tone = "red" if st == "UNMATCHED" else ("green" if st == "MATCHED_CANDIDATE" else "muted")
            top.addWidget(badge(st, tone, 9, "2px 6px"))
            top.addStretch(1)
            top.addWidget(_small(str(c.get("beat_id", "")), theme.FAINT))
            lay.addLayout(top)
            lay.addWidget(_small("«" + _trim(c.get("quote", ""), 190) + "»", theme.MUTED, wrap=True, italic=True))
            terms = c.get("matched_terms") or []
            if terms:
                lay.addWidget(_small("fuentes: " + ", ".join(terms[:5]), theme.FAINT, wrap=True))
            card.clicked.connect(lambda bid=c.get("beat_id", ""), q=c.get("quote", ""): self._emit_locate(bid, q))
            self.claim_cards.append(card)
            self.content_lay.addWidget(card)
        self._pager(filtered, self._claim_page, pages, lambda p: self._set_claim_page(p), "claims")

    def _on_claim_status(self, value: str) -> None:
        self._claim_status = value
        self._claim_page = 1
        self._render_view()

    def _on_claim_risk(self, value: str) -> None:
        self._claim_risk = value
        self._claim_page = 1
        self._render_view()

    def _set_claim_page(self, page: int) -> None:
        self._claim_page = page
        self._render_view()

    # ---- grafo y dispersión
    def _render_graph(self) -> None:
        graph = self._report.get("graph") or {}
        disp = self._report.get("dispersion") or {}
        concepts = graph.get("concepts") or []
        matrix = graph.get("matrix") or []
        chapters = [m.get("chapter_id", "") for m in matrix]
        self.content_lay.addWidget(_small(f"Conceptos ({graph.get('concept_source', '')}): {len(concepts)} · huérfanos: {len(graph.get('orphans') or [])} · promesas sin cobrar: {len(graph.get('unpaid_promises') or [])}", theme.MUTED, wrap=True))
        if concepts:
            table = QTableWidget(len(concepts), len(chapters) + 2)
            table.setObjectName("auditConceptTable")
            table.setHorizontalHeaderLabels(["Concepto"] + chapters + ["Total"])
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
            table.setMaximumHeight(min(240, 28 + 24 * len(concepts)))
            table.setStyleSheet(f"QTableWidget {{ background:{theme.PANEL_2}; color:{theme.TEXT}; border:1px solid {theme.BORDER_SOFT}; font-size:10.5px; }} QHeaderView::section {{ background:{theme.PANEL_3}; color:{theme.MUTED}; border:none; padding:3px; font-size:10px; }}")
            for r, c in enumerate(concepts):
                data_row = [str(c.get("name", ""))] + [str((c.get("counts_by_chapter") or {}).get(cid, 0) or "") for cid in chapters] + [str(c.get("total", 0))]
                for col, val in enumerate(data_row):
                    item = QTableWidgetItem(val)
                    if col > 0:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    table.setItem(r, col, item)
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            self.content_lay.addWidget(table)
        orphans = graph.get("orphans") or []
        if orphans:
            self.content_lay.addWidget(_small("Huérfanos: " + ", ".join(str(o.get("concept")) for o in orphans), theme.FAINT, wrap=True))
        unpaid = graph.get("unpaid_promises") or []
        if unpaid:
            txt = "; ".join(f"{u.get('beat_id')} «{u.get('phrase')}»→{u.get('concept')}" for u in unpaid[:6])
            self.content_lay.addWidget(_small("Promesas sin cobrar: " + txt, theme.FAINT, wrap=True))

        self.content_lay.addWidget(_small(f"Ecos TTS: {len(disp.get('echoes') or [])} · ventana {((disp.get('stats') or {}).get('window_words'))} palabras / {((disp.get('stats') or {}).get('window_s'))} s", theme.MUTED, wrap=True))
        terms = disp.get("terms") or []
        if not terms:
            return
        term_cb = QComboBox()
        for t in terms:
            term_cb.addItem(f"{t.get('lemma')} ({t.get('count')})", t.get("lemma"))
        if self._term:
            idx = term_cb.findData(self._term)
            if idx >= 0:
                term_cb.setCurrentIndex(idx)
            else:
                self._term = term_cb.currentData()
        else:
            self._term = term_cb.currentData()
        term_cb.currentIndexChanged.connect(self._on_term_changed)
        self.content_lay.addWidget(term_cb)
        term = next((t for t in terms if t.get("lemma") == self._term), terms[0])
        self.content_lay.addWidget(_small(
            f"{term.get('lemma')} · {term.get('count')} · gap medio {float(term.get('mean_gap_words', 0)):.2f} · CV {float(term.get('cv_gap', 0)):.2f} · burstiness {float(term.get('burstiness', 0)):.2f} · Fano {float(term.get('fano_gap', 0)):.2f}",
            theme.FAINT, wrap=True))
        hist = term.get("gap_histogram") or []
        max_h = max((int(x.get("count") or 0) for x in hist), default=0) or 1
        for x in hist:
            row = QHBoxLayout()
            row.setSpacing(5)
            lbl = _small(str(x.get("label", "")), theme.MUTED)
            lbl.setFixedWidth(46)
            row.addWidget(lbl)
            bar = QProgressBar()
            bar.setRange(0, max_h)
            bar.setValue(int(x.get("count") or 0))
            bar.setTextVisible(False)
            bar.setFixedHeight(7)
            bar.setStyleSheet(f"QProgressBar {{ background:{theme.BG_DEEP}; border:1px solid {theme.BORDER_SOFT}; border-radius:3px; }} QProgressBar::chunk {{ background:{theme.BLUE}; border-radius:3px; }}")
            row.addWidget(bar, 1)
            row.addWidget(_small(str(x.get("count") or 0), theme.FAINT))
            self.content_lay.addLayout(row)
        sat = [g for g in (disp.get("ngrams") or []) if float(g.get("max_share", 0)) >= 0.35][:4]
        if sat:
            self.content_lay.addWidget(_small("N-gramas saturados: " + ", ".join(f"{g.get('ngram')} ({g.get('count')})" for g in sat), theme.FAINT, wrap=True))

    def _on_term_changed(self, idx: int) -> None:
        sender = self.sender()
        if isinstance(sender, QComboBox):
            self._term = sender.itemData(idx)
        self._render_view()