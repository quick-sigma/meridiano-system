"""Scorecard de campaña de marketing: extrae un resumen estructurado y graficable
desde los artefactos existentes de cada campaña sin alterar los informes Markdown.

Fuentes (todas opcionales y heterogéneas entre episodios):
- ``CAMPANA.md``: título, estado, inicio y objetivos (metas).
- ``baseline_*.json``: línea base previa a la campaña.
- ``resultados/*.json``: checkpoints (0h, 24h, 48h, 72h, lanzamiento...).
- informes Markdown / tabla ``reports`` de SQLite: resumen, veredicto y acción.

El resultado es un JSON versionable (``scorecard.json``) con esquema
``meridiano.scorecard/1``. Lo que no se puede leer con confianza queda en
``None`` y se muestra como «sin dato»; nunca se inventan cifras.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .ingest import fmt_duration, human_size, read_json, read_text

SCHEMA = "meridiano.scorecard/1"
DEFAULT_WINDOW_HOURS = 168.0  # 7 días

MONTHS_ES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}

GOAL_STATUSES = ("cumplida", "en_ritmo", "en_riesgo", "no_cumplida", "sin_datos")
STATUS_LABELS = {
    "cumplida": "Cumplida", "en_ritmo": "En ritmo", "en_riesgo": "En riesgo",
    "no_cumplida": "No cumplida", "sin_datos": "Sin datos",
}
BAND_LABELS = {
    "fuerte": "Fuerte", "en_curso": "En curso", "en_riesgo": "En riesgo",
    "critica": "Crítica", "sin_datos": "Sin datos",
}
ALERT_SEVERITIES = ("alta", "media", "info", "ok")

SOURCE_LABELS_ES = {
    "videos_sugeridos": "Sugeridos", "exploracion": "Exploración", "busqueda_youtube": "Búsqueda",
    "busqueda": "Búsqueda", "directo_desconocido": "Directo", "paginas_exploracion": "Páginas del canal",
    "paginas_canal": "Páginas del canal", "sitios_externos_apps": "Sitios externos",
    "otros": "Otros", "otras": "Otros", "shorts_feed": "Shorts feed",
    "otras_funciones_youtube": "Otras funciones",
}

BENCHMARKS = {
    "vistas_video": {"value": 180, "text": "Ref. 180 vistas · 1.er mes", "source": "vidIQ 2026"},
    "shorts_vistas": {"value": 1362, "text": "Ref. 1.362 · 1.er Short", "source": "vidIQ 2026"},
    "ctr": {"range": [3.0, 5.0], "text": "Ref. 3–5 % CTR documental", "source": "Vaatik 2026"},
    "retencion": {"value": 15, "text": "Meta interna ≥15 %", "source": "Estrategia"},
    "shorts_retencion": {"range": [65.0, 75.0], "text": "Ref. 65–75 % retención", "source": "Industria"},
    "suscriptores": {"range": [10, 100], "text": "Ref. 10–100 subs/mes", "source": "ContentStudio"},
}

TITLE_HINTS = ("efectividad", "lanzamiento", "promoción", "promocion", "estado", "promociones")

GOAL_ORDER = ["vistas_video", "ctr", "retencion", "suscriptores", "shorts_vistas", "tiktok_seguidores", "trafico_externo"]


# ----------------------------------------------------------------------- utils
def _num(value: Any) -> float | None:
    """Convierte a float tolerando '1.500', '1,5', '3.5 %', etc. None si no es número."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    s = str(value).strip().replace("%", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif re.fullmatch(r"\d{1,3}\.\d{3}", s):
        # formato español 1.500 (miles)
        s = s.replace(".", "")
    try:
        v = float(s)
        return v if not (math.isnan(v) or math.isinf(v)) else None
    except ValueError:
        return None


def _pct_from_duration(text: Any) -> float | None:
    """Extrae el porcentaje de retención de textos como '14:49 (25%)'."""
    if not isinstance(text, str):
        return None
    m = re.search(r"\((\d+(?:[.,]\d+)?)\s*%\)", text)
    return _num(m.group(1)) if m else None


