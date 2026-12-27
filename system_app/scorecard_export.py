"""Exportación del Scorecard de campaña a HTML y PDF.

El HTML es autocontenible (sin recursos externos) y el PDF se renderiza con
``QTextDocument.print(QPdfWriter)`` de PyQt6, de modo que el informe se puede
archivar o compartir desde System o desde la capa MCP.  El PNG del panel se
captura desde la propia pestaña Scorecard (UI) y se guarda con
``SystemService.save_scorecard_png``.
"""
from __future__ import annotations

import html as _html
from datetime import datetime
from typing import Any

from .marketing_scorecard import BAND_LABELS, STATUS_LABELS

STATUS_COLORS = {
    "cumplida": "#1f8a5b",
    "en_ritmo": "#2477b3",
    "en_riesgo": "#c47a16",
    "no_cumplida": "#b23a48",
    "sin_datos": "#6f7b8f",
}
BAND_COLORS = {
    "fuerte": "#1f8a5b",
    "en_curso": "#2477b3",
    "en_riesgo": "#c47a16",
    "critica": "#b23a48",
    "sin_datos": "#6f7b8f",
}
SEVERITY_LABELS = {"alta": "ALTA", "media": "MEDIA", "info": "INFO", "ok": "OK"}
SEVERITY_COLORS = {"alta": "#b23a48", "media": "#c47a16", "info": "#2477b3", "ok": "#1f8a5b"}

KPI_ROWS: tuple[tuple[str, str, int | None], ...] = (
    ("vistas_video", "Vistas del video largo", 0),
    ("impresiones", "Impresiones", 0),
    ("ctr_pct", "CTR", 1),
    ("retencion_pct", "Retención", 1),
    ("duracion_media", "Duración media", None),
    ("suscriptores", "Suscriptores del canal", 0),
    ("suscriptores_delta", "Δ suscriptores", 0),
    ("shorts_vistas", "Vistas Shorts", 0),
    ("shorts_likes", "Likes Shorts", 0),
    ("tiktok_seguidores", "Seguidores TikTok", 0),
    ("tiktok_delta", "Δ TikTok", 0),
    ("tiktok_vistas", "Vistas TikTok", 0),
    ("tiktok_likes", "Likes TikTok", 0),
    ("external_pct", "Tráfico externo %", 1),
    ("external_from", "Ventana de tráfico externo", None),
)


def _e(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""))


def _fmt(value: Any, decimals: int | None = None) -> str:
    """Formatea números al estilo español (1.234,5) y escapa texto."""
    if value is None or isinstance(value, bool):
        return "—"
    if isinstance(value, (int, float)):
        dec = decimals
        if dec is None:
            dec = 0 if float(value).is_integer() else 2
        s = f"{value:,.{dec}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    return _e(value)


