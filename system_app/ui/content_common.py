"""Utilidades compartidas por las vistas de Contenido."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QGuiApplication
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .. import theme
from ..dialogs import form_dialog
from ..widgets import Toast, label

STRUCTURAL_KEYS = {
    "id", "project_id", "kind", "rel_path", "abs_path", "media", "_overrides", "cues",
    "chapters", "urls", "raw", "extra", "value_note", "has_pdf", "pdf_rel", "used_in_project",
    "n_cues", "cue_total_s", "is_audio", "is_own", "sidecar", "has_sidecar", "is_audio",
}


class MetaGrid(QWidget):
    """Rejilla compacta de metadatos etiqueta → valor (1 o 2 columnas)."""
    def __init__(self, items: list[tuple[str, str]], columns: int = 2, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(8)
        for i, (k, v) in enumerate(items):
            row, col = divmod(i, columns)
            cell = QWidget()
            h = QHBoxLayout(cell)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            kl = QLabel(str(k))
            kl.setFont(theme.font(10.5, QFont.Weight.Medium))
            kl.setStyleSheet(f"color:{theme.FAINT};")
            kl.setFixedWidth(112)
            kl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            vl = QLabel(str(v) if v not in (None, "") else "—")
            vl.setFont(theme.font(12))
            vl.setStyleSheet(f"color:{theme.TEXT};")
            vl.setWordWrap(True)
            vl.setMinimumWidth(0)
            vl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            h.addWidget(kl)
            h.addWidget(vl, 1)
            cell.setMinimumWidth(0)
            cell.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            grid.addWidget(cell, row, col)
        for c in range(columns):
            grid.setColumnStretch(c, 1)


def card_frame(parent=None, padding=(18, 16, 18, 16), spacing: int = 11) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame(parent)
    card.setProperty("role", "card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(*padding)
    lay.setSpacing(spacing)
    return card, lay


def detail_scroll(host: QWidget, margins=(0, 0, 8, 14)) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    lay = QVBoxLayout(host)
    lay.setContentsMargins(*margins)
    lay.setSpacing(12)
    scroll.setWidget(host)
    return scroll


def copy_text(widget: QWidget, text: str, message: str = "Copiado al portapapeles") -> None:
    if not text:
        Toast.show(widget, "No hay texto para copiar.", "info")
        return
    QGuiApplication.clipboard().setText(text)
    Toast.show(widget, message)


def open_local(path: str | Path) -> bool:
    p = Path(path)
    if not p.exists():
        return False
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def open_url(url: str) -> bool:
    if not url:
        return False
    return QDesktopServices.openUrl(QUrl(url))


def human_bps(kbps) -> str:
    if not kbps:
        return "—"
    return f"{kbps / 1000:.2f} Mbps" if kbps >= 1000 else f"{kbps} kbps"


def channel_label(n) -> str:
    n = n or 0
    return {1: "Mono", 2: "Estéreo"}.get(n, f"{n} canales")


def edit_asset_dialog(parent: QWidget, service, asset: dict, kind: str, on_saved: Callable[[str], None] | None = None) -> None:
    """Edición manual de todos los metadatos descriptivos + campos extra clave: valor."""
    handled: set[str] = set()
    fields: list[dict] = []
    if kind == "clip":
        fields += [
            {"key": "title", "label": "Título", "type": "text", "value": asset.get("title", "")},
            {"key": "creator", "label": "Creador / Autor", "type": "text", "value": asset.get("creator", "")},
            {"key": "source", "label": "Fuente / URL", "type": "text", "value": asset.get("source", "")},
            {"key": "license", "label": "Licencia", "type": "text", "value": asset.get("license", "")},
            {"key": "date", "label": "Fecha (consulta o creación)", "type": "text", "value": asset.get("date", "")},
            {"key": "description", "label": "Descripción", "type": "textarea", "height": 76, "value": asset.get("description", "")},
            {"key": "credit_line", "label": "Crédito en pantalla", "type": "text", "value": asset.get("credit_line", "")},
            {"key": "attribution_text", "label": "Cita / atribución completa", "type": "textarea", "height": 74, "value": asset.get("attribution_text", "")},
            {"key": "notes", "label": "Notas del director", "type": "textarea", "height": 64, "value": asset.get("notes", "")},
        ]
        handled |= {"title", "creator", "source", "license", "date", "description", "credit_line", "attribution_text", "notes"}
    elif kind == "voice":
        fields += [
            {"key": "title", "label": "Título", "type": "text", "value": asset.get("title", "")},
            {"key": "chapter_title", "label": "Capítulo", "type": "text", "value": asset.get("chapter_title", "")},
            {"key": "text", "label": "Texto narrado", "type": "textarea", "height": 150, "value": asset.get("text", "")},
            {"key": "creator", "label": "Creador / Voz", "type": "text", "value": asset.get("creator", "")},
            {"key": "engine", "label": "Motor TTS", "type": "text", "value": asset.get("engine", "")},
            {"key": "license", "label": "Licencia", "type": "text", "value": asset.get("license", "")},
            {"key": "notes", "label": "Notas del director", "type": "textarea", "height": 64, "value": asset.get("notes", "")},
        ]
        handled |= {"title", "chapter_title", "text", "creator", "engine", "license", "notes"}
    elif kind == "music":
        fields += [
            {"key": "title", "label": "Título", "type": "text", "value": asset.get("title", "")},
            {"key": "creator", "label": "Autor / Artista", "type": "text", "value": asset.get("creator", "")},
            {"key": "source", "label": "Fuente / URL", "type": "text", "value": asset.get("source", "")},
            {"key": "license", "label": "Licencia", "type": "text", "value": asset.get("license", "")},
            {"key": "mood", "label": "Mood", "type": "text", "value": asset.get("mood", "")},
            {"key": "episodes", "label": "Episodios donde se usa", "type": "text", "value": asset.get("episodes", "")},
            {"key": "date", "label": "Fecha de descarga / consulta", "type": "text", "value": asset.get("date", "")},
            {"key": "description", "label": "Descripción", "type": "textarea", "height": 64, "value": asset.get("description", "")},
            {"key": "attribution_text", "label": "Atribución completa (TASL)", "type": "textarea", "height": 76, "value": asset.get("attribution_text", "")},
            {"key": "credit_line", "label": "Crédito en pantalla", "type": "text", "value": asset.get("credit_line", "")},
            {"key": "notes", "label": "Notas del director", "type": "textarea", "height": 64, "value": asset.get("notes", "")},
        ]
        handled |= {"title", "creator", "source", "license", "mood", "episodes", "date", "description", "attribution_text", "credit_line", "notes"}
    elif kind == "paper":
        fields += [
            {"key": "code", "label": "Código", "type": "text", "value": asset.get("code", "")},
            {"key": "title", "label": "Fuente / Obra", "type": "text", "value": asset.get("title", "")},
            {"key": "group", "label": "Grupo / Capítulo", "type": "text", "value": asset.get("group", "")},
            {"key": "level", "label": "Nivel de confianza", "type": "combo", "value": asset.get("level", "—"),
             "options": [("A · fuente primaria", "A"), ("B · revisión académica", "B"), ("C · prensa / contexto", "C"), ("Sin nivel", "—")]},
            {"key": "url", "label": "URL principal (o enlace)", "type": "text", "value": asset.get("url", "")},
            {"key": "annotation", "label": "Anotación · qué dato sostiene", "type": "textarea", "height": 92, "value": asset.get("annotation", "")},
            {"key": "date", "label": "Fecha de consulta", "type": "text", "value": asset.get("date", "")},
            {"key": "notes", "label": "Notas del director", "type": "textarea", "height": 64, "value": asset.get("notes", "")},
        ]
        handled |= {"code", "title", "group", "level", "url", "annotation", "date", "notes"}
    # campos extra escalares (todo editable manualmente)
    extra_lines = []
    for k, v in asset.items():
        if k in handled or k in STRUCTURAL_KEYS or k.startswith("_"):
            continue
        if isinstance(v, (str, int, float)) and not isinstance(v, bool):
            sval = str(v)
            if len(sval) <= 600:
                extra_lines.append(f"{k}: {sval}")
    fields.append({
        "key": "extras", "label": "Otros campos editables (clave: valor, uno por línea)",
        "type": "textarea", "height": 128, "value": "\n".join(extra_lines),
        "hint": "Incluye formato, duración, descripción, cambios, comprobante, etc. Los campos técnicos del archivo se recalculan al reindexar.",
    })
    values = form_dialog(parent, "Editar metadatos", "Los cambios se guardan como overrides manuales en SQLite y se exportan a la bandeja de OpenCode.",
                         fields, save_text="Guardar metadatos", width=660, height=720)
    if not values:
        return
    overrides: dict = {}
    for k, v in values.items():
        if k == "extras":
            continue
        overrides[k] = v
    for line in (values.get("extras") or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        if not key or key in ("id", "project_id", "kind", "rel_path", "abs_path", "media", "_overrides"):
            continue
        overrides[key] = val.strip()
    try:
        service.save_asset_overrides(asset["id"], overrides)
    except Exception as exc:
        Toast.show(parent, f"No se pudo guardar: {exc}", "error", 4000)
        return
    Toast.show(parent, "Metadatos guardados · cambios manuales aplicados")
    if on_saved:
        on_saved(asset["id"])