def _clean_md(text: str) -> str:
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text or "")
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)", "", t)
    t = re.sub(r"^[>\-\*\d\.\)\s]+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    s = str(value).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=-3)))
        return dt
    except ValueError:
        pass
    m = re.search(r"(\d{1,2})-([a-zA-Z]{3})-(\d{4})(?:\s+(\d{1,2}):(\d{2}))?", s)
    if m and m.group(2).lower() in MONTHS_ES:
        hh = int(m.group(4) or 0)
        mm = int(m.group(5) or 0)
        return datetime(int(m.group(3)), MONTHS_ES[m.group(2).lower()], int(m.group(1)), hh, mm,
                        tzinfo=timezone(timedelta(hours=-3)))
    return None


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def _canon_short_id(raw: str) -> str:
    return re.sub(r"[-_]", "", str(raw))


def _parse_episode_from_name(name: str) -> str:
    m = re.search(r"(\d+)", name)
    return f"EP{int(m.group(1)):02d}" if m else "EP??"


def _find_video_metrics(raw: dict) -> dict:
    """Busca el bloque de métricas del video largo entre las variantes conocidas."""
    for k, v in raw.items():
        if re.fullmatch(r"youtube_ep\d+", k or "", flags=re.I) and isinstance(v, dict):
            return v
    yt = raw.get("youtube")
    if isinstance(yt, dict):
        for k, v in yt.items():
            if isinstance(v, dict) and (str(k).startswith("metricas") or "vistas" in v):
                return v
        if "vistas" in yt:
            return yt
    return {}


def _normalize_sources(raw_sources: Any) -> dict[str, float]:
    out: dict[str, float] = {}
    if not isinstance(raw_sources, dict):
        return out
    for k, v in raw_sources.items():
        n = _num(v)
        if n is None:
            continue
        label = SOURCE_LABELS_ES.get(str(k).lower(), str(k).replace("_", " ").capitalize())
        out[label] = round(out.get(label, 0.0) + n, 2)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _normalize_shorts(raw: dict) -> tuple[list[dict], dict]:
    sections = [(k, v) for k, v in raw.items() if str(k).startswith("youtube_shorts") and isinstance(v, dict)]
    pieces: list[dict] = []
    totals = {"vistas": None, "likes": None, "suscriptores": None}
    for _sec, data in sections:
        for k, v in data.items():
            lk = str(k).lower()
            if lk == "total_vistas":
                n = _num(v)
                if n is not None:
                    totals["vistas"] = n
                continue
            if lk == "total_likes":
                n = _num(v)
                if n is not None:
                    totals["likes"] = n
                continue
            if lk in ("total_suscriptores", "total_subs"):
                n = _num(v)
                if n is not None:
                    totals["suscriptores"] = n
                continue
            if lk == "nota":
                continue
            item: dict | None = None
            if isinstance(v, dict) and ("vistas" in v or "vistas_analytics" in v):
                ret = _num(v.get("se_quedaron_pct"))
                item = {
                    "id": _canon_short_id(k), "display_id": str(k),
                    "titulo": v.get("titulo") or "",
                    "vistas": _num(v.get("vistas", v.get("vistas_analytics"))),
                    "likes": _num(v.get("likes")),
                    "retencion_pct": ret,
                    "suscriptores": _num(v.get("suscriptores", v.get("suscriptores_ganados"))),
                }
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                item = {
                    "id": _canon_short_id(k), "display_id": str(k), "titulo": "",
                    "vistas": float(v), "likes": None, "retencion_pct": None, "suscriptores": None,
                }
            if item and item.get("vistas") is not None:
                pieces.append(item)
    # dedupe por id canónico (mantener el primero con más campos)
    seen: dict[str, dict] = {}
    for p in pieces:
        prev = seen.get(p["id"])
        if prev is None:
            seen[p["id"]] = p
        else:
            for kk in ("vistas", "likes", "retencion_pct", "suscriptores", "titulo"):
                if prev.get(kk) in (None, "") and p.get(kk) not in (None, ""):
                    prev[kk] = p[kk]
    merged = list(seen.values())
    if totals["vistas"] is None and merged:
        vals = [p["vistas"] for p in merged if p.get("vistas") is not None]
        totals["vistas"] = float(sum(vals)) if vals else None
    if totals["likes"] is None and merged:
        vals = [p["likes"] for p in merged if p.get("likes") is not None]
        if vals:
            totals["likes"] = float(sum(vals))
    return merged, totals


def _normalize_tiktok(raw: dict) -> dict:
    tk = raw.get("tiktok") if isinstance(raw.get("tiktok"), dict) else {}
    seguidores = _num(tk.get("seguidores"))
    videos: list[dict] = []
    list_keys = [k for k in tk if isinstance(tk.get(k), list) or k.lower().startswith("videos") and isinstance(tk.get(k), dict)]
    for k in list_keys:
        v = tk.get(k)
        items = v if isinstance(v, list) else [v]
        for it in items:
            if not isinstance(it, dict):
                continue
            vid = it.get("id") or (re.search(r"/video/(\d+)", str(it.get("url", ""))).group(1) if re.search(r"/video/(\d+)", str(it.get("url", ""))) else "")
            item = {
                "id": str(vid), "url": it.get("url") or "",
                "titulo": it.get("titulo") or "", "short": it.get("short") or "",
                "vistas": _num(it.get("vistas")), "likes": _num(it.get("likes")),
            }
            if item["vistas"] is not None and item["id"]:
                videos.append(item)
    # totales
    vistas_total = None
    for k, v in tk.items():
        if str(k).lower().endswith("total_vistas"):
            vistas_total = _num(v)
            break
    if vistas_total is None:
        vistas_total = _num(tk.get("vistas_totales"))
    likes_total = None
    for k, v in tk.items():
        if str(k).lower().endswith("total_likes"):
            likes_total = _num(v)
            break
    if likes_total is None:
        likes_total = _num(tk.get("likes_total"))
    if vistas_total is None and videos:
        vals = [x["vistas"] for x in videos if x["vistas"] is not None]
        vistas_total = float(sum(vals)) if vals else None
    if likes_total is None and videos:
        vals = [x["likes"] for x in videos if x["likes"] is not None]
        if vals:
            likes_total = float(sum(vals))
    n_videos = len(videos) or _num(tk.get("videos_totales")) or _num(tk.get("publicaciones")) or _num(tk.get("videos_publicados"))
    return {
        "seguidores": seguidores, "vistas": vistas_total, "likes": likes_total,
        "n_videos": int(n_videos) if n_videos is not None else (len(videos) or None),
        "videos": videos,
    }


def _normalize_reddit(raw: dict) -> dict:
    rd = raw.get("reddit") if isinstance(raw.get("reddit"), dict) else {}
    posts, puntos, comentarios = 0, 0.0, 0.0
    has_num = False
    for k, v in rd.items():
        if isinstance(v, dict):
            posts += 1
            if _num(v.get("puntos")) is not None:
                puntos += _num(v.get("puntos")) or 0.0
                has_num = True
            if _num(v.get("comentarios")) is not None:
                comentarios += _num(v.get("comentarios")) or 0.0
                has_num = True
        elif isinstance(v, (int, float)) and "post" in str(k).lower():
            posts += int(v)
            has_num = True
    return {"posts": posts, "puntos": puntos if has_num else None, "comentarios": comentarios if has_num else None}


def normalize_snapshot(raw: dict, label: str | None = None, source_file: str = "",
                       kind_hint: str | None = None) -> dict:
    """Normaliza un baseline o checkpoint heterogéneo al formato interno."""
    raw = raw if isinstance(raw, dict) else {}
    raw_label = raw.get("checkpoint")
    if label is None:
        label = str(raw_label) if raw_label is not None else "Checkpoint"
    label = re.sub(r"\s*\(.*?\)\s*", "", label).strip() or "Checkpoint"
    if label.lower() in ("base", "baseline", "línea base", "linea base"):
        kind = "base"
        label = "Base"
    elif "lanzamiento" in label.lower():
        kind = "lanzamiento"
    else:
        kind = kind_hint or ("base" if label.lower() == "base" else "checkpoint")
    v = _find_video_metrics(raw)
    video = {
        "id": v.get("id") or "",
        "vistas": _num(v.get("vistas")),
        "horas": _num(v.get("horas_vistas", v.get("horas"))),
        "impresiones": _num(v.get("impresiones_exactas_cierre_24dic", v.get("impresiones"))),
        "ctr_pct": _num(v.get("ctr_pct")),
        "retencion_pct": _num(v.get("retencion_pct")),
        "duracion_media": v.get("duracion_media") or "",
        "likes": _num(v.get("likes")),
        "suscriptores_ganados": _num(v.get("suscriptores_ganados")),
        "external_pct": _num(v.get("external_pct")),
        "fuentes": _normalize_sources(v.get("fuentes_pct")),
    }
    if video["retencion_pct"] is None:
        video["retencion_pct"] = _pct_from_duration(video["duracion_media"])
    if video["external_pct"] is None and video["fuentes"].get("Sitios externos") is not None:
        video["external_pct"] = video["fuentes"]["Sitios externos"]
    canal_raw = raw.get("youtube_canal") if isinstance(raw.get("youtube_canal"), dict) else {}
    channel = {
        "suscriptores": _num(canal_raw.get("suscriptores")),
        "vistas_7d": _num(canal_raw.get("vistas_7d", canal_raw.get("vistas_7d_aprox"))),
        "horas_7d": _num(canal_raw.get("horas_vistas_7d", canal_raw.get("horas_7d"))),
    }
    shorts, stot = _normalize_shorts(raw)
    tiktok = _normalize_tiktok(raw)
    reddit = _normalize_reddit(raw)
    quora_raw = raw.get("quora") if isinstance(raw.get("quora"), dict) else {}
    q = _num(quora_raw.get("respuestas", raw.get("quora_respuestas")))
    spotify_raw = raw.get("spotify") if isinstance(raw.get("spotify"), dict) else {}
    spotify = {"escuchas": _num(spotify_raw.get("escuchas")), "seguidores": _num(spotify_raw.get("seguidores"))}
    captured = raw.get("capturado_en") or raw.get("fecha") or raw.get("capturado") or ""
    return {
        "label": label, "kind": kind, "captured_at": str(captured) if captured else None,
        "source_file": source_file,
        "channel": channel, "video": video,
        "shorts": shorts,
        "shorts_total_vistas": stot["vistas"], "shorts_total_likes": stot["likes"],
        "shorts_total_suscriptores": stot["suscriptores"],
        "tiktok": tiktok,
        "reddit": reddit, "quora": {"respuestas": q}, "spotify": spotify,
        "campaign_start": raw.get("campana_inicio") or "",
        "note": raw.get("nota") or raw.get("observaciones") or (raw.get("youtube_ep01", {}) or {}).get("nota", "") if isinstance(raw.get("youtube_ep01"), dict) else (raw.get("nota") or raw.get("observaciones") or ""),
    }


# -------------------------------------------------------------- campaign meta
def campaign_from_dirname(name: str) -> dict:
    ep = _parse_episode_from_name(name)
    return {"episode": ep, "project_id": f"ep{ep[-2:]}" if ep[-2:].isdigit() else name.lower()}


def parse_campaign_header(md_text: str, dirname: str) -> dict:
    title = ""
    for ln in md_text.splitlines():
        if ln.startswith("# "):
            title = _clean_md(ln[2:])
            break
    title = re.sub(r"\s*\(MERIDIANO\)\s*$", "", title).strip()
    status = ""
    m = re.search(r"\*\*Estado:\*\*\s*([A-ZÁÉÍÓÚa-záéíóú]+)", md_text)
    if m:
        status = m.group(1).strip().upper()
    start = None
    m = re.search(r"\*\*Inicio:\*\*\s*(\d{1,2}-[a-z]{3}-\d{4}(?:\s+\d{1,2}:\d{2})?)", md_text, re.I)
    if m:
        start = _parse_dt(m.group(1).strip())
    window_hours = DEFAULT_WINDOW_HOURS
    m = re.search(r"\((\d+)\s*d[ií]as?\b", md_text)
    if m:
        window_hours = float(int(m.group(1)) * 24)
    budget = ""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*USD", md_text)
    if m:
        budget = f"{m.group(1)} USD"
    return {"title": title, "status": status, "start": start, "window_hours": window_hours, "budget": budget}


def parse_goals_from_text(md_text: str) -> dict[str, dict]:
    """Extrae las metas de 7 días del objetivo de la campaña (texto en español)."""
    flat = re.sub(r"\*+", "", md_text or "")
    # limitar al bloque del objetivo (si existe) para no capturar cifras del historial
    m_obj = re.search(r"##[^\n]*Objetivo[^\n]*\n(.+?)(?=\n##\s|\Z)", flat, re.S | re.I)
    scope = m_obj.group(1) if m_obj else flat
    goals: dict[str, dict] = {}

    def _goal_num(raw: str) -> float | None:
        s = str(raw).strip()
        # separadores de miles: 1.500 / 1,500 (seguido de 3 dígitos)
        s = re.sub(r"(?<=\d)[.,](?=\d{3}(?:\D|$))", "", s)
        return _num(s)

    def grab(metric: str, pattern: str, flags: int = re.I) -> None:
        m = re.search(pattern, scope, flags)
        if m:
            for g in m.groups():
                if g is not None:
                    n = _goal_num(g)
                    if n is not None:
                        goals[metric] = {"target": n}
                        return
    grab("vistas_video", r"(?:≥|>=|al menos)?\s*([\d.,]+)\s*vistas\s+en\s+7\s*d[ií]as")
    grab("vistas_video", r"a\s+([\d.,]+)\s*vistas\s+en\s+7\s*d[ií]as")
    grab("ctr", r"CTR[^%\d]{0,14}?([\d.,]+)\s*%")
    grab("retencion", r"retenci[oó]n(?:\s+media)?[^%\d]{0,24}?([\d.,]+)\s*%")
    grab("suscriptores", r"(?:≥|>=|\+)\s*([\d.,]+)\s*suscriptores(?:\s+al\s+canal)?")
    grab("shorts_vistas", r"([\d.,]+)\s*vistas\s+acumuladas\s+en\s+Shorts")
    grab("shorts_vistas", r"Shorts(?:\s+YouTube\s+EP\d+)?[^\n]{0,40}?([\d.,]+)\s*vistas\s+acumuladas")
    grab("tiktok_seguidores", r"(?:≥|>=|\+)\s*([\d.,]+)\s*seguidores\s+nuevos\s+en\s+TikTok")
    grab("tiktok_seguidores", r"(?:≥|>=|\+)\s*([\d.,]+)\s*seguidores[^\n]{0,30}?TikTok")
    grab("trafico_externo", r"([\d.,]+)\s*%\s+de\s+tr[aá]fico\s+externo")
    return goals


# ------------------------------------------------------------------ reports
def _brief_from_markdown(md_text: str) -> dict:
    md = md_text or ""
    out: dict[str, str] = {"resumen": "", "veredicto": "", "accion_recomendada": ""}
    m = re.search(r"^#\s+(.+)$", md, re.M)
    if m:
        out["titulo"] = _clean_md(m.group(1))
    # resumen ejecutivo: primer bloque de viñetas o párrafo bajo el encabezado
    m = re.search(r"^#{1,4}[^\n]*resumen ejecutivo[^\n]*\n(.+?)(?=^\s*(?:#|$))", md, re.M | re.I | re.S)
    if m:
        block = m.group(1).strip()
        lines = [ln.strip() for ln in block.splitlines() if ln.strip() and not ln.strip().startswith("|")]
        if lines:
            first = _clean_md(lines[0])
            out["resumen"] = first[:700]
    if not out["resumen"]:
        m = re.search(r"^>\s*(.+)$", md, re.M)
        if m:
            out["resumen"] = _clean_md(m.group(1))[:700]
    # veredicto
    m = re.search(r"Veredicto[^\n:]{0,60}[:\*]*\s*\*{0,2}\s*([^\n]+)", md, re.I)
    if m:
        out["veredicto"] = _clean_md(m.group(1))[:500]
    else:
        m = re.search(r"\*\*Veredicto[^*]*\*\*\s*([^\n]+)", md, re.I)
        if m:
            out["veredicto"] = _clean_md(m.group(1))[:500]
    # acción
    for pat in (r"Acci[oó]n [uú]nica recomendada[:\*]*\s*\*{0,2}\s*([^\n]+)",
                r"Siguiente acci[oó]n[^\n:]{0,80}:\*{0,2}\s*([^\n]+)",
                r"Acci[oó]n recomendada[:\*]*\s*\*{0,2}\s*([^\n]+)"):
        m = re.search(pat, md, re.I)
        if m:
            out["accion_recomendada"] = _clean_md(m.group(1))[:500]
            break
    return out


def _episode_from_text(*texts: str) -> str:
    """Devuelve '01' si el texto menciona explícitamente EP01 (o varios distintos -> '' si no hay uno)."""
    eps = set()
    for t in texts:
        for m in re.findall(r"\bEP\s*(\d{1,2})\b", t or "", re.I):
            eps.add(f"{int(m):02d}")
    if len(eps) == 1:
        return next(iter(eps))
    return ""


def _norm_words(text: str) -> set[str]:
    stop = {"informe", "campana", "campaña", "meridiano", "corte", "sobre", "para", "desde", "hasta"}
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 5 and not w.isdigit() and w not in stop}


