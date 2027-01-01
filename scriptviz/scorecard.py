"""Scorecard de salud del guion: subíndices acotados, techos y desglose explícito."""
from __future__ import annotations

from typing import Any

from .models import canonical_dumps
from .textnorm import sha256_text

DIMENSIONS = [
    "pacing_tts",
    "lexical_health",
    "verifiability",
    "concept_cohesion",
    "editorial_discipline",
    "linter_cleanliness",
]


def _band(score: float, rules: dict[str, Any]) -> str:
    bands = rules.get("scoring", {}).get("bands", {})
    solido = float(bands.get("solido", 85))
    atencion = float(bands.get("atencion", 70))
    en_riesgo = float(bands.get("en_riesgo", 50))
    if score >= solido:
        return "solido"
    if score >= atencion:
        return "atencion"
    if score >= en_riesgo:
        return "en_riesgo"
    return "critico"


def _density_weights(rules: dict[str, Any]) -> dict[str, float]:
    raw = rules.get("linter", {}).get("cleanliness_weights", {}) or {}
    default = {"CRIT": 3.0, "WARN": 1.0, "INFO": 0.25}
    return {k: float(raw.get(k, default[k])) for k in default}


def _weighted_by_rule(findings: list[dict[str, Any]], weights: dict[str, float]) -> tuple[float, list[dict[str, Any]], dict[str, int]]:
    per_rule: dict[str, dict[str, Any]] = {}
    counts = {"CRIT": 0, "WARN": 0, "INFO": 0}
    total = 0.0
    for f in findings:
        sev = f.get("severity", "WARN")
        counts[sev] = counts.get(sev, 0) + 1
        w = float(weights.get(sev, 0.0))
        total += w
        entry = per_rule.setdefault(f["rule_id"], {"rule_id": f["rule_id"], "count": 0, "by_severity": {}, "weighted": 0.0})
        entry["count"] += 1
        entry["by_severity"][sev] = entry["by_severity"].get(sev, 0) + 1
        entry["weighted"] = round(entry["weighted"] + w, 4)
    breakdown = [per_rule[k] for k in sorted(per_rule)]
    return total, breakdown, counts


