"""Diseños visuales asociados a fragmentos de un guion.

Un «diseño visual» es una nota del director anclada a un trozo exacto del guion
(cita + offsets + líneas) con una descripción de lo que debe verse y adjuntos
de imagen y video. El editor de guion la crea seleccionando texto; la bandeja
de OpenCode y el MCP la exponen asociada al fragmento para implementarla.
"""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path

SCRIPT_DESIGN_KINDS: dict[str, str] = {
    "visual": "Diseño visual",
    "animacion": "Animación",
    "imagen": "Imagen",
    "video": "Video",
    "rotulo": "Rótulo",
    "transicion": "Transición",
    "grafico": "Gráfico",
    "mapa": "Mapa",
    "otro": "Otro",
}

SCRIPT_DESIGN_STATUSES: dict[str, str] = {
    "abierto": "Abierto",
    "implementado": "Implementado",
    "descartado": "Descartado",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".svg"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpg", ".mpeg"}

MAX_QUOTE_CHARS = 1200
MAX_ATTACH_VERSION_BYTES = 150 * 1024 * 1024


def normalize_text(text: str | None) -> str:
    """Normaliza saltos de línea para que los offsets sean estables."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def media_kind(path: str | Path) -> str:
    """Clasifica un archivo adjunto como 'imagen', 'video' u 'otro'."""
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return "imagen"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return "otro"


def media_mime(path: str | Path) -> str:
    return mimetypes.guess_type(str(path))[0] or ""


def safe_filename(name: str) -> str:
    """Nombre de archivo seguro (sin rutas ni caracteres problemáticos)."""
    base = Path(str(name).replace("\\", "/")).name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(base).stem).strip("._-") or "archivo"
    ext = re.sub(r"[^A-Za-z0-9.]+", "", Path(base).suffix.lower())[:12]
    return f"{stem[:80]}{ext}"


def clip_quote(quote: str, max_chars: int = MAX_QUOTE_CHARS) -> str:
    quote = normalize_text(quote).strip()
    if len(quote) <= max_chars:
        return quote
    return quote[: max_chars - 1].rstrip() + "…"


def line_numbers_for_range(text: str, start: int, end: int) -> tuple[int, int]:
    """Devuelve (línea_inicio, línea_fin) 1-based inclusivas para [start, end)."""
    text = normalize_text(text)
    n = len(text)
    start = max(0, min(int(start), n))
    end = max(start, min(int(end), n))
    # si el rango termina justo al inicio de la línea siguiente, no contarla
    end_probe = end - 1 if end > start else start
    first = text.count("\n", 0, start) + 1
    last = text.count("\n", 0, max(start, end_probe)) + 1
    return first, max(first, last)


def _find_all(haystack: str, needle: str) -> list[int]:
    if not needle:
        return []
    out: list[int] = []
    pos = haystack.find(needle)
    while pos >= 0:
        out.append(pos)
        pos = haystack.find(needle, pos + 1)
    return out


def _regex_from_tokens(quote: str) -> re.Pattern[str] | None:
    tokens = quote.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    return re.compile(pattern)


def anchor_quote(text: str, quote: str, start_offset: int | None = None,
                 end_offset: int | None = None) -> tuple[int, int, bool]:
    """Localiza una cita en el texto.

    Devuelve (start, end, ok). Estrategia:
    1. Si los offsets sugeridos coinciden exactamente con la cita, se mantienen.
    2. Búsqueda exacta; si hay varias, la más cercana al offset anterior.
    3. Búsqueda tolerante a cambios de espacios/saltos de línea.
    4. Si no se encuentra, conserva los offsets sugeridos (acotados) con ok=False.
    """
    text = normalize_text(text)
    quote = normalize_text(quote)
    hint = None if start_offset is None else max(0, min(int(start_offset), len(text)))
    hint_end = None if end_offset is None else max(0, min(int(end_offset), len(text)))
    if not quote:
        s = hint or 0
        e = max(s, hint_end if hint_end is not None else s)
        return s, e, False

    if hint is not None and text[hint:hint + len(quote)] == quote:
        return hint, hint + len(quote), True

    def nearest(positions: list[int]) -> int:
        if hint is None:
            return positions[0]
        return min(positions, key=lambda p: (abs(p - hint), p))

    exact = _find_all(text, quote)
    if exact:
        s = nearest(exact)
        return s, s + len(quote), True

    regex = _regex_from_tokens(quote)
    if regex is not None:
        matches = list(regex.finditer(text))
        if matches:
            m = min(matches, key=lambda x: (abs(x.start() - (hint or 0)), x.start()))
            return m.start(), m.end(), True

    s = hint or 0
    e = max(s, hint_end if hint_end is not None else min(len(text), s + len(quote)))
    e = min(e, len(text))
    return s, e, False


def find_quote_range(text: str, quote: str, start_offset: int | None = None) -> tuple[int, int, bool]:
    """Alias semántico para la UI (mismo comportamiento que anchor_quote)."""
    return anchor_quote(text, quote, start_offset=start_offset)


def reanchor_changes(designs: list[dict], new_text: str) -> list[dict]:
    """Calcula los cambios de ancla de una lista de diseños sobre un texto nuevo.

    Devuelve una lista de dicts con id y los campos actualizados
    (start_offset, end_offset, line_start, line_end, anchor_ok, quote).
    """
    text = normalize_text(new_text)
    changes: list[dict] = []
    for d in designs:
        quote = normalize_text(d.get("quote", ""))
        s, e, ok = anchor_quote(text, quote, d.get("start_offset"), d.get("end_offset"))
        quote_effective = quote or text[s:e]
        ls, le = line_numbers_for_range(text, s, e)
        change = {
            "id": d["id"],
            "start_offset": s,
            "end_offset": e,
            "line_start": ls,
            "line_end": le,
            "anchor_ok": 1 if ok else 0,
            "quote": quote_effective,
        }
        old = (
            int(d.get("start_offset") or 0), int(d.get("end_offset") or 0),
            int(d.get("line_start") or 0), int(d.get("line_end") or 0),
            int(bool(d.get("anchor_ok", 1))),
            normalize_text(d.get("quote", "")),
        )
        new = (s, e, ls, le, 1 if ok else 0, quote_effective)
        if old != new:
            changes.append(change)
    return changes


def excerpt_for_export(quote: str, max_chars: int = 420) -> str:
    """Cita de una línea para la bandeja de OpenCode."""
    q = re.sub(r"\s+", " ", normalize_text(quote)).strip()
    if len(q) > max_chars:
        q = q[: max_chars - 1].rstrip() + "…"
    return q