def _clean_summary(text: str) -> str:
    """Limpia un resumen que puede venir como texto plano o como Markdown (incluso un informe entero)."""
    t = (text or "").strip()
    if not t:
        return ""
    if t.startswith("#") or "\n##" in t:
        brief = _brief_from_markdown(t)
        if brief.get("resumen"):
            return brief["resumen"][:500]
        lines = [ln.strip() for ln in t.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        t = " ".join(lines)
    return _clean_md(t)[:500]


def collect_report_refs(root: Path, reports: list[dict] | None, project_id: str,
                        episode: str | None = None) -> dict:
    """Empareja la tabla `reports` con los Markdown de Marketing/INFORMES (sin mezclar episodios)."""
    root = Path(root)
    inf_dir = root / "Marketing" / "INFORMES"
    ep_num = re.sub(r"\D", "", episode or project_id or "")
    ep_num = f"{int(ep_num):02d}" if ep_num else ""
    md_files: list[dict] = []
    if inf_dir.is_dir():
        for p in sorted(inf_dir.glob("*.md")):
            text = read_text(p)
            head = _brief_from_markdown(text).get("titulo", "")
            mdate = re.search(r"(\d{4}-\d{2}-\d{2})", p.stem)
            md_files.append({
                "path": p, "text": text, "head": head, "date": mdate.group(1) if mdate else "",
                "ep": _episode_from_text(head, text[:1500], p.stem.replace("_", " ")),
                "words": _norm_words(head + " " + p.stem.replace("_", " ")),
                "rel": p.relative_to(root).as_posix(), "used": False,
            })

    def match_md(rep_title: str, rep_date: str) -> dict | None:
        r_words = _norm_words(rep_title)
        best, best_score = None, 0
        for mf in md_files:
            if mf["used"]:
                continue
            if mf["ep"] and ep_num and mf["ep"] != ep_num:
                continue
            overlap = len(r_words & mf["words"])
            same_date = bool(rep_date and rep_date == mf["date"])
            score = overlap * 2 + (2 if same_date else 0)
            if overlap >= 1 and (same_date or overlap >= 2):
                score += 2 if (mf["ep"] == ep_num and ep_num) else 0
                if score > best_score:
                    best, best_score = mf, score
        return best

    refs: list[dict] = []
    by_id: dict[str, dict] = {}
    for rep in sorted(reports or [], key=lambda r: (str(r.get("report_date") or ""), str(r.get("updated_at") or "")), reverse=True):
        title = rep.get("title") or ""
        rep_date = rep.get("report_date") or ""
        mf = match_md(title, rep_date)
        md_text = ""
        if mf:
            mf["used"] = True
            md_text = mf["text"]
        body = rep.get("body") or md_text
        ref = {
            "id": rep.get("id"), "title": title, "kind": rep.get("kind") or "informe_ia",
            "report_date": rep_date, "summary": _clean_summary(rep.get("summary") or ""),
            "rel_path": mf["rel"] if mf else "",
            "source": "sqlite+md" if mf else "sqlite", "_body": body,
        }
        refs.append(ref)
        if ref["id"]:
            by_id[ref["id"]] = ref
    # informes Markdown del episodio que aún no están en SQLite
    for mf in md_files:
        if mf["used"]:
            continue
        if not ep_num or mf["ep"] != ep_num:
            continue
        brief = _brief_from_markdown(mf["text"])
        refs.append({
            "id": "", "title": brief.get("titulo") or mf["path"].stem.replace("_", " "),
            "kind": "informe_ia", "report_date": mf["date"],
            "summary": _clean_summary(brief.get("resumen", "")), "rel_path": mf["rel"],
            "source": "markdown", "_body": mf["text"],
        })
    refs.sort(key=lambda r: (r.get("report_date") or "", r.get("title") or ""), reverse=True)

    latest_brief = {"resumen": "", "veredicto": "", "accion_recomendada": "", "fuente": "", "fuente_md": "", "fuente_id": ""}
    candidates = [r for r in refs if not re.search(r"l[ií]nea base|baseline", r["title"], re.I)]
    # primero los que tienen fecha más reciente y son informes de campaña/efectividad/lanzamiento/estado
    def _priority(r: dict) -> tuple:
        t = (r["title"] + " " + (r["rel_path"] or "")).lower()
        campaignish = any(k in t for k in TITLE_HINTS)
        return (r.get("report_date") or "", 1 if campaignish else 0)
    candidates.sort(key=_priority, reverse=True)
    for r in candidates:
        md_text = r.get("_body") or ""
        brief = _brief_from_markdown(md_text) if md_text else {}
        resumen = r.get("summary") or brief.get("resumen") or ""
        if resumen and (brief.get("accion_recomendada") or _priority(r)[1]):
            latest_brief = {
                "resumen": resumen, "veredicto": brief.get("veredicto", ""),
                "accion_recomendada": brief.get("accion_recomendada", ""),
                "fuente": r["title"], "fuente_md": r.get("rel_path", ""),
                "fuente_id": r.get("id") or "",
            }
            if brief.get("accion_recomendada"):
                break
    public_refs = [{k: v for k, v in r.items() if k != "_body"} for r in refs]
    return {"refs": public_refs, "latest": latest_brief}


# ------------------------------------------------------------------ build
def _first_value(snapshots: list[dict], getter) -> float | None:
    for s in snapshots:
        if s.get("kind") == "base" or s.get("label") in ("Base", "0h"):
            v = getter(s)
            if v is not None:
                return v
    for s in snapshots:
        v = getter(s)
        if v is not None:
            return v
    return None


def _latest_with(snapshots: list[dict], getter) -> tuple[float | None, dict | None]:
    for s in reversed(snapshots):
        v = getter(s)
        if v is not None:
            return v, s
    return None, None


def _env(snap: dict | None) -> dict:
    """Valores por métrica para un snapshot (en términos absolutos)."""
    if not snap:
        return {}
    return {
        "vistas_video": snap["video"].get("vistas"),
        "ctr": snap["video"].get("ctr_pct"),
        "retencion": snap["video"].get("retencion_pct"),
        "suscriptores": snap["channel"].get("suscriptores"),
        "shorts_vistas": snap.get("shorts_total_vistas"),
        "tiktok_seguidores": snap["tiktok"].get("seguidores"),
        "trafico_externo": snap["video"].get("external_pct"),
    }


def build_scorecard(root: Path, project: dict, campaign_dir: str | Path,
                    reports: list[dict] | None = None, manual: dict | None = None,
                    now: str | None = None, force_window_hours: float | None = None) -> dict:
    """Construye el scorecard.json a partir de los archivos de la campaña."""
    root = Path(root)
    proj = project or {}
    pid = proj.get("id") or ""
    rel_dir = Path(campaign_dir)
    if rel_dir.is_absolute():
        try:
            rel_dir = rel_dir.resolve().relative_to(root.resolve())
        except ValueError:
            pass
    cdir = root / rel_dir
    info = campaign_from_dirname(cdir.name)
    episode = proj.get("episode") or info["episode"]
    pid = pid or info["project_id"]
    campaign_md_path = cdir / "CAMPANA.md"
    campaign_md = read_text(campaign_md_path) if campaign_md_path.is_file() else ""
    header = parse_campaign_header(campaign_md, cdir.name)
    baseline_files = sorted(cdir.glob("baseline*.json"))

    snapshots: list[dict] = []
    source_files: list[str] = []
    if campaign_md_path.is_file():
        source_files.append(campaign_md_path.relative_to(root).as_posix())
    baseline_rel = ""
    for bf in baseline_files[:1]:
        data = read_json(bf, {})
        if isinstance(data, dict):
            rel = bf.relative_to(root).as_posix()
            baseline_rel = rel
            source_files.append(rel)
            snapshots.append(normalize_snapshot(data, label="Base", source_file=rel, kind_hint="base"))
    res_dir = cdir / "resultados"
    if res_dir.is_dir():
        for jf in sorted(res_dir.glob("*.json")):
            data = read_json(jf, {})
            if not isinstance(data, dict):
                continue
            rel = jf.relative_to(root).as_posix()
            source_files.append(rel)
            snapshots.append(normalize_snapshot(data, source_file=rel))
    # ordenar por fecha de captura (los sin fecha van al final)
    def _key(s: dict):
        dt = _parse_dt(s.get("captured_at"))
        return (dt.timestamp() if dt else 9e18, str(s.get("label") or ""))
    snapshots.sort(key=_key)

    # fecha de inicio: campaña > baseline campana_inicio > captura del baseline
    start_dt = header.get("start")
    if start_dt is None:
        for s in snapshots:
            if s.get("campaign_start"):
                start_dt = _parse_dt(s["campaign_start"])
                if start_dt:
                    break
    if start_dt is None and snapshots:
        start_dt = _parse_dt(snapshots[0].get("captured_at"))
    window_hours = float(force_window_hours or header.get("window_hours") or DEFAULT_WINDOW_HOURS)
    end_dt = start_dt + timedelta(hours=window_hours) if start_dt else None
    for s in snapshots:
        dt = _parse_dt(s.get("captured_at"))
        if dt and start_dt:
            h = (dt - start_dt).total_seconds() / 3600.0
            s["hours_from_start"] = round(max(0.0, h), 2)
            s["window_pct"] = round(max(0.0, min(1.0, h / window_hours)), 4)
        else:
            s["hours_from_start"] = None
            s["window_pct"] = None

    # enriquecer títulos de shorts y tiktok entre snapshots
    short_titles: dict[str, tuple[str, str]] = {}
    for s in snapshots:
        for p in s.get("shorts") or []:
            sid = p["id"]
            cur = short_titles.get(sid)
            if cur is None:
                short_titles[sid] = (p.get("titulo") or "", p.get("display_id") or "")
            else:
                title, disp = cur
                if not title and p.get("titulo"):
                    title = p["titulo"]
                if "_" in disp and "-" in (p.get("display_id") or "") and s.get("kind") != "base":
                    disp = p["display_id"]
                short_titles[sid] = (title, disp or p.get("display_id") or "")
    tiktok_meta: dict[str, dict] = {}
    for s in snapshots:
        for v in (s.get("tiktok") or {}).get("videos") or []:
            vid = v.get("id")
            if not vid:
                continue
            prev = tiktok_meta.setdefault(vid, {"titulo": "", "url": "", "short": ""})
            for k in ("titulo", "url", "short"):
                if not prev[k] and v.get(k):
                    prev[k] = v[k]
    for s in snapshots:
        for p in s.get("shorts") or []:
            title, disp = short_titles.get(p["id"], (p.get("titulo") or "", p.get("display_id") or ""))
            p["titulo"] = title or p.get("titulo") or ""
            p["display_id"] = p.get("display_id") or disp
            p["titulo_corto"] = _short_title(p["titulo"], p["id"])
        for v in (s.get("tiktok") or {}).get("videos") or []:
            m = tiktok_meta.get(v.get("id")) or {}
            v["titulo"] = v.get("titulo") or m.get("titulo") or ""
            v["url"] = v.get("url") or m.get("url") or ""
            v["short"] = v.get("short") or m.get("short") or ""
        s["shorts_total_suscriptores"] = _sum_or_none([p.get("suscriptores") for p in (s.get("shorts") or [])]) or s.get("shorts_total_suscriptores")

    progress_snaps = [s for s in snapshots if s.get("kind") != "base" and any(_env(s).values())]
    has_progress = bool(progress_snaps)
    latest = progress_snaps[-1] if progress_snaps else (snapshots[-1] if snapshots else None)
    base_snap = snapshots[0] if snapshots else None

    latest_env = _env(latest)
    base_env = {}
    for metric, getter in (
        ("vistas_video", lambda s: s["video"].get("vistas")),
        ("ctr", lambda s: s["video"].get("ctr_pct")),
        ("retencion", lambda s: s["video"].get("retencion_pct")),
        ("suscriptores", lambda s: s["channel"].get("suscriptores")),
        ("shorts_vistas", lambda s: s.get("shorts_total_vistas")),
        ("tiktok_seguidores", lambda s: s["tiktok"].get("seguidores")),
        ("trafico_externo", lambda s: s["video"].get("external_pct")),
    ):
        base_env[metric] = _first_value(snapshots, getter)

    # manual: se conserva si no se pasa explícitamente
    rel_scorecard = (rel_dir / "scorecard.json").as_posix()
    existing_manual: dict = {}
    existing_path = cdir / "scorecard.json"
    if manual is None and existing_path.is_file():
        try:
            prev = json.loads(existing_path.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and isinstance(prev.get("manual"), dict):
                existing_manual = prev["manual"]
        except Exception:
            existing_manual = {}
    manual = dict(manual if manual is not None else existing_manual)
    manual_goals = manual.get("goals") if isinstance(manual.get("goals"), dict) else {}

    parsed_goals = parse_goals_from_text(campaign_md)
    # construir metas
    goal_defs = [
        ("vistas_video", "Vistas del video largo", "cumulative", "vistas", "video.vistas", "vistas_video"),
        ("ctr", "CTR (tasa de clics)", "rate", "%", "video.ctr_pct", "ctr"),
        ("retencion", "Retención media", "rate", "%", "video.retencion_pct", "retencion"),
        ("suscriptores", "Suscriptores nuevos", "delta", "suscriptores", "channel.suscriptores", "suscriptores"),
        ("shorts_vistas", "Vistas en Shorts (acum.)", "cumulative", "vistas", "shorts.vistas", "shorts_vistas"),
        ("tiktok_seguidores", "Seguidores nuevos TikTok", "delta", "seguidores", "tiktok.seguidores", "tiktok_seguidores"),
        ("trafico_externo", "Tráfico externo", "rate", "%", "video.external_pct", None),
    ]
    metrics_for_trend = {
        "vistas_video": lambda s: _env(s).get("vistas_video"),
        "ctr": lambda s: _env(s).get("ctr"),
        "retencion": lambda s: _env(s).get("retencion"),
        "suscriptores": lambda s: _env(s).get("suscriptores"),
        "shorts_vistas": lambda s: _env(s).get("shorts_vistas"),
        "tiktok_seguidores": lambda s: _env(s).get("tiktok_seguidores"),
        "trafico_externo": lambda s: _env(s).get("trafico_externo"),
    }
    goals_out: list[dict] = []
    for gid, glabel, kind, unit, path, bench_key in goal_defs:
        parsed = parsed_goals.get(gid)
        if not parsed and gid not in manual_goals:
            continue
        target = parsed["target"] if parsed else None
        mg = manual_goals.get(gid) if isinstance(manual_goals.get(gid), dict) else {}
        if mg.get("target") is not None and _num(mg.get("target")) is not None:
            target = _num(mg.get("target"))
        weight = _num(mg.get("weight"))
        weight = weight if weight is not None and weight > 0 else 1.0
        label = mg.get("label") or glabel
        # baseline específico
        if gid in ("vistas_video", "shorts_vistas"):
            b = base_env.get(gid)
        elif gid in ("suscriptores", "tiktok_seguidores"):
            b = base_env.get(gid)
        else:
            b = base_env.get(gid)
        abs_now = latest_env.get(gid) if has_progress else None
        base_val = _first_value(snapshots, metrics_for_trend[gid])
        cur_raw = None
        if has_progress:
            cur_raw = latest_env.get(gid)
            if cur_raw is None:
                cur_raw, _src = _latest_with([s for s in snapshots if s.get("kind") != "base"], metrics_for_trend[gid])
        current = None
        if cur_raw is not None:
            if kind == "delta":
                b_ref = base_env.get(gid)
                if b_ref is None:
                    b_ref = 0.0
                current = cur_raw - b_ref
            else:
                current = cur_raw
        progress = None
        projected = None
        status = "sin_datos"
        if has_progress and current is not None and target is not None and target > 0:
            if kind == "rate":
                progress = current / target
                projected = current
            else:
                progress = current / target
                series = [(s.get("hours_from_start"), metrics_for_trend[gid](s)) for s in snapshots if s.get("kind") != "base"]
                series = [(h, v) for h, v in series if h is not None and v is not None]
                proj_abs = None
                if series:
                    h_last, v_last = series[-1]
                    b_abs = base_env.get(gid)
                    if h_last >= window_hours or h_last <= 0:
                        proj_abs = v_last
                    elif len(series) >= 2 and h_last > series[-2][0]:
                        rate = (v_last - series[-2][1]) / (h_last - series[-2][0])
                        proj_abs = v_last + rate * (window_hours - h_last)
                    elif b_abs is not None:
                        # un solo checkpoint: velocidad media desde la línea base
                        rate = (v_last - b_abs) / h_last
                        proj_abs = v_last + rate * (window_hours - h_last)
                    else:
                        proj_abs = v_last / h_last * window_hours
                    if proj_abs is not None:
                        projected = proj_abs - (base_env.get(gid) or 0.0) if kind == "delta" else proj_abs
            if progress is not None:
                met = current >= target if kind in ("rate",) else current >= target
                proj_met = projected is not None and projected >= target
                if met:
                    status = "cumplida"
                elif proj_met:
                    status = "en_ritmo"
                elif progress >= 0.5 or (projected is not None and target and projected >= 0.75 * target):
                    status = "en_riesgo"
                else:
                    status = "no_cumplida"
        benchmark = None
        if bench_key and bench_key in BENCHMARKS:
            benchmark = dict(BENCHMARKS[bench_key])
        trend = []
        for s in snapshots:
            v = metrics_for_trend[gid](s)
            trend.append({"label": s.get("label"), "captured_at": s.get("captured_at"),
                          "hours": s.get("hours_from_start"), "value": v})
        goals_out.append({
            "id": gid, "label": label, "kind": kind, "unit": unit, "metric_path": path,
            "baseline": b if kind == "delta" else base_env.get(gid),
            "baseline_first": base_val,
            "current": round(current, 4) if current is not None else None,
            "current_raw": round(cur_raw, 4) if cur_raw is not None else None,
            "target": target, "target_raw": (base_env.get(gid) + target) if (kind == "delta" and base_env.get(gid) is not None and target is not None) else target,
            "progress": round(max(0.0, min(1.0, progress)), 4) if progress is not None else None,
            "progress_raw": round(progress, 4) if progress is not None else None,
            "projected": round(projected, 2) if projected is not None else None,
            "status": status, "weight": weight, "benchmark": benchmark,
            "trend": trend, "manual": bool(mg),
        })

    # score
    scored = [g for g in goals_out if g["progress"] is not None]
    if has_progress and scored:
        wsum = sum(g["weight"] for g in scored)
        score_val = round(100.0 * sum(g["weight"] * g["progress"] for g in scored) / wsum, 1) if wsum else None
    else:
        score_val = None
    counts = {st: 0 for st in GOAL_STATUSES}
    for g in goals_out:
        counts[g["status"]] = counts.get(g["status"], 0) + 1
    if score_val is None:
        band = "sin_datos"
    elif score_val >= 75:
        band = "fuerte"
    elif score_val >= 55:
        band = "en_curso"
    elif score_val >= 35:
        band = "en_riesgo"
    else:
        band = "critica"
    score = {"value": score_val, "band": band, "n_goals": len(goals_out), "n_met": counts["cumplida"],
             "n_on_track": counts["en_ritmo"], "n_at_risk": counts["en_riesgo"],
             "n_missed": counts["no_cumplida"], "n_no_data": counts["sin_datos"]}

    # kpis resumen
    prog = [s for s in snapshots if s.get("kind") != "base"] if has_progress else []
    def latest_val(getter):
        v, _s = _latest_with(prog, getter) if prog else (None, None)
        return v
    def latest_with_fallback(getter):
        # último snapshot que traiga el dato (el más reciente puede omitir un campo, p. ej. tráfico externo)
        for s_ in reversed(prog):
            v = getter(s_)
            if v is not None:
                return v, s_
        return None, None
    ch_now = latest.get("channel", {}) if latest else {}
    tk_now = latest.get("tiktok", {}) if latest else {}
    v_now = latest.get("video", {}) if latest else {}
    ext_val, ext_src = latest_with_fallback(lambda s_: s_["video"].get("external_pct"))
    kpis = {
        "vistas_video": latest_val(lambda s_: s_["video"].get("vistas")) if has_progress else None,
        "impresiones": latest_val(lambda s_: s_["video"].get("impresiones")) if has_progress else None,
        "ctr_pct": latest_val(lambda s_: s_["video"].get("ctr_pct")) if has_progress else None,
        "retencion_pct": latest_val(lambda s_: s_["video"].get("retencion_pct")) if has_progress else None,
        "duracion_media": latest_val(lambda s_: s_["video"].get("duracion_media")) if has_progress else "",
        "suscriptores": latest_val(lambda s_: s_["channel"].get("suscriptores")),
        "suscriptores_delta": (latest_val(lambda s_: s_["channel"].get("suscriptores")) - base_env["suscriptores"]) if (has_progress and latest_val(lambda s_: s_["channel"].get("suscriptores")) is not None and base_env.get("suscriptores") is not None) else None,
        "shorts_vistas": latest_val(lambda s_: s_.get("shorts_total_vistas")) if has_progress else None,
        "shorts_likes": latest_val(lambda s_: s_.get("shorts_total_likes")),
        "tiktok_seguidores": latest_val(lambda s_: s_["tiktok"].get("seguidores")),
        "tiktok_delta": (latest_val(lambda s_: s_["tiktok"].get("seguidores")) - base_env["tiktok_seguidores"]) if (has_progress and latest_val(lambda s_: s_["tiktok"].get("seguidores")) is not None and base_env.get("tiktok_seguidores") is not None) else None,
        "tiktok_vistas": latest_val(lambda s_: s_["tiktok"].get("vistas")),
        "tiktok_likes": latest_val(lambda s_: s_["tiktok"].get("likes")),
        "external_pct": ext_val if has_progress else None,
        "external_from": ext_src.get("label") if (ext_val is not None and ext_src) else None,
        "reddit": latest.get("reddit") if latest else None,
        "quora": latest.get("quora") if latest else None,
        "spotify": latest.get("spotify") if latest else None,
    }

    # piezas (último snapshot con shorts / tiktok)
    pieces_shorts: list[dict] = []
    for s in reversed(snapshots):
        if s.get("shorts"):
            pieces_shorts = [dict(p) for p in s["shorts"]]
            break
    best_short = max(pieces_shorts, key=lambda p: p.get("vistas") or -1)["id"] if pieces_shorts else None
    worst_short = min(pieces_shorts, key=lambda p: p.get("vistas") if p.get("vistas") is not None else 9e18)["id"] if pieces_shorts else None
    pieces_tiktok: list[dict] = []
    for s in reversed(snapshots):
        tv = (s.get("tiktok") or {}).get("videos") or []
        if tv:
            pieces_tiktok = [dict(v) for v in tv]
            break
    for i, v in enumerate(pieces_tiktok):
        if not v.get("titulo"):
            v["titulo"] = f"TikTok {v.get('short') or ('S%d' % (i + 1))}"
        v["titulo_corto"] = _short_title(v["titulo"], v.get("id") or str(i))
    pieces = {
        "shorts": pieces_shorts, "tiktok": pieces_tiktok,
        "best_short": best_short, "worst_short": worst_short,
    }

    # tráfico
    sources: list[dict] = []
    for s in reversed(snapshots):
        f = (s.get("video") or {}).get("fuentes") or {}
        if f:
            sources = [{"label": k, "pct": v} for k, v in f.items()]
            break
    traffic = {"sources": sources, "external_pct": kpis.get("external_pct"),
               "target_external_pct": next((g["target"] for g in goals_out if g["id"] == "trafico_externo"), None)}

    # alertas (reglas de la estrategia)
    alerts: list[dict] = []
    def add(sev: str, key: str, text: str) -> None:
        alerts.append({"severity": sev, "id": key, "text": text})
    if not has_progress:
        add("info", "sin_checkpoint", "Aún no hay un checkpoint posterior a la línea base. Ejecuta la medición de 24 h antes de decidir cambios.")
    else:
        gmap = {g["id"]: g for g in goals_out}
        ctr = kpis.get("ctr_pct")
        if ctr is not None:
            tgt = (gmap.get("ctr") or {}).get("target") or 3.5
            if ctr < 2.0:
                add("alta", "ctr_muy_bajo", f"CTR {ctr:.1f} % (< 2 %): prueba una sola variable de empaquetado (miniatura o título) y mide al siguiente checkpoint.")
            elif ctr < tgt:
                add("media", "ctr_bajo_meta", f"CTR {ctr:.1f} % por debajo de la meta {tgt:g} %: mantén la prueba en curso y compara al siguiente corte.")
        ret = kpis.get("retencion_pct")
        if ret is not None and ret < 15.0:
            add("alta", "retencion_baja", f"Retención {ret:.1f} % (< 15 %): acorta la introducción y refuerza el gancho de los primeros 30 s.")
        low = [p for p in pieces_shorts if p.get("retencion_pct") is not None and p["retencion_pct"] < 50.0]
        if low:
            names = ", ".join(f"{(p.get('titulo_corto') or p.get('display_id') or '')[:28]} ({p['retencion_pct']:.0f} %)" for p in low)
            add("media", "shorts_retencion_baja", f"Shorts con retención baja: {names}. Rehacer el gancho inicial y duplicar el formato del mejor Short.")
        if pieces_shorts:
            best = next((p for p in pieces_shorts if p["id"] == best_short), None)
            if best:
                add("ok", "mejor_short", f"Mejor Short: {(best.get('titulo_corto') or best.get('display_id'))[:44]} · {int(best.get('vistas') or 0):,} vistas".replace(",", ".") + (f" · retención {best['retencion_pct']:.0f} %" if best.get("retencion_pct") is not None else "") + ". Reforzar su formato en la próxima tanda.")
        ext = kpis.get("external_pct")
        ext_target = traffic.get("target_external_pct")
        if ext is not None and ext_target:
            if ext < ext_target:
                add("media", "externo_bajo", f"Tráfico externo {ext:.1f} % vs meta {ext_target:g} %: activa difusión en comunidades que aceptan el episodio (Reddit/Quora) y mide el tráfico externo al cierre.")
        for gid, sev, key in (("suscriptores", "media", "suscriptores"), ("tiktok_seguidores", "media", "tiktok_seguidores")):
            g = gmap.get(gid)
            if g and g.get("current") is not None and g.get("target") and g["status"] in ("en_riesgo", "no_cumplida"):
                if gid == "suscriptores":
                    add(sev, key, f"Suscriptores +{max(0.0, g['current']):.0f} de +{g['target']:.0f}: refuerza la llamada a suscribirse en pantalla final y comentario fijado.")
                else:
                    add(sev, key, f"Seguidores TikTok +{max(0.0, g['current']):.0f} de +{g['target']:.0f}: revisa el CTA hablado al final de los Shorts y publica con regularidad.")
        gsh = gmap.get("shorts_vistas")
        if gsh and gsh.get("progress") is not None and gsh["status"] in ("en_riesgo", "no_cumplida"):
            add("media", "shorts_vistas", f"Shorts {int(gsh['current'] or 0):,} de {int(gsh['target'] or 0):,} vistas: publicar variantes del formato con mejor retención.".replace(",", "."))
    # orden por severidad
    sev_rank = {"alta": 0, "media": 1, "info": 2, "ok": 3}
    alerts.sort(key=lambda a: sev_rank.get(a["severity"], 9))

    # informes y veredicto
    rep_bundle = collect_report_refs(root, reports, pid, episode=episode)
    latest_brief = rep_bundle["latest"]
    resumen = manual.get("resumen") or latest_brief.get("resumen") or ""
    veredicto = manual.get("veredicto") or latest_brief.get("veredicto") or ""
    accion = manual.get("accion_recomendada") or latest_brief.get("accion_recomendada") or ""
    if not resumen:
        if has_progress:
            resumen = (f"{score['n_met']} de {score['n_goals']} metas cumplidas; {score['n_on_track']} en ritmo, "
                       f"{score['n_at_risk']} en riesgo y {score['n_missed']} no cumplidas. Score de campaña {score_val:.0f}/100.")
        else:
            resumen = "Campaña preparada sin checkpoint posterior a la línea base; el scorecard se completará con la primera medición."
    if not accion:
        accion = next((a["text"] for a in alerts if a["severity"] in ("alta", "media")),
                      alerts[0]["text"] if alerts else "")
    verdict = {
        "resumen": resumen, "veredicto": veredicto, "accion_recomendada": accion,
        "fuente": latest_brief.get("fuente", ""), "fuente_md": latest_brief.get("fuente_md", ""),
        "fuente_id": latest_brief.get("fuente_id", ""),
        "manual": bool(manual.get("resumen") or manual.get("veredicto") or manual.get("accion_recomendada")),
    }

    # metadata
    latest_meta = None
    if latest:
        latest_meta = {
            "label": latest.get("label"), "captured_at": latest.get("captured_at"),
            "hours_from_start": latest.get("hours_from_start"), "window_pct": latest.get("window_pct"),
            "remaining_hours": round(max(0.0, window_hours - (latest.get("hours_from_start") or 0.0)), 1) if start_dt else None,
            "kind": latest.get("kind"),
        }
    campaign = {
        "episode": episode, "project_id": pid, "dir": rel_dir.as_posix(),
        "title": header.get("title") or f"Campaña {episode}",
        "project_title": proj.get("title") or "",
        "doc": campaign_md_path.relative_to(root).as_posix() if campaign_md_path.is_file() else "",
        "baseline_file": baseline_rel, "scorecard_file": rel_scorecard,
        "status": header.get("status") or "", "start": _iso(start_dt), "end": _iso(end_dt),
        "window_hours": window_hours, "budget": header.get("budget") or "",
    }
    generated_at = now or datetime.now().astimezone().isoformat(timespec="seconds")
    return {
        "schema": SCHEMA, "generated_at": generated_at, "project_id": pid,
        "campaign": campaign, "latest": latest_meta,
        "score": score, "verdict": verdict, "kpis": kpis,
        "goals": goals_out, "snapshots": snapshots, "pieces": pieces, "traffic": traffic,
        "alerts": alerts, "benchmarks": BENCHMARKS, "manual": manual,
        "informes": rep_bundle["refs"], "source_files": source_files,
        "limits": "Resumen automático de los archivos de la campaña; el detalle narrativo está en los informes Markdown.",
    }


def _short_title(title: str, fallback: str) -> str:
    t = (title or "").strip()
    if not t:
        return fallback[:12]
    t = re.split(r"\s*\|\s*MERIDIANO", t)[0]
    t = re.sub(r"\s*#Shorts\s*$", "", t, flags=re.I).strip()
    return t[:90]


def _sum_or_none(values: list[Any]) -> float | None:
    vals = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return sum(vals) if vals else None


# ------------------------------------------------------------------ validate
def validate_scorecard(data: dict) -> list[str]:
    """Devuelve una lista de errores (vacía = válido)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["El scorecard no es un objeto JSON"]
    if data.get("schema") != SCHEMA:
        errors.append(f"schema inválido: {data.get('schema')!r}")
    for key in ("project_id", "campaign", "score", "verdict", "goals", "snapshots", "kpis", "alerts", "pieces", "traffic"):
        if key not in data:
            errors.append(f"falta la clave {key}")
    camp = data.get("campaign") or {}
    for k in ("episode", "dir", "window_hours"):
        if k not in camp:
            errors.append(f"campaign.{k} falta")
    if not isinstance(data.get("goals"), list):
        errors.append("goals debe ser una lista")
    else:
        for g in data["goals"]:
            if g.get("status") not in GOAL_STATUSES:
                errors.append(f"estado de meta inválido: {g.get('status')!r}")
            for k in ("id", "label", "kind", "unit", "progress", "target"):
                if k not in g:
                    errors.append(f"meta {g.get('id')} sin {k}")
    sc = data.get("score") or {}
    val = sc.get("value")
    if val is not None and not (0 <= float(val) <= 100):
        errors.append(f"score fuera de rango: {val}")
    for a in data.get("alerts") or []:
        if a.get("severity") not in ALERT_SEVERITIES:
            errors.append(f"severidad de alerta inválida: {a.get('severity')!r}")
    try:
        json.dumps(data, allow_nan=False)
    except (ValueError, TypeError) as exc:
        errors.append(f"JSON no estricto (NaN/Inf?): {exc}")
    return errors


def scorecard_to_json(data: dict) -> str:
    """Serialización estable y legible (sin NaN/Infinity)."""
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"