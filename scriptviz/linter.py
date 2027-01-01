"""Linter determinista de anomalías de guion. Cada regla produce un Finding trazable."""
from __future__ import annotations

import re
from typing import Any

from .textnorm import count_words

SEVERITY_RANK = {"CRIT": 3, "WARN": 2, "INFO": 1}
RULE_DIMENSIONS = {
    "BEAT_MUY_LARGO": "pacing_tts",
    "MONOTONIA_FUNCIONAL": "pacing_tts",
    "ORACION_ASFIXIANTE": "pacing_tts",
    "DENSIDAD_PUNTUACION": "pacing_tts",
    "ECO_TTS": "lexical_health",
    "CLAIM_SIN_FUENTE": "verifiability",
    "CONCEPTO_HUERFANO": "concept_cohesion",
    "SIN_CIERRE_PUENTE": "linter_cleanliness",
    "GANCHO_APLAZAMIENTO": "editorial_discipline",
}
ACTION_HINTS = {
    "BEAT_MUY_LARGO": "Evaluar corte visual o división del beat",
    "MONOTONIA_FUNCIONAL": "Alternar funciones narrativas o revisar la secuencia",
    "ORACION_ASFIXIANTE": "Dividir o recortar la oración para la lectura TTS",
    "DENSIDAD_PUNTUACION": "Aligerar comas y dos puntos; simplificar incisos",
    "ECO_TTS": "Sustituir por sinónimo o pronombre para evitar repetición inmediata",
    "CLAIM_SIN_FUENTE": "Añadir fuente verificable o reformular como ilustración",
    "CONCEPTO_HUERFANO": "Desarrollar el concepto, eliminarlo o convertirlo en mención breve",
    "SIN_CIERRE_PUENTE": "Añadir pregunta o marcador de transición al final del capítulo",
    "GANCHO_APLAZAMIENTO": "Eliminar el gancho de aplazamiento; decir la idea cuando toca",
}


def _excerpt(text: str, s: int, e: int, limit: int = 160) -> str:
    chunk = text[s:e]
    return chunk if len(chunk) <= limit else chunk[: limit - 1].rstrip() + "…"


def _finding(rule_id: str, severity: str, beat: Any, span: list[int], evidence: str,
             dimension: str | None = None, quote: str | None = None) -> dict[str, Any]:
    s, e = int(span[0]), int(span[1])
    s = max(0, min(s, len(beat.text)))
    e = max(s, min(e, len(beat.text)))
    return {
        "id": f"{rule_id}:{beat.id}:{s}",
        "rule_id": rule_id,
        "severity": severity,
        "dimension": dimension or RULE_DIMENSIONS[rule_id],
        "chapter_id": beat.chapter_id,
        "beat_id": beat.id,
        "char_span": [s, e],
        "quote": quote if quote is not None else _excerpt(beat.text, s, e),
        "evidence": evidence,
        "action_hint": ACTION_HINTS[rule_id],
    }


