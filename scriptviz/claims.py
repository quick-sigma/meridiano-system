"""Cola de afirmaciones verificables (fact-claim queue). No dictamina verdad: prioriza auditoría."""
from __future__ import annotations

import re
from typing import Any

from .textnorm import normalize_analysis

DATE_RE = re.compile(
    r"\b(?:"
    r"mil\s+(?:novecientos|ochocientos|setecientos|seiscientos|quinientos|cuatrocientos|trescientos|doscientos|cien)"
    r"|dos\s+mil(?:\s+(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|"
    r"diecis[eé]is|diecisiete|dieciocho|diecinueve|veinte))?"
    r"|siglos?\s+[ivxlcdm]+"
    r"|d[eé]cadas?\s+de\s+(?:los\s+)?(?:a[nñ]os\s+)?\d{2,4}"
    r"|a[nñ]os\s+(?:setenta|ochenta|noventa|\d{2})"
    r"|\b(?:1[0-9]{3}|20[0-2][0-9])\b"
    r")",
    re.IGNORECASE,
)

QUANT_RE = re.compile(
    r"\b(?:"
    r"\d+(?:[.,]\d+)?\s*(?:%|por\s+ciento|millones?|miles|millares|nanosegundos?|microsegundos?|milisegundos?|"
    r"segundos?|minutos?|horas?|a[nñ]os?|d[ií]as?|bytes?|bits?|kilobytes?|megabytes?|gigabytes?|terabytes?|"
    r"km|kil[oó]metros?|metros?|cm|mm|hercios?|hz|khz|mhz|ghz|gb|mb|kb|tb|nodos?|veces|personas?|usuarios?|"
    r"euros?|d[oó]lares?|pesos?)"
    r"|(?:millones|miles|centenares|decenas|cientos)\s+de"
    r"|por\s+ciento"
    r"|\b(?:m[aá]ximo|m[ií]nimo|l[ií]mite)\b"
    r")",
    re.IGNORECASE,
)

MAGNITUDE_RE = re.compile(
    r"\b(?:millones?|miles|centenares|decenas|cientos|por\s+ciento|nanosegundos?|bytes?|bits?|"
    r"kilobytes?|megabytes?|gigabytes?|terabytes?)\b|%|\d",
    re.IGNORECASE,
)

ATTRIBUTION_RE = re.compile(
    r"\b(?:public[oó]|describi[oó]|patent[oó]|premio|premi[oó]|investigaci[oó]n|error|desintegr[oó]|"
    r"descubri[oó]|invent[oó]|propuso|demostr[oó]|formul[oó]|defini[oó]|acu[nñ][oó]|nobel|galard[oó]n|"
    r"estudi[oó]|anunci[oó]|comprob[oó]|midi[oó]|observ[oó])\b",
    re.IGNORECASE,
)

TYPE_PRECEDENCE = ("UNLABELED_FIGURE", "QUANT_BOUND", "DATE_ERA", "ATTRIBUTION")
SEVERITY_ORDER = {"CRIT": 0, "WARN": 1, "INFO": 2}

_ID_RE = re.compile(r"[a-z0-9]+")
_YEAR_RE = re.compile(r"^(?:1[0-9]{3}|20[0-2][0-9])$")


def _compile_hedges(hedges: list[str]) -> re.Pattern[str] | None:
    if not hedges:
        return None
    return re.compile("|".join(f"(?:{h})" for h in hedges), re.IGNORECASE)


def _source_tokens(text: str, min_len: int, stopwords: set[str]) -> set[str]:
    norm = normalize_analysis(text)
    out: set[str] = set()
    for tok in _ID_RE.findall(norm):
        if _YEAR_RE.match(tok):
            out.add(tok)
        elif len(tok) >= min_len and tok not in stopwords:
            out.add(tok)
    return out


def _claim_terms(text: str, min_len: int, stopwords: set[str]) -> set[str]:
    norm = normalize_analysis(text)
    out: set[str] = set()
    for tok in _ID_RE.findall(norm):
        if _YEAR_RE.match(tok):
            out.add(tok)
        elif len(tok) >= min_len and tok not in stopwords and any(ch.isalpha() for ch in tok):
            out.add(tok)
    return out


