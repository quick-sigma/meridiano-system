"""Grafo de conceptos: matriz concepto x capítulo, co-ocurrencia, huérfanos y promesas."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from .dispersion import lemmatize
from .textnorm import normalize_analysis

PROMISE_FALLBACK = [
    r"veremos",
    r"m[aá]s adelante",
    r"en el pr[oó]ximo episodio",
    r"la pr[oó]xima vez",
    r"te lo contar[ée] m[aá]s adelante",
]


def _resolve_concepts(script: Any, concepts_cfg: dict[str, Any], rules: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = concepts_cfg.get("concepts") or []
    aliases_cfg = concepts_cfg.get("aliases") or {}
    resolved: list[dict[str, Any]] = []
    if cfg:
        for item in cfg:
            if isinstance(item, str):
                name = item
                aliases = [item]
            elif isinstance(item, dict):
                name = str(item.get("name") or item.get("concept") or "").strip()
                aliases = list(item.get("aliases") or [name])
            else:
                continue
            if not name:
                continue
            extra = aliases_cfg.get(name) or []
            if isinstance(extra, str):
                extra = [extra]
            al = []
            for a in [*aliases, *extra]:
                na = normalize_analysis(str(a))
                if na and na not in al:
                    al.append(na)
            resolved.append({"name": name, "source": "config", "aliases": al})
        return resolved

    # Sin catálogo explícito: usar los conceptos de los beats 'bit:<concepto>:<capa>'
    bit_names: list[str] = []
    for beat in script.all_beats():
        m = re.match(r"bit:([^:]+):", beat.declared_function or "")
        if m:
            raw = m.group(1).strip()
            if raw not in bit_names:
                bit_names.append(raw)
    if bit_names:
        for raw in bit_names:
            display = raw.replace("_", " ")
            al = [normalize_analysis(raw), normalize_analysis(display)]
            resolved.append({"name": display, "source": "declarado", "aliases": sorted(set(a for a in al if a))})
        return resolved

    # Último recurso: términos de contenido más frecuentes (sin stopwords)
    max_auto = int(rules.get("graph", {}).get("auto_concepts_max", 12))
    min_len = int(rules.get("graph", {}).get("auto_concept_min_len", 4))
    stopwords = {lemmatize(w) for w in rules.get("lexical", {}).get("stopwords", [])}
    anchor_rx = [re.compile(p, re.IGNORECASE) for p in rules.get("anchor_terms", [])]
    counter: Counter[str] = Counter()
    surfaces: dict[str, str] = {}
    for beat in script.all_beats():
        for tok, _s, _e in beat.tokens:
            lemma = lemmatize(tok)
            if len(lemma) < min_len or lemma in stopwords or not any(ch.isalpha() for ch in lemma):
                continue
            if any(rx.search(lemma) for rx in anchor_rx):
                continue
            counter[lemma] += 1
            surfaces.setdefault(lemma, lemma)
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:max_auto]
    for lemma, _n in ranked:
        resolved.append({"name": surfaces[lemma], "source": "auto", "aliases": [lemma]})
    return resolved


def _count_alias(text_norm: str, alias: str) -> int:
    if not alias:
        return 0
    pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
    return len(re.findall(pattern, text_norm))


def analyze_graph(script: Any, concepts_cfg: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    concepts = _resolve_concepts(script, concepts_cfg, rules)
    chapter_ids = [c.id for c in script.chapters]
    beats = script.all_beats()
    beat_order = {b.id: i for i, b in enumerate(beats)}

    totals: dict[str, int] = {c["name"]: 0 for c in concepts}
    first_beat: dict[str, str | None] = {c["name"]: None for c in concepts}
    counts_by_chapter: dict[str, dict[str, int]] = {c["name"]: {cid: 0 for cid in chapter_ids} for c in concepts}
    per_beat_concepts: dict[str, list[str]] = defaultdict(list)
    edges: Counter[tuple[str, str]] = Counter()

    for beat in beats:
        norm = normalize_analysis(beat.text)
        present: list[str] = []
        for c in concepts:
            hits = sum(_count_alias(norm, a) for a in c["aliases"])
            if hits:
                name = c["name"]
                totals[name] += hits
                counts_by_chapter[name][beat.chapter_id] += hits
                if first_beat[name] is None:
                    first_beat[name] = beat.id
                present.append(name)
        per_beat_concepts[beat.id] = sorted(present)
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                a, b = sorted((present[i], present[j]))
                edges[(a, b)] += 1

    concept_rows: list[dict[str, Any]] = []
    for c in concepts:
        name = c["name"]
        row = {
            "name": name,
            "source": c["source"],
            "aliases": c["aliases"],
            "total": totals[name],
            "first_beat": first_beat[name],
            "counts_by_chapter": counts_by_chapter[name],
        }
        concept_rows.append(row)
    concept_rows.sort(key=lambda r: (-r["total"], r["name"]))
    orphans = [
        {"concept": r["name"], "beat_id": r["first_beat"], "count": r["total"]}
        for r in concept_rows if r["total"] == 1
    ]
    orphans.sort(key=lambda o: (beat_order.get(o["beat_id"] or "", 10**9), o["concept"]))

    # Promesas prospectivas y su término asociado.
    graph_cfg = rules.get("graph", {})
    window = int(graph_cfg.get("callback_window_beats", 12))
    promise_patterns = list(graph_cfg.get("promise_patterns", []) or PROMISE_FALLBACK)
    if not promise_patterns:
        promise_patterns = PROMISE_FALLBACK
    promise_rx = [re.compile(p, re.IGNORECASE) for p in promise_patterns]
    unpaid: list[dict[str, Any]] = []
    for beat in beats:
        present = per_beat_concepts.get(beat.id, [])
        if not present:
            continue
        idx = beat_order[beat.id]
        later = beats[idx + 1: idx + 1 + window]
        later_text = " ".join(normalize_analysis(b.text) for b in later)
        for rx in promise_rx:
            for m in rx.finditer(beat.text):
                for concept in present:
                    aliases = next((c["aliases"] for c in concepts if c["name"] == concept), [concept])
                    if any(_count_alias(later_text, a) > 0 for a in aliases):
                        continue
                    unpaid.append({
                        "beat_id": beat.id,
                        "chapter_id": beat.chapter_id,
                        "char_span": [m.start(), m.end()],
                        "phrase": m.group(0),
                        "concept": concept,
                        "window_beats": window,
                    })
    # Deduplicar por (beat, concepto): una promesa por concepto y beat (la coincidencia más temprana).
    unpaid.sort(key=lambda u: (u["beat_id"], u["char_span"][0], u["concept"]))
    seen = set()
    unique_unpaid = []
    for u in unpaid:
        key = (u["beat_id"], u["concept"])
        if key in seen:
            continue
        seen.add(key)
        unique_unpaid.append(u)
    unique_unpaid.sort(key=lambda u: (beat_order.get(u["beat_id"], 10**9), u["char_span"][0], u["concept"]))

    edge_rows = [
        {"source": a, "target": b, "weight": w}
        for (a, b), w in sorted(edges.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    matrix = [
        {"chapter_id": cid, "counts": {r["name"]: r["counts_by_chapter"][cid] for r in concept_rows}}
        for cid in chapter_ids
    ]
    return {
        "concepts": concept_rows,
        "matrix": matrix,
        "edges": edge_rows,
        "orphans": orphans,
        "unpaid_promises": unique_unpaid,
        "n_concepts": len(concept_rows),
        "concept_source": concepts[0]["source"] if concepts else "none",
    }
