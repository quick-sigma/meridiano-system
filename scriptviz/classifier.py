"""Clasificador determinista de la función narrativa de cada beat."""
from __future__ import annotations

import re
from typing import Any

from .textnorm import normalize_analysis

LABEL_PRIORITY = ["ficha", "historia", "ejemplo_cotidiano", "transicion_meta", "concepto"]
LABELS = set(LABEL_PRIORITY)


def map_declared(declared_function: str | None, tipo_label: str | None = None) -> str | None:
    """Traduce el 'tipo' declarado en beats_es.json o el rótulo Markdown a una de las 5 etiquetas."""
    raw = normalize_analysis(declared_function or "")
    label = normalize_analysis(tipo_label or "")
    probe = raw or label
    if not probe:
        return None
    if "bit:" in probe or probe.startswith("bit") or probe.startswith("bit "):
        return "concepto"
    if probe.startswith("intro"):
        return "ejemplo_cotidiano"
    if "out:sintesis" in probe or "out:glosario" in probe or probe.startswith("sintesis"):
        return "concepto"
    if "out:cierre" in probe or probe.startswith("out") or probe.startswith("cierre"):
        return "transicion_meta"
    if "gfx" in probe:
        return None
    return None


def classify_beats(script: Any, tags_cfg: dict[str, Any]) -> dict[str, Any]:
    threshold = float(tags_cfg.get("ambiguous_threshold", 0.5))
    labels_cfg = tags_cfg.get("labels", {})
    compiled: dict[str, list[re.Pattern[str]]] = {}
    for label in LABEL_PRIORITY:
        pats = labels_cfg.get(label, {}).get("patterns", [])
        compiled[label] = [re.compile(p, re.IGNORECASE) for p in pats]

    results: list[dict[str, Any]] = []
    for chapter in script.chapters:
        for beat in chapter.beats:
            declared_label = map_declared(beat.declared_function, beat.tipo_label)
            norm = normalize_analysis(beat.text)
            scores: dict[str, list[str]] = {}
            for label, pats in compiled.items():
                hits = [p.pattern for p in pats if p.search(norm)]
                if hits:
                    scores[label] = hits
            total = sum(len(v) for v in scores.values())
            if declared_label:
                label = declared_label
                confidence = 1.0
                ambiguous = False
                source = "declarado"
                evidence = sorted(scores.get(label, []))
            elif total == 0:
                label = "concepto"
                confidence = 0.0
                ambiguous = True
                source = "heuristica"
                evidence = []
            else:
                ranked = sorted(scores.items(), key=lambda kv: (-len(kv[1]), LABEL_PRIORITY.index(kv[0])))
                top_label, top_hits = ranked[0]
                confidence = len(top_hits) / total
                tie = len(ranked) > 1 and len(ranked[1][1]) == len(top_hits)
                ambiguous = bool(tie or confidence < threshold)
                label = top_label
                source = "heuristica"
                evidence = sorted(top_hits)
            results.append({
                "beat_id": beat.id,
                "chapter_id": chapter.id,
                "label": label,
                "confidence": round(confidence, 4),
                "ambiguous": ambiguous,
                "source": source,
                "declared_function": beat.declared_function,
                "evidence": evidence,
            })

    counts: dict[str, int] = {}
    for r in results:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    return {
        "labels": results,
        "counts": counts,
        "n_ambiguous": sum(1 for r in results if r["ambiguous"]),
    }