def detect_claims(script: Any, rules: dict[str, Any], sources_text: list[str] | None = None) -> dict[str, Any]:
    """Extrae candidatos a auditoría con tipo, riesgo y estado de cruce con fuentes."""
    claims_cfg = rules.get("claims", {})
    default_risk = claims_cfg.get("default_risk", "WARN")
    unlabeled_risk = claims_cfg.get("unlabeled_figure_risk", "CRIT")
    hedge_window = int(claims_cfg.get("hedge_window_chars", 120))
    min_len = int(claims_cfg.get("match_min_token_len", 4))
    stopwords = {normalize_analysis(w) for w in rules.get("lexical", {}).get("stopwords", [])}
    hedge_rx = _compile_hedges(list(claims_cfg.get("hedges", [])))

    provided = bool(sources_text) and any(isinstance(t, str) and t.strip() for t in (sources_text or []))
    src_tokens: set[str] = set()
    if provided:
        for text in sources_text or []:
            src_tokens |= _source_tokens(text, min_len, stopwords)
    status_default = "NO_SOURCES_PROVIDED" if not provided else "UNMATCHED"

    claims: list[dict[str, Any]] = []
    for chapter in script.chapters:
        for beat in chapter.beats:
            text = beat.text
            for si, sent in enumerate(beat.sentences):
                quote = sent.text
                signals: list[str] = []
                date_hits = [m.group(0) for m in DATE_RE.finditer(quote)]
                quant_hits = [m.group(0) for m in QUANT_RE.finditer(quote)]
                attr_hits = [m.group(0) for m in ATTRIBUTION_RE.finditer(quote)]
                rest = DATE_RE.sub(" ", quote)
                has_other_figure = bool(QUANT_RE.search(rest) or MAGNITUDE_RE.search(rest))
                ctx_start = max(0, sent.start_char - hedge_window)
                ctx_end = min(len(text), sent.end_char + hedge_window)
                hedged = bool(hedge_rx.search(text[ctx_start:ctx_end])) if hedge_rx else False
                unlabeled = has_other_figure and not hedged

                if date_hits:
                    signals.append("DATE_ERA")
                if quant_hits:
                    signals.append("QUANT_BOUND")
                if attr_hits:
                    signals.append("ATTRIBUTION")
                if unlabeled:
                    signals.append("UNLABELED_FIGURE")
                if not signals:
                    continue

                if unlabeled:
                    ctype = "UNLABELED_FIGURE"
                    risk = unlabeled_risk
                elif date_hits and not quant_hits:
                    ctype = "DATE_ERA"
                    risk = default_risk
                elif quant_hits:
                    ctype = "QUANT_BOUND"
                    risk = default_risk
                else:
                    ctype = "ATTRIBUTION"
                    risk = default_risk

                matched: list[str] = []
                if provided:
                    terms = _claim_terms(quote, min_len, stopwords)
                    matched = sorted(terms & src_tokens)[:12]
                    source_status = "MATCHED_CANDIDATE" if matched else "UNMATCHED"
                else:
                    source_status = status_default

                span = [sent.start_char, sent.end_char]
                claims.append({
                    "id": f"clm_{beat.id}_{sent.start_char:05d}",
                    "chapter_id": beat.chapter_id,
                    "beat_id": beat.id,
                    "sentence_index": si,
                    "char_span": span,
                    "quote": quote,
                    "type": ctype,
                    "signals": sorted(set(signals)),
                    "risk": risk,
                    "hedged": hedged,
                    "source_status": source_status,
                    "matched_terms": matched,
                    "evidence": {
                        "date_hits": sorted(set(date_hits))[:6],
                        "quant_hits": sorted(set(quant_hits))[:6],
                        "attribution_hits": sorted(set(attr_hits))[:6],
                        "hedges": [h for h in (hedge_rx.findall(text[ctx_start:ctx_end]) if hedge_rx else [])][:6],
                    },
                })

    order = {b.id: i for i, b in enumerate(script.all_beats())}
    claims.sort(key=lambda c: (
        SEVERITY_ORDER.get(c["risk"], 9),
        order.get(c["beat_id"], 10**9),
        c["char_span"][0],
        c["id"],
    ))
    counts: dict[str, int] = {}
    for c in claims:
        counts[c["source_status"]] = counts.get(c["source_status"], 0) + 1
    return {
        "claims": claims,
        "sources_provided": provided,
        "source_status_default": status_default,
        "counts": counts,
        "source_tokens": len(src_tokens),
    }
