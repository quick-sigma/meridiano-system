"""Orquestador de la auditoría scriptviz (sin renderizado ni CLI)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import SCHEMA_VERSION, __version__
from .claims import detect_claims
from .classifier import classify_beats
from .config import config_hash, load_concepts, load_rules, load_tags
from .dispersion import analyze_dispersion
from .graph import analyze_graph
from .linter import run_linter
from .models import canonical_dumps
from .parser import cross_check
from .scorecard import compute_scorecard
from .textnorm import sha256_text


def run_audit(script: Any, *, rules: dict[str, Any] | None = None,
              tags: dict[str, Any] | None = None, concepts_cfg: dict[str, Any] | None = None,
              sources: str | list[str] | None = None, lexicon: Any = None,
              now: str | None = None, alternative_script: Any | None = None) -> dict[str, Any]:
    rules = rules if rules is not None else load_rules()
    tags = tags if tags is not None else load_tags()
    concepts_cfg = concepts_cfg if concepts_cfg is not None else load_concepts()

    if isinstance(sources, str):
        source_list = [sources]
    else:
        source_list = [s for s in (sources or []) if isinstance(s, str) and s.strip()]
    provided = bool(source_list)

    generated_at = now or datetime.now().astimezone().isoformat(timespec="seconds")
    claims_result = detect_claims(script, rules, sources_text=source_list if provided else None)
    dispersion_result = analyze_dispersion(script, rules)
    classifier_result = classify_beats(script, tags)
    graph_result = analyze_graph(script, concepts_cfg, rules)
    findings = run_linter(script, rules, claims_result, dispersion_result, classifier_result, graph_result)
    scorecard = compute_scorecard(script, rules, claims_result, dispersion_result, findings, graph_result)

    cfg_hash = config_hash({"rules": rules, "tags": tags, "concepts": concepts_cfg})
    sources_hash = sha256_text("\n\n".join(source_list)) if provided else None

    label_map = {r["beat_id"]: r for r in classifier_result.get("labels", [])}
    beats_out: list[dict[str, Any]] = []
    for chapter in script.chapters:
        for beat in chapter.beats:
            lab = label_map.get(beat.id, {})
            duration = None
            if beat.start_s is not None and beat.end_s is not None:
                duration = round(beat.end_s - beat.start_s, 3)
            sentences = beat.sentences
            beats_out.append({
                "id": beat.id,
                "idx": beat.idx,
                "chapter_id": beat.chapter_id,
                "chapter_title": chapter.title,
                "start_s": beat.start_s,
                "end_s": beat.end_s,
                "duration_s": duration,
                "word_count_declared": beat.word_count_declared,
                "word_count_actual": beat.word_count_actual,
                "declared_function": beat.declared_function,
                "label": lab.get("label"),
                "confidence": lab.get("confidence"),
                "ambiguous": lab.get("ambiguous"),
                "sentence_count": len(sentences),
                "first_sentence": sentences[0].text if sentences else "",
                "last_sentence": sentences[-1].text if sentences else "",
            })

    warnings = list(script.warnings)
    cross_check_info: dict[str, Any] | None = None
    if alternative_script is not None:
        cross_warnings = cross_check(script, alternative_script)
        warnings.extend(cross_warnings)
        cross_check_info = {
            "used": True,
            "alternative_path": alternative_script.source_path,
            "alternative_format": alternative_script.source_format,
            "n_warnings": len(cross_warnings),
        }

    report = {
        "schema": SCHEMA_VERSION,
        "tool_version": __version__,
        "generated_at": generated_at,
        "input": {
            "path": script.source_path,
            "format": script.source_format,
            "hash": script.source_hash,
        },
        "config_hash": cfg_hash,
        "sources": {"provided": provided, "hash": sources_hash, "n_documents": len(source_list)},
        "lexicon": {
            "provided": lexicon is not None,
            "type": type(lexicon).__name__ if lexicon is not None else None,
            "entries": len(lexicon) if isinstance(lexicon, (dict, list)) else None,
        },
        "metadata": {
            "title": script.title,
            "episode": script.episode,
            "version": script.version,
            "language": script.language,
            "subtitle": script.subtitle,
            "question": script.question,
            "wpm_target": script.wpm_target,
            "pause_between_beats_s": script.pause_between_beats_s,
            "pause_between_chapters_s": script.pause_between_chapters_s,
            "n_chapters": len(script.chapters),
            "n_beats": len(script.all_beats()),
            "total_words": script.total_words,
        },
        "warnings": warnings,
        "cross_check": cross_check_info,
        "beats": beats_out,
        "claims": claims_result,
        "dispersion": dispersion_result,
        "classifier": classifier_result,
        "graph": graph_result,
        "findings": findings,
        "scorecard": scorecard,
    }
    report["fingerprint"] = run_audit_fingerprint(report)
    return report


def run_audit_fingerprint(report: dict[str, Any]) -> str:
    """Hash estable del reporte ignorando generated_at y el propio fingerprint.

    Es la misma clave que usa la caché de System y la que queda en audit_report.json.
    """
    clone = {k: v for k, v in report.items() if k not in ("generated_at", "fingerprint")}
    return sha256_text(canonical_dumps(clone))