def run_linter(script: Any, rules: dict[str, Any], claims_result: dict[str, Any],
               dispersion_result: dict[str, Any], classifier_result: dict[str, Any],
               graph_result: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    beats = script.all_beats()
    if not beats:
        return findings
    beat_by_id = {b.id: b for b in beats}
    order = {b.id: i for i, b in enumerate(beats)}
    word_counts = {b.id: b.word_count_actual for b in beats}
    mean_words = sum(word_counts.values()) / max(1, len(beats))

    # 1. BEAT_MUY_LARGO
    pacing = rules.get("pacing", {})
    warn_w = int(pacing.get("beat_warn_words", 220))
    crit_w = int(pacing.get("beat_crit_words", 260))
    crit_ratio = float(pacing.get("beat_crit_ratio", 1.75))
    for beat in beats:
        wc = word_counts[beat.id]
        if wc <= warn_w:
            continue
        severity = "CRIT" if (wc > crit_w or wc > crit_ratio * mean_words) else "WARN"
        findings.append(_finding(
            "BEAT_MUY_LARGO", severity, beat, [0, len(beat.text)],
            f"word_count={wc} (umbral={warn_w}; crítico>{crit_w} o >{crit_ratio}x media {mean_words:.1f})",
            quote=_excerpt(beat.text, 0, len(beat.text)),
        ))

    # 2. MONOTONIA_FUNCIONAL
    labels = {r["beat_id"]: r["label"] for r in classifier_result.get("labels", [])}
    for chapter in script.chapters:
        run_label: str | None = None
        run_beats: list[Any] = []
        def _flush_run() -> None:
            nonlocal run_label, run_beats
            if not run_label or not run_beats:
                run_label, run_beats = None, []
                return
            threshold = 4 if run_label in ("concepto", "ficha") else 3
            if len(run_beats) >= threshold:
                first = run_beats[0]
                findings.append(_finding(
                    "MONOTONIA_FUNCIONAL", "WARN", first, [0, len(first.text)],
                    f"{len(run_beats)} beats consecutivos con etiqueta '{run_label}' (umbral={threshold})",
                    quote=_excerpt(first.text, 0, len(first.text)),
                ))
            run_label, run_beats = None, []
        for beat in chapter.beats:
            lab = labels.get(beat.id, "concepto")
            if lab == run_label:
                run_beats.append(beat)
            else:
                _flush_run()
                run_label = lab
                run_beats = [beat]
        _flush_run()

    # 3. ORACION_ASFIXIANTE
    s_warn = int(pacing.get("sentence_warn_words", 32))
    s_crit = int(pacing.get("sentence_crit_words", 45))
    for beat in beats:
        for sent in beat.sentences:
            wc = count_words(sent.text)
            if wc <= s_warn:
                continue
            severity = "CRIT" if wc > s_crit else "WARN"
            findings.append(_finding(
                "ORACION_ASFIXIANTE", severity, beat, [sent.start_char, sent.end_char],
                f"oración de {wc} palabras (umbral={s_warn}; crítico>{s_crit})",
            ))

    # 4. DENSIDAD_PUNTUACION
    p_warn = float(pacing.get("punctuation_density_warn", 10.0))
    for beat in beats:
        wc = word_counts[beat.id]
        if wc <= 0:
            continue
        punct = sum(beat.text.count(ch) for ch in ",;:")
        density = punct / wc * 100.0
        if density > p_warn:
            findings.append(_finding(
                "DENSIDAD_PUNTUACION", "WARN", beat, [0, len(beat.text)],
                f"densidad={density:.1f} por 100 palabras (umbral={p_warn}; {punct} signos / {wc} palabras)",
                quote=_excerpt(beat.text, 0, len(beat.text)),
            ))

    # 5. ECO_TTS
    for echo in dispersion_result.get("echoes", []):
        beat = beat_by_id.get(echo.get("beat_id"))
        if beat is None:
            continue
        span = echo.get("char_span") or [0, 0]
        gs = f"{echo['gap_s']:.2f}s" if echo.get("gap_s") is not None else "s/d"
        findings.append(_finding(
            "ECO_TTS", "WARN", beat, span,
            f"'{echo['lemma']}' repetido a {echo['gap_words']} palabras / {gs}"
            + (" (anchor: proximidad extrema)" if echo.get("anchor") else ""),
        ))

    # 6. CLAIM_SIN_FUENTE
    if claims_result.get("sources_provided"):
        for claim in claims_result.get("claims", []):
            if claim.get("source_status") != "UNMATCHED":
                continue
            beat = beat_by_id.get(claim.get("beat_id"))
            if beat is None:
                continue
            severity = "CRIT" if claim.get("risk") == "CRIT" else "WARN"
            findings.append(_finding(
                "CLAIM_SIN_FUENTE", severity, beat, claim.get("char_span") or [0, 0],
                f"{claim.get('type')} sin coincidencia en fuentes: {claim.get('quote', '')[:90]}",
                quote=claim.get("quote"),
            ))

    # 7. CONCEPTO_HUERFANO
    orphan_severity = str(rules.get("graph", {}).get("orphan_severity", "INFO")).upper()
    if orphan_severity in ("INFO", "WARN", "CRIT"):
        for orphan in graph_result.get("orphans", []):
            beat = beat_by_id.get(orphan.get("beat_id") or "")
            if beat is None:
                continue
            findings.append(_finding(
                "CONCEPTO_HUERFANO", orphan_severity, beat, [0, len(beat.text)],
                f"concepto '{orphan['concept']}' aparece una sola vez en todo el guion",
                quote=_excerpt(beat.text, 0, len(beat.text)),
            ))

    # 8. SIN_CIERRE_PUENTE
    markers = [re.compile(p, re.IGNORECASE) for p in rules.get("linter", {}).get("cierre_markers", [])]
    for chapter in script.chapters:
        if not chapter.beats:
            continue
        last = chapter.beats[-1]
        if markers and not any(rx.search(last.text) for rx in markers):
            findings.append(_finding(
                "SIN_CIERRE_PUENTE", "INFO", last, [0, len(last.text)],
                f"el último beat de {chapter.id} no contiene pregunta ni marcador de transición",
                quote=_excerpt(last.text, 0, len(last.text)),
            ))

    # 9. GANCHO_APLAZAMIENTO (regla editorial propia)
    editorial = rules.get("editorial", {})
    hook_severity = str(editorial.get("hook_severity", "WARN")).upper()
    if hook_severity in ("INFO", "WARN", "CRIT"):
        allow_rx = [re.compile(p, re.IGNORECASE) for p in editorial.get("hook_allowlist", [])]
        hook_rx = [re.compile(p, re.IGNORECASE) for p in editorial.get("hook_patterns", [])]
        for beat in beats:
            if any(rx.search(beat.text) for rx in allow_rx):
                continue
            spans: dict[tuple[int, int], str] = {}
            for rx in hook_rx:
                for m in rx.finditer(beat.text):
                    if m.end() > m.start():
                        spans[(m.start(), m.end())] = m.group(0)
            for (s, e), phrase in sorted(spans.items()):
                findings.append(_finding(
                    "GANCHO_APLAZAMIENTO", hook_severity, beat, [s, e],
                    f"gancho de aplazamiento prohibido por la regla editorial: «{phrase}»",
                ))

    findings.sort(key=lambda f: (order.get(f["beat_id"], 10**9), f["char_span"][0], f["rule_id"], f["id"]))
    return findings
