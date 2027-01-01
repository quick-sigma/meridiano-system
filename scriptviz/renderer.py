"""Renderizado de la auditoría: JSON canónico, informe Markdown y dashboard HTML autocontenido."""
from __future__ import annotations

import html
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from jinja2 import Template

from . import SCHEMA_VERSION, __version__
from .models import canonical_dumps
from .scorecard import DIMENSIONS

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "dashboard.html.j2"

SEV_RANK = {"CRIT": 3, "WARN": 2, "INFO": 1}
SEV_LABEL = {"CRIT": "CRIT", "WARN": "WARN", "INFO": "INFO"}


def _md(text: Any, limit: int = 220) -> str:
    s = "" if text is None else str(text)
    s = s.replace("\n", " ").replace("|", "\\|").strip()
    if len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def _fmt(value: Any, digits: int = 1) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, float)):
        return f"{value:.{digits}f}"
    return str(value)


def render_json(report: dict[str, Any]) -> str:
    """JSON canónico e idéntico bit a bit para la misma entrada (salvo generated_at)."""
    return canonical_dumps(report, pretty=True)


def _rules_summary(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    per: dict[str, dict[str, Any]] = {}
    for f in findings:
        e = per.setdefault(f["rule_id"], {
            "rule_id": f["rule_id"], "dimension": f["dimension"],
            "CRIT": 0, "WARN": 0, "INFO": 0, "total": 0,
            "action_hint": f.get("action_hint", ""),
        })
        e[f["severity"]] = e.get(f["severity"], 0) + 1
        e["total"] += 1
    return [per[k] for k in sorted(per, key=lambda rid: (-per[rid]["total"], rid))]


def render_markdown(report: dict[str, Any]) -> str:
    meta = report.get("metadata", {})
    sc = report.get("scorecard", {})
    findings = report.get("findings", [])
    chapters = {b["chapter_id"]: b.get("chapter_title", "") for b in report.get("beats", [])}
    claims = report.get("claims", {})
    lines: list[str] = []
    title = meta.get("title", "Guion")
    ep = meta.get("episode") or ""
    lines.append(f"# Auditoría scriptviz — {title}" + (f" ({ep})" if ep else ""))
    lines.append("")
    lines.append(f"**Generado:** {report.get('generated_at', '')} · **Herramienta:** scriptviz {report.get('tool_version', '')} · **Schema:** {report.get('schema', '')}")
    lines.append(f"**Fingerprint:** `{report.get('fingerprint', '')}`")
    lines.append("")
    lines.append(f"**Score global:** {_fmt(sc.get('global'), 1)} / 100 — **{sc.get('band', '')}**"
                 + (f" (calculado antes del techo: {_fmt(sc.get('computed_global'), 1)})" if sc.get('caps_applied') else ""))
    lines.append("")
    inp = report.get("input", {})
    w = report.get("warnings", [])
    lines.append("## Entrada")
    lines.append(f"- Archivo: `{inp.get('path', '')}` ({inp.get('format', '')}) · hash `{inp.get('hash', '')}`")
    lines.append(f"- Config hash: `{report.get('config_hash', '')}` · fuentes: {'sí' if report.get('sources', {}).get('provided') else 'no'}"
                 + (f" ({report['sources'].get('n_documents', 0)} docs, hash `{report['sources'].get('hash')}`)" if report.get('sources', {}).get('provided') else ""))
    lines.append(f"- Capítulos: {meta.get('n_chapters', 0)} · Beats: {meta.get('n_beats', 0)} · Palabras: {meta.get('total_words', 0)} · wpm objetivo: {meta.get('wpm_target', '')}")
    lines.append(f"- Avisos de parseo: {len(w)}")
    if w:
        for warning in w[:10]:
            lines.append(f"  - `{warning.get('code', '')}` ({warning.get('beat_id') or '—'}): {_md(warning.get('message', ''))}")
    lines.append("")

    lines.append("## Scorecard")
    lines.append("")
    lines.append("| Dimensión | Score | Peso (usado) | Deducción | Estado |")
    lines.append("|---|---:|---:|---:|---|")
    for dim in DIMENSIONS:
        s = sc.get("subindices", {}).get(dim, {})
        score = "N/A" if s.get("score") is None else _fmt(s.get("score"), 1)
        ded = "—" if s.get("deduction") is None else _fmt(s.get("deduction"), 1)
        lines.append(f"| {dim} | {score} | {_fmt(s.get('weight', 0), 2)} ({_fmt(s.get('weight_used', 0), 3)}) | {ded} | {s.get('status', '')} |")
    lines.append("")
    lines.append(f"Conteo bruto de hallazgos: **CRIT {sc.get('counts', {}).get('CRIT', 0)}** · **WARN {sc.get('counts', {}).get('WARN', 0)}** · **INFO {sc.get('counts', {}).get('INFO', 0)}**")
    lines.append("")
    for cap in sc.get("caps_applied", []):
        lines.append(f"- Techo anti-autoengaño: {cap.get('reason')} · techo {cap.get('cap')} · antes {_fmt(cap.get('computed_before_cap'), 1)} → después {_fmt(cap.get('after_cap'), 1)}"
                     + (" (redujo el score)" if cap.get("reduced") else " (no fue necesario reducir)"))
    if sc.get("na_dimensions"):
        lines.append(f"- Dimensiones N/A: {', '.join(sc['na_dimensions'])} (pesos renormalizados)")
    lines.append("")

    lines.append("### Desglose de deducciones por dimensión")
    lines.append("")
    for dim in DIMENSIONS:
        s = sc.get("subindices", {}).get(dim, {})
        if s.get("status") != "ok":
            continue
        lines.append(f"**{dim}** — {_fmt(s.get('score'), 1)} · *{s.get('formula', '')}*")
        for item in s.get("breakdown", []):
            rid = item.get("rule_id") or item.get("metric") or "?"
            pts = item.get("points")
            extra = ""
            if "count" in item:
                extra += f" · count={item['count']}"
            if item.get("items"):
                shown = ", ".join(str(x) for x in item["items"][:5])
                extra += f" · {shown}"
            if pts is not None:
                extra += f" · −{_fmt(pts, 2)} pts"
            lines.append(f"  - `{rid}`{extra}")
        lines.append("")

    lines.append("## Top 10 hallazgos")
    lines.append("")
    top = sorted(findings, key=lambda f: (-SEV_RANK.get(f.get("severity"), 0),))[:10]
    if top:
        lines.append("| Severidad | Regla | Dimensión | Beat | Evidencia | Sugerencia |")
        lines.append("|---|---|---|---|---|---|")
        for f in top:
            lines.append(f"| {f['severity']} | `{f['rule_id']}` | {f['dimension']} | {f['beat_id']} | {_md(f.get('evidence', ''))} | {_md(f.get('action_hint', ''))} |")
    else:
        lines.append("_Sin hallazgos._")
    lines.append("")

    lines.append("## Hallazgos por regla")
    lines.append("")
    lines.append("| Regla | Dimensión | CRIT | WARN | INFO | Total |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for r in _rules_summary(findings):
        lines.append(f"| `{r['rule_id']}` | {r['dimension']} | {r['CRIT']} | {r['WARN']} | {r['INFO']} | {r['total']} |")
    lines.append("")

    lines.append("## Capítulos")
    lines.append("")
    lines.append("| Capítulo | Beats | CRIT | WARN | INFO | Palabras (beats) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    by_ch: dict[str, dict[str, Any]] = {}
    for b in report.get("beats", []):
        e = by_ch.setdefault(b["chapter_id"], {"beats": 0, "words": 0})
        e["beats"] += 1
        e["words"] += b.get("word_count_actual", 0)
    ordered_caps: list[str] = []
    for b in report.get("beats", []):
        if b["chapter_id"] not in ordered_caps:
            ordered_caps.append(b["chapter_id"])
    for cid in ordered_caps:
        cf = [f for f in findings if f["chapter_id"] == cid]
        e = by_ch[cid]
        lines.append(f"| {cid} · {_md(chapters.get(cid, ''), 60)} | {e['beats']} | "
                     f"{sum(1 for f in cf if f['severity'] == 'CRIT')} | {sum(1 for f in cf if f['severity'] == 'WARN')} | "
                     f"{sum(1 for f in cf if f['severity'] == 'INFO')} | {e['words']} |")
    lines.append("")

    lines.append("## Cola de verificación (claims)")
    lines.append("")
    if not claims.get("sources_provided"):
        lines.append("Fuentes no proporcionadas: `NO_SOURCES_PROVIDED`. La dimensión `verifiability` queda **N/A** y no se emiten `CLAIM_SIN_FUENTE`.")
    lines.append(f"- Candidatos detectados: {len(claims.get('claims', []))} · "
                 f"MATCHED_CANDIDATE: {claims.get('counts', {}).get('MATCHED_CANDIDATE', 0)} · "
                 f"UNMATCHED: {claims.get('counts', {}).get('UNMATCHED', 0)} · "
                 f"NO_SOURCES_PROVIDED: {claims.get('counts', {}).get('NO_SOURCES_PROVIDED', 0)}")
    unmatched = [c for c in claims.get("claims", []) if c.get("source_status") == "UNMATCHED"]
    unmatched_sorted = sorted(unmatched, key=lambda c: (0 if c.get("risk") == "CRIT" else 1))
    if unmatched_sorted:
        lines.append("")
        lines.append("| Riesgo | Tipo | Beat | Cita |")
        lines.append("|---|---|---|---|")
        for c in unmatched_sorted[:15]:
            lines.append(f"| {c.get('risk')} | {c.get('type')} | {c.get('beat_id')} | {_md(c.get('quote', ''), 180)} |")
    lines.append("")

    lines.append("## Grafo y dispersión")
    lines.append("")
    graph = report.get("graph", {})
    disp = report.get("dispersion", {})
    lines.append(f"- Conceptos: {graph.get('n_concepts', 0)} (origen: {graph.get('concept_source', '')}) · huérfanos: {len(graph.get('orphans', []))} · promesas sin cobrar: {len(graph.get('unpaid_promises', []))}")
    if graph.get("orphans"):
        lines.append(f"  - Huérfanos: {', '.join(o['concept'] for o in graph['orphans'][:15])}")
    if graph.get("unpaid_promises"):
        unpaid_txt = ", ".join(f"{u['beat_id']} ({u['phrase']} → {u['concept']})" for u in graph['unpaid_promises'][:10])
        lines.append(f"  - Promesas sin cobrar: {unpaid_txt}")
    lines.append(f"- Ecos TTS: {len(disp.get('echoes', []))} · términos: {disp.get('stats', {}).get('n_content_lemmas', 0)} · n-gramas listados: {len(disp.get('ngrams', []))}")
    sat = [g for g in disp.get("ngrams", []) if g.get("max_share", 0) >= 0.35]
    if sat:
        sat_txt = ", ".join(f"{g['ngram']} ({g['count']})" for g in sat[:8])
        lines.append(f"  - N-gramas saturados (share ≥ 0.35): {sat_txt}")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_dashboard(report: dict[str, Any]) -> str:
    """HTML autocontenido (CSS/JS inline, sin recursos externos) con datos embebidos."""
    template_text = TEMPLATE_PATH.read_text(encoding="utf-8")
    tpl = Template(template_text, autoescape=False)
    meta = report.get("metadata", {})
    title = f"scriptviz · {meta.get('title', 'Guion')}" + (f" ({meta.get('episode')})" if meta.get("episode") else "")
    payload = render_json(report).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return tpl.render(
        page_title=html.escape(title),
        title=html.escape(str(meta.get("title", "Guion"))),
        tool_version=html.escape(__version__),
        schema=html.escape(SCHEMA_VERSION),
        report_json=payload,
    )


def _atomic_write_many(files: dict[Path, str]) -> None:
    """Escribe todos los archivos en temporales de su mismo directorio y luego los renombra."""
    staged: list[tuple[Path, Path]] = []
    try:
        for dest, content in files.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(content)
                    fh.flush()
                    os.fsync(fh.fileno())
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
            staged.append((Path(tmp_name), dest))
        for tmp_path, dest in staged:
            os.replace(tmp_path, dest)
    finally:
        for tmp_path, _dest in staged:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass


def write_artifacts(report: dict[str, Any], out_dir: Path | str) -> list[Path]:
    """Escribe audit_report.json, reporte_auditoria.md y dashboard.html de forma atómica.

    Devuelve las rutas escritas en orden: JSON, Markdown, HTML.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    destinations = [out / "audit_report.json", out / "reporte_auditoria.md", out / "dashboard.html"]
    files = {
        destinations[0]: render_json(report),
        destinations[1]: render_markdown(report),
        destinations[2]: render_dashboard(report),
    }
    _atomic_write_many(files)
    return destinations