def compute_scorecard(script: Any, rules: dict[str, Any], claims_result: dict[str, Any],
                      dispersion_result: dict[str, Any], linter_findings: list[dict[str, Any]],
                      graph_result: dict[str, Any]) -> dict[str, Any]:
    scoring = rules.get("scoring", {})
    weights = {k: float(v) for k, v in scoring.get("weights", {}).items() if k in DIMENSIONS}
    penalty_by_severity = {
        "CRIT": float(scoring.get("critical_penalty", 12)),
        "WARN": float(scoring.get("warning_penalty", 4)),
        "INFO": float(scoring.get("info_penalty", 1)),
    }
    dweights = _density_weights(rules)
    words = max(1, script.total_words)
    sub: dict[str, dict[str, Any]] = {}

    # ---- pacing_tts (densidad ponderada por 1000 palabras)
    pacing_cfg = rules.get("pacing", {})
    pacing_factor = float(pacing_cfg.get("density_factor", 4.0))
    pacing_f = [f for f in linter_findings if f.get("dimension") == "pacing_tts"]
    weighted, breakdown, counts = _weighted_by_rule(pacing_f, dweights)
    density = weighted / words * 1000.0
    deduction = min(100.0, density * pacing_factor)
    for b in breakdown:
        b["points"] = round(b["weighted"] / words * 1000.0 * pacing_factor, 4)
    sub["pacing_tts"] = {
        "score": round(100.0 - deduction, 4), "status": "ok", "weight": weights.get("pacing_tts", 0.0),
        "deduction": round(deduction, 4), "breakdown": breakdown, "counts": counts,
        "weighted": round(weighted, 4), "density_per_1000_words": round(density, 4),
        "factor": pacing_factor,
        "formula": "100 - min(100, (Σ peso_severidad / palabras * 1000) * factor)",
    }
    pacing_has_crit = counts.get("CRIT", 0) > 0

    # ---- lexical_health (densidad de ecos + términos burstiness + ngramas saturados)
    lex = rules.get("lexical", {})
    lex_factor = float(lex.get("density_factor", 1.0))
    burst_limit = int(lex.get("burstiness_max_terms", 5))
    ngram_limit = int(lex.get("ngram_max_terms", 5))
    ng_warn = float(lex.get("ngram_concentration_warn", 0.35))
    echoes = dispersion_result.get("echoes", [])
    burst_terms = (dispersion_result.get("burst_terms") or [])[:burst_limit]
    saturated = [g for g in dispersion_result.get("ngrams", []) if g.get("max_share", 0.0) >= ng_warn][:ngram_limit]
    items_weighted = len(echoes) + len(burst_terms) + len(saturated)
    lex_density = items_weighted / words * 1000.0
    lex_ded = min(100.0, lex_density * lex_factor)

    def _points(n: int) -> float:
        return round(n / words * 1000.0 * lex_factor, 4)

    sub["lexical_health"] = {
        "score": round(100.0 - lex_ded, 4), "status": "ok", "weight": weights.get("lexical_health", 0.0),
        "deduction": round(lex_ded, 4),
        "weighted": items_weighted, "density_per_1000_words": round(lex_density, 4), "factor": lex_factor,
        "breakdown": [
            {"metric": "echos_tts", "count": len(echoes), "points": _points(len(echoes))},
            {"metric": "terminos_burstiness", "count": len(burst_terms),
             "items": [t["lemma"] for t in burst_terms], "points": _points(len(burst_terms))},
            {"metric": "ngramas_saturados", "count": len(saturated),
             "items": [g["ngram"] for g in saturated], "points": _points(len(saturated))},
        ],
        "formula": "100 - min(100, ((ecos + términos_burstiness + ngramas_saturados) / palabras * 1000) * factor)",
    }

    # ---- verifiability
    claims = claims_result.get("claims", [])
    if not claims_result.get("sources_provided"):
        sub["verifiability"] = {
            "score": None, "status": "na", "weight": weights.get("verifiability", 0.0),
            "deduction": None, "breakdown": [],
            "reason": "NO_SOURCES_PROVIDED: sin FUENTES.md/INVESTIGACION.md no se evalúa cobertura",
        }
        verifiability_crit = False
    else:
        unmatched = [c for c in claims if c.get("source_status") == "UNMATCHED"]
        vmax = {"CRIT": 0, "WARN": 0, "INFO": 0}
        v_by_type: dict[str, dict[str, Any]] = {}
        for c in unmatched:
            sev = c.get("risk", "WARN")
            vmax[sev] = vmax.get(sev, 0) + 1
            entry = v_by_type.setdefault(c.get("type", "UNKNOWN"), {"type": c.get("type"), "count": 0, "points": 0.0})
            entry["count"] += 1
            entry["points"] = round(entry["points"] + penalty_by_severity.get(sev, 0.0), 4)
        raw = sum(penalty_by_severity.get(sev, 0.0) * n for sev, n in vmax.items())
        vded = min(100.0, raw)
        sub["verifiability"] = {
            "score": round(100.0 - vded, 4), "status": "ok", "weight": weights.get("verifiability", 0.0),
            "deduction": round(vded, 4),
            "breakdown": [
                {"metric": "unmatched_by_type", "items": [v_by_type[k] for k in sorted(v_by_type)],
                 "points": round(sum(x["points"] for x in v_by_type.values()), 4)},
                {"metric": "claims", "total": len(claims),
                 "matched_candidate": sum(1 for c in claims if c.get("source_status") == "MATCHED_CANDIDATE"),
                 "unmatched": len(unmatched), "by_risk": vmax},
            ],
            "formula": "100 - min(100, suma de penalizaciones de claims UNMATCHED según su riesgo)",
        }
        verifiability_crit = vmax.get("CRIT", 0) > 0

    # ---- concept_cohesion
    gcfg = rules.get("graph", {})
    orphan_sev = str(gcfg.get("orphan_severity", "INFO")).upper()
    orphan_penalty = float(gcfg.get(f"orphan_penalty_{orphan_sev.lower()}", penalty_by_severity.get(orphan_sev, 1)))
    orphans = graph_result.get("orphans", [])
    unpaid = graph_result.get("unpaid_promises", [])
    unpaid_penalty = float(gcfg.get("unpaid_promise_penalty", 6))
    cc_points = len(orphans) * orphan_penalty + len(unpaid) * unpaid_penalty
    cc_ded = min(100.0, cc_points)
    sub["concept_cohesion"] = {
        "score": round(100.0 - cc_ded, 4), "status": "ok", "weight": weights.get("concept_cohesion", 0.0),
        "deduction": round(cc_ded, 4),
        "breakdown": [
            {"metric": "conceptos_huerfanos", "count": len(orphans), "severity": orphan_sev,
             "items": [o["concept"] for o in orphans], "unit_penalty": orphan_penalty,
             "points": round(len(orphans) * orphan_penalty, 4)},
            {"metric": "promesas_sin_cobrar", "count": len(unpaid),
             "items": [f"{u['beat_id']}:{u['phrase']}->{u['concept']}" for u in unpaid],
             "unit_penalty": unpaid_penalty, "points": round(len(unpaid) * unpaid_penalty, 4)},
        ],
        "formula": "100 - min(100, huérfanos*penalización + promesas_sin_cobrar*penalización)",
    }

    # ---- editorial_discipline (GANCHO_APLAZAMIENTO, dimensión propia)
    ecfg = rules.get("editorial", {})
    hook_f = [f for f in linter_findings if f.get("rule_id") == "GANCHO_APLAZAMIENTO"]
    hook_per = float(ecfg.get("hook_penalty_per_hit", 6))
    hook_cap = float(ecfg.get("hook_penalty_cap", 24))
    hook_ded = min(hook_cap, len(hook_f) * hook_per)
    sub["editorial_discipline"] = {
        "score": round(100.0 - hook_ded, 4), "status": "ok", "weight": weights.get("editorial_discipline", 0.0),
        "deduction": round(hook_ded, 4),
        "breakdown": [{
            "rule_id": "GANCHO_APLAZAMIENTO", "count": len(hook_f), "unit_penalty": hook_per,
            "cap": hook_cap, "points": round(hook_ded, 4),
            "items": [f"{f['beat_id']}:{f['evidence']}" for f in hook_f[:10]],
        }],
        "formula": "100 - min(tope, nº ganchos * penalización_por_gancho)",
    }

    # ---- linter_cleanliness (densidad ponderada por 1000 palabras; excluye editorial)
    lcfg = rules.get("linter", {})
    factor = float(lcfg.get("cleanliness_factor", 0.5))
    structural = [f for f in linter_findings if f.get("dimension") != "editorial_discipline"]
    weighted, s_breakdown, counts = _weighted_by_rule(structural, dweights)
    density = weighted / words * 1000.0
    lc_ded = min(100.0, density * factor)
    for b in s_breakdown:
        b["points"] = round(b["weighted"] / words * 1000.0 * factor, 4)
    sub["linter_cleanliness"] = {
        "score": round(100.0 - lc_ded, 4), "status": "ok", "weight": weights.get("linter_cleanliness", 0.0),
        "deduction": round(lc_ded, 4),
        "weighted": round(weighted, 4), "density_per_1000_words": round(density, 4), "factor": factor,
        "breakdown": [
            {"metric": "findings_estructurales", "counts": counts, "weights": dweights,
             "items": s_breakdown, "weighted": round(weighted, 4), "words": words,
             "density_per_1000_words": round(density, 4), "factor": factor},
            {"metric": "excluidos_editorial", "count": len(linter_findings) - len(structural),
             "rule_ids": ["GANCHO_APLAZAMIENTO"]},
        ],
        "formula": "100 - min(100, (Σ peso_severidad / palabras * 1000) * factor); excluye GANCHO_APLAZAMIENTO",
    }

    # ---- global ponderado y techos
    available = [d for d in DIMENSIONS if sub[d]["score"] is not None]
    total_w = sum(weights.get(d, 0.0) for d in available)
    weights_used: dict[str, float] = {}
    if total_w <= 0:
        computed = 0.0
        for d in available:
            weights_used[d] = round(1.0 / len(available), 6)
            computed += sub[d]["score"] * weights_used[d]
    else:
        computed = 0.0
        for d in available:
            w = weights.get(d, 0.0) / total_w
            weights_used[d] = round(w, 6)
            computed += sub[d]["score"] * w
    for d in DIMENSIONS:
        sub[d]["weight_used"] = weights_used.get(d, 0.0)
    computed = round(computed, 4)

    caps_applied: list[dict[str, Any]] = []
    cap_value = float(scoring.get("cap_with_critical", 85))
    global_score = computed
    if pacing_has_crit or verifiability_crit:
        capped = min(global_score, cap_value)
        caps_applied.append({
            "reason": "CRIT en " + " y ".join([n for n, flag in (
                ("pacing_tts", pacing_has_crit), ("verifiability", verifiability_crit)) if flag]),
            "cap": cap_value, "computed_before_cap": computed, "after_cap": round(capped, 4),
            "reduced": capped < computed,
        })
        global_score = capped
    global_score = round(global_score, 4)

    all_counts = {"CRIT": 0, "WARN": 0, "INFO": 0}
    for f in linter_findings:
        all_counts[f.get("severity", "WARN")] = all_counts.get(f.get("severity", "WARN"), 0) + 1

    return {
        "global": global_score,
        "band": _band(global_score, rules),
        "computed_global": computed,
        "caps_applied": caps_applied,
        "subindices": sub,
        "weights_used": weights_used,
        "na_dimensions": [d for d in DIMENSIONS if sub[d]["score"] is None],
        "counts": all_counts,
        "claims_summary": {
            "total": len(claims),
            "matched_candidate": sum(1 for c in claims if c.get("source_status") == "MATCHED_CANDIDATE"),
            "unmatched": sum(1 for c in claims if c.get("source_status") == "UNMATCHED"),
            "no_sources": sum(1 for c in claims if c.get("source_status") == "NO_SOURCES_PROVIDED"),
        },
    }


def scorecard_fingerprint(scorecard: dict[str, Any]) -> str:
    return sha256_text(canonical_dumps(scorecard))