def _pct(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return "—"
    try:
        return _fmt(float(value) * 100.0, 1) + " %"
    except (TypeError, ValueError):
        return "—"


def _table(headers: list[str], rows: list[list[str]], widths: list[str] | None = None) -> str:
    out = ['<table border="1" cellspacing="0" cellpadding="4" width="100%">', "<tr>"]
    for i, h in enumerate(headers):
        w = f' width="{widths[i]}"' if widths and i < len(widths) else ""
        out.append(f'<th bgcolor="#e8edf6"{w}><b>{_e(h)}</b></th>')
    out.append("</tr>")
    for r in rows:
        out.append("<tr>")
        for i, cell in enumerate(r):
            out.append(f'<td valign="top">{cell}</td>')
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def _fmt_snap_time(value: Any) -> str:
    s = str(value or "")
    if "T" in s:
        d, t = s.split("T", 1)
        return f"{d} {t[:5]}"
    return s


def build_scorecard_html(data: dict[str, Any], generated_at: str | None = None) -> str:
    """Construye el informe HTML completo del scorecard (seguro para HTML y Qt)."""
    camp = data.get("campaign") or {}
    score = data.get("score") or {}
    verdict = data.get("verdict") or {}
    title = str(camp.get("title") or "Scorecard de campaña")
    episode = str(camp.get("episode") or data.get("project_id") or "")
    now_txt = datetime.now().strftime("%d-%m-%Y %H:%M")
    generated = generated_at or now_txt

    band = str(score.get("band") or "sin_datos")
    band_label = BAND_LABELS.get(band, band)
    band_color = BAND_COLORS.get(band, "#2477b3")
    score_val = score.get("value")

    meta_bits = [b for b in [
        episode,
        str(camp.get("status") or "").capitalize() or None,
        f"Proyecto: {camp.get('project_title')}" if camp.get("project_title") else None,
        f"Presupuesto: {camp.get('budget')}" if camp.get("budget") else None,
    ] if b]

    parts: list[str] = []
    parts.append('<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">')
    parts.append(f"<title>Scorecard · {_e(title)}</title>")
    parts.append(
        "<style>"
        "body{font-family:'DejaVu Sans',Arial,sans-serif;color:#1a2030;font-size:10pt;line-height:1.38;}"
        "h1{font-size:20pt;margin:0 0 2px 0;color:#101725;}h2{font-size:13pt;margin:16px 0 5px 0;color:#1c2a44;}"
        "h3{font-size:11pt;margin:12px 0 4px 0;color:#2a3650;}"
        "table{border-collapse:collapse;width:100%;}th,td{border:1px solid #c8d1e0;padding:4px 6px;"
        "font-size:9pt;vertical-align:top;}th{background:#e8edf6;text-align:left;}"
        ".muted{color:#5c687c;font-size:8.5pt;}.score{font-size:28pt;font-weight:bold;}"
        ".band{font-size:11pt;font-weight:bold;}.box{border:1px solid #c8d1e0;background:#f7f9fd;padding:8px 10px;}"
        "ul{margin:4px 0 4px 18px;padding:0;}li{margin:2px 0;}"
        "</style></head><body>"
    )
    parts.append(f"<h1>Scorecard de campaña — {_e(title)}</h1>")
    parts.append(f'<p class="muted">{_e(" · ".join(meta_bits))} · Generado: {_e(generated)}</p>')

    # ── Resumen y score ───────────────────────────────────────────────
    band_cell = f'<span class="band" style="color:{band_color}">{_e(band_label)}</span>'
    goal_counts = (
        f"Metas: {_fmt(score.get('n_goals'))} · Cumplidas: {_fmt(score.get('n_met'))} · "
        f"En ritmo: {_fmt(score.get('n_on_track'))} · En riesgo: {_fmt(score.get('n_at_risk'))} · "
        f"No cumplidas: {_fmt(score.get('n_missed'))} · Sin datos: {_fmt(score.get('n_no_data'))}"
    )
    parts.append('<table border="1" cellspacing="0" cellpadding="6" width="100%"><tr>')
    parts.append('<td width="26%" bgcolor="#f7f9fd" valign="middle">')
    if score_val is None:
        parts.append(f'<div class="score" style="color:{band_color}">—</div>')
        parts.append(f'<div>{band_cell}</div><div class="muted">Sin checkpoint posterior a la línea base</div>')
    else:
        parts.append(f'<div class="score" style="color:{band_color}">{_fmt(score_val, 1)}<span class="muted">/100</span></div>')
        parts.append(f"<div>{band_cell}</div>")
    parts.append("</td><td valign=\"top\">")
    parts.append(f'<div class="muted">{_e(goal_counts)}</div>')
    resumen = verdict.get("resumen") or ""
    veredicto = verdict.get("veredicto") or ""
    accion = verdict.get("accion_recomendada") or ""
    if resumen:
        parts.append(f"<p><b>Resumen.</b> {_e(resumen)}</p>")
    if veredicto:
        parts.append(f"<p><b>Veredicto.</b> {_e(veredicto)}</p>")
    if accion:
        parts.append(f"<p><b>Acción recomendada.</b> {_e(accion)}</p>")
    if verdict.get("manual"):
        parts.append('<p class="muted">Incluye edición manual del director.</p>')
    if verdict.get("fuente"):
        parts.append(f'<p class="muted">Fuente: {_e(verdict.get("fuente"))}</p>')
    parts.append("</td></tr></table>")

    # ── Metas ─────────────────────────────────────────────────────────
    goals = data.get("goals") or []
    if goals:
        parts.append("<h2>Metas de la campaña</h2>")
        rows = []
        for g in goals:
            st = str(g.get("status") or "sin_datos")
            st_label = STATUS_LABELS.get(st, st)
            st_color = STATUS_COLORS.get(st, "#2477b3")
            unit = str(g.get("unit") or "")
            cur = g.get("current")
            tgt = g.get("target")
            cur_txt = "—" if cur is None else f"{_fmt(cur)} {_e(unit)}".strip()
            tgt_txt = "—" if tgt is None else f"{_fmt(tgt)} {_e(unit)}".strip()
            rows.append([
                f"<b>{_e(g.get('label') or g.get('id') or '')}</b>",
                cur_txt,
                tgt_txt,
                _pct(g.get("progress")),
                f'<span style="color:{st_color}"><b>{_e(st_label)}</b></span>',
                _fmt(g.get("weight"), 1) if g.get("weight") is not None else "—",
            ])
        parts.append(_table(
            ["Meta", "Actual", "Objetivo", "Progreso", "Estado", "Peso"],
            rows, widths=["34%", "15%", "15%", "11%", "16%", "9%"],
        ))

    # ── Indicadores clave ─────────────────────────────────────────────
    kpis = data.get("kpis") or {}
    kpi_rows: list[list[str]] = []
    for key, label, dec in KPI_ROWS:
        if key in kpis and kpis.get(key) is not None:
            kpi_rows.append([_e(label), _fmt(kpis.get(key), dec)])
    reddit = kpis.get("reddit")
    if isinstance(reddit, dict):
        kpi_rows.append([
            "Reddit",
            f"{_fmt(reddit.get('posts'))} posts · {_fmt(reddit.get('puntos'))} puntos · {_fmt(reddit.get('comentarios'))} comentarios",
        ])
    quora = kpis.get("quora")
    if isinstance(quora, dict):
        kpi_rows.append(["Quora", f"{_fmt(quora.get('respuestas'))} respuestas"])
    spotify = kpis.get("spotify")
    if isinstance(spotify, dict):
        kpi_rows.append(["Spotify", f"{_fmt(spotify.get('escuchas'))} escuchas · {_fmt(spotify.get('seguidores'))} seguidores"])
    if kpi_rows:
        parts.append("<h2>Indicadores clave</h2>")
        # dos columnas de pares para ahorrar espacio
        half = (len(kpi_rows) + 1) // 2
        left, right = kpi_rows[:half], kpi_rows[half:]
        rows = []
        for i in range(half):
            l = left[i]
            r = right[i] if i < len(right) else ["", ""]
            rows.append([f"<b>{l[0]}</b>", l[1], f"<b>{r[0]}</b>", r[1]])
        parts.append(_table(["Indicador", "Valor", "Indicador", "Valor"], rows,
                            widths=["23%", "27%", "23%", "27%"]))

    # ── Alertas ───────────────────────────────────────────────────────
    alerts = data.get("alerts") or []
    parts.append("<h2>Alertas</h2>")
    if alerts:
        parts.append("<ul>")
        for a in alerts:
            sev = str(a.get("severity") or "info")
            parts.append(
                f'<li><span style="color:{SEVERITY_COLORS.get(sev, "#5c687c")}">'
                f'<b>[{_e(SEVERITY_LABELS.get(sev, sev.upper()))}]</b></span> {_e(a.get("text") or "")}</li>'
            )
        parts.append("</ul>")
    else:
        parts.append('<p class="muted">Sin alertas activas.</p>')

    # ── Piezas (Shorts / TikTok) ──────────────────────────────────────
    pieces = data.get("pieces") or {}
    shorts = pieces.get("shorts") or []
    tiktok = pieces.get("tiktok") or []
    if shorts or tiktok:
        parts.append("<h2>Piezas publicadas</h2>")
    if shorts:
        parts.append("<h3>Shorts de YouTube</h3>")
        rows = []
        for p in shorts:
            rows.append([
                _e(p.get("titulo_corto") or p.get("titulo") or p.get("id") or "—"),
                _fmt(p.get("vistas"), 0),
                _fmt(p.get("likes"), 0),
                _fmt(p.get("retencion_pct"), 1) + " %" if p.get("retencion_pct") is not None else "—",
                _fmt(p.get("suscriptores"), 0) if p.get("suscriptores") is not None else "—",
            ])
        parts.append(_table(["Short", "Vistas", "Likes", "Retención", "Subs"], rows,
                            widths=["46%", "14%", "12%", "14%", "14%"]))
    if tiktok:
        parts.append("<h3>TikTok</h3>")
        rows = []
        for p in tiktok:
            rows.append([
                _e(p.get("titulo_corto") or p.get("titulo") or p.get("id") or "—"),
                _fmt(p.get("vistas"), 0),
                _fmt(p.get("likes"), 0),
            ])
        parts.append(_table(["Video", "Vistas", "Likes"], rows, widths=["68%", "16%", "16%"]))

    # ── Tráfico ───────────────────────────────────────────────────────
    traffic = data.get("traffic") or {}
    sources = traffic.get("sources") or []
    if sources or traffic.get("external_pct") is not None:
        parts.append("<h2>Fuentes de tráfico</h2>")
        rows = [[_e(s.get("label") or s.get("source") or "—"), _fmt(s.get("pct"), 1) + " %"] for s in sources]
        if rows:
            parts.append(_table(["Fuente", "%"], rows, widths=["78%", "22%"]))
        extra = []
        if traffic.get("external_pct") is not None:
            extra.append(f"Tráfico externo: {_fmt(traffic.get('external_pct'), 1)} %")
        if traffic.get("target_external_pct") is not None:
            extra.append(f"objetivo: {_fmt(traffic.get('target_external_pct'), 1)} %")
        if extra:
            parts.append(f'<p class="muted">{_e(" · ".join(extra))}</p>')

    # ── Checkpoints ───────────────────────────────────────────────────
    snapshots = data.get("snapshots") or []
    if snapshots:
        parts.append("<h2>Línea base y checkpoints</h2>")
        rows = []
        for s in snapshots:
            video = s.get("video") if isinstance(s.get("video"), dict) else {}
            channel = s.get("channel") if isinstance(s.get("channel"), dict) else {}
            tk = s.get("tiktok") if isinstance(s.get("tiktok"), dict) else {}
            rows.append([
                _e(s.get("label") or "—"),
                _e(_fmt_snap_time(s.get("captured_at"))),
                _fmt(s.get("hours_from_start"), 1),
                _pct(s.get("window_pct")),
                _fmt(video.get("vistas"), 0),
                _fmt(channel.get("suscriptores"), 0),
                _fmt(s.get("shorts_total_vistas"), 0),
                _fmt(tk.get("total_vistas"), 0),
            ])
        parts.append(_table(
            ["Checkpoint", "Capturado", "Horas", "Ventana", "Vistas EP", "Subs", "Shorts", "TikTok"],
            rows, widths=["13%", "18%", "9%", "11%", "12%", "9%", "14%", "14%"],
        ))
        # nota manual del checkpoint si existe
        notes = [f"{s.get('label')}: {s.get('note')}" for s in snapshots if s.get("note")]
        if notes:
            parts.append(f'<p class="muted">{_e(" · ".join(notes))}</p>')

    # ── Pie de página ─────────────────────────────────────────────────
    parts.append('<hr><p class="muted">'
                 f'Esquema {_e(data.get("schema") or "")} · '
                 f'Archivos fuente: {len(data.get("source_files") or [])} · '
                 f'{_e(data.get("limits") or "")}<br>'
                 'Exportado por MERIDIANO System · los informes Markdown originales no se modifican.'
                 "</p>")
    parts.append("</body></html>")
    return "".join(parts)


def render_pdf_bytes(html: str) -> bytes:
    """Renderiza *html* a PDF A4 (bytes) usando QTextDocument + QPdfWriter."""
    import os

    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF
    from PyQt6.QtGui import QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument

    app = QGuiApplication.instance()
    if app is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QGuiApplication([])  # noqa: F841 - keep alive while rendering

    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buf)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)
    writer.setResolution(150)
    writer.setTitle("Scorecard de campaña · MERIDIANO")
    doc = QTextDocument()
    doc.setHtml(html)
    doc.print(writer)
    buf.close()
    return bytes(ba)