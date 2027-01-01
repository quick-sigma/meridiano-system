"""Dispersión léxica: gaps, burstiness, ecos TTS y n-gramas. Determinista."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

from .textnorm import normalize_analysis, sha256_text  # noqa: F401  (sha256_text re-exportado para auditoría)


GAP_BINS = [(1, 3), (4, 6), (7, 11), (12, 21), (22, 36), (37, 61), (62, 10**9)]


def lemmatize(token: str) -> str:
    """Lematización ligera: minúsculas, sin acentos y plural 's' final."""
    tok = normalize_analysis(token)
    if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
        tok = tok[:-1]
    return tok


def _token_timeline(script: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    word_pos = 0
    for chapter in script.chapters:
        for beat in chapter.beats:
            toks = beat.tokens
            n = len(toks)
            span = None
            if beat.start_s is not None and beat.end_s is not None and beat.end_s >= beat.start_s:
                span = beat.end_s - beat.start_s
            for bi, (surface, s, e) in enumerate(toks):
                t = None
                if span is not None and n > 0:
                    t = beat.start_s + span * ((bi + 0.5) / n)
                out.append({
                    "word_pos": word_pos,
                    "surface": surface,
                    "lemma": lemmatize(surface),
                    "char_start": s,
                    "char_end": e,
                    "beat_id": beat.id,
                    "chapter_id": chapter.id,
                    "t": t,
                })
                word_pos += 1
    return out


def _anchor_match(token: str, patterns: list[re.Pattern[str]]) -> bool:
    return any(p.search(token) for p in patterns)


def analyze_dispersion(script: Any, rules: dict[str, Any]) -> dict[str, Any]:
    lex = rules.get("lexical", {})
    window_words = int(lex.get("echo_window_words", 35))
    window_s = float(lex.get("echo_window_s", 15.0))
    anchor_window_words = max(1, int(window_words * float(lex.get("anchor_window_factor", 0.5))))
    anchor_window_s = window_s * float(lex.get("anchor_window_factor", 0.5))
    burstiness_high = float(lex.get("burstiness_high", 2.0))
    stopwords = {lemmatize(w) for w in lex.get("stopwords", [])}
    anchor_rx = [re.compile(p, re.IGNORECASE) for p in rules.get("anchor_terms", [])]

    timeline = _token_timeline(script)
    by_lemma: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in timeline:
        by_lemma[item["lemma"]].append(item)

    # Términos ancla automáticos: los K lemas de contenido más frecuentes del episodio.
    auto_anchor_terms: list[str] = []
    top_n = int(lex.get("anchor_top_terms", 0) or 0)
    min_occ = int(lex.get("anchor_top_min_occurrences", 1) or 1)
    if top_n > 0:
        candidates = [
            (len(occ), lemma) for lemma, occ in by_lemma.items()
            if lemma not in stopwords and len(lemma) >= 3 and any(ch.isalpha() for ch in lemma)
        ]
        candidates.sort(key=lambda t: (-t[0], t[1]))
        auto_anchor_terms = sorted(lemma for count, lemma in candidates[:top_n] if count >= min_occ)
    auto_anchor_set = set(auto_anchor_terms)

    echoes: list[dict[str, Any]] = []
    term_stats: list[dict[str, Any]] = []
    for lemma, occ in sorted(by_lemma.items()):
        if lemma in stopwords or len(lemma) < 3 or not any(ch.isalpha() for ch in lemma):
            continue
        anchor = _anchor_match(lemma, anchor_rx) or lemma in auto_anchor_set
        gaps_w = [occ[i + 1]["word_pos"] - occ[i]["word_pos"] for i in range(len(occ) - 1)]
        gaps_t: list[float] = []
        if all(o["t"] is not None for o in occ):
            gaps_t = [float(occ[i + 1]["t"] - occ[i]["t"]) for i in range(len(occ) - 1)]

        ww = anchor_window_words if anchor else window_words
        ws = anchor_window_s if anchor else window_s
        for i in range(len(occ) - 1):
            gw = gaps_w[i]
            gt = gaps_t[i] if i < len(gaps_t) else None
            near_words = gw <= ww
            near_time = gt is not None and gt <= ws
            if near_words or near_time:
                second = occ[i + 1]
                echoes.append({
                    "lemma": lemma,
                    "surface": second["surface"],
                    "chapter_id": second["chapter_id"],
                    "beat_id": second["beat_id"],
                    "char_span": [second["char_start"], second["char_end"]],
                    "gap_words": gw,
                    "gap_s": round(gt, 3) if gt is not None else None,
                    "anchor": anchor,
                })

        if len(occ) >= 2:
            mu = sum(gaps_w) / len(gaps_w)
            var = sum((g - mu) ** 2 for g in gaps_w) / len(gaps_w)
            sigma = math.sqrt(var)
            cv = (sigma / mu) if mu > 0 else 0.0
            burstiness = ((cv - 1.0) / (cv + 1.0)) if cv >= 0 else 0.0
            fano = (var / mu) if mu > 0 else 0.0
        else:
            mu = var = sigma = cv = burstiness = fano = 0.0
        instance = next(o for o in occ if not anchor)["surface"] if not anchor else occ[0]["surface"]
        hist = []
        for lo, hi in GAP_BINS:
            n = sum(1 for g in gaps_w if lo <= g <= hi)
            hist.append({"label": f"{lo}-{hi}" if hi < 10**9 else f"{lo}+", "from": lo, "to": hi, "count": n})
        term_stats.append({
            "lemma": lemma,
            "surface": instance,
            "count": len(occ),
            "anchor": anchor,
            "mean_gap_words": round(mu, 3),
            "cv_gap": round(cv, 4),
            "burstiness": round(burstiness, 4),
            "fano_gap": round(fano, 4),
            "centralized": bool(len(occ) >= 4 and burstiness >= burstiness_high and not anchor),
            "beats": sorted({o["beat_id"] for o in occ}),
            "gap_histogram": hist,
        })

    term_stats.sort(key=lambda t: (-t["count"], t["lemma"]))
    bursts = [t for t in term_stats if t["centralized"]]
    top_terms = term_stats[:60]

    # n-gramas (2-4) sobre tokens de contenido, sin cruzar límites de beat.
    sizes = [int(n) for n in lex.get("ngram_sizes", [2, 3, 4])]
    ngram_chapters: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    for chapter in script.chapters:
        for beat in chapter.beats:
            content = [
                lemmatize(tok) for tok, _s, _e in beat.tokens
                if lemmatize(tok) not in stopwords and len(lemmatize(tok)) >= 2
                and any(ch.isalpha() for ch in tok)
            ]
            for n in sizes:
                for i in range(0, max(0, len(content) - n + 1)):
                    gram = tuple(content[i:i + n])
                    if len(set(gram)) < 2:
                        continue
                    ngram_chapters[gram][chapter.id] += 1

    ngrams: list[dict[str, Any]] = []
    for gram, per_ch in ngram_chapters.items():
        total = sum(per_ch.values())
        if total < 3:
            continue
        max_ch = max(per_ch.values())
        concentration = max_ch / total
        ngrams.append({
            "ngram": " ".join(gram),
            "size": len(gram),
            "count": total,
            "chapters": dict(sorted(per_ch.items())),
            "max_share": round(concentration, 4),
        })
    ngrams.sort(key=lambda g: (-g["count"], -g["size"], g["ngram"]))
    ngrams = ngrams[:40]

    echoes.sort(key=lambda e: (e["beat_id"], e["char_span"][0], e["lemma"]))
    return {
        "echoes": echoes,
        "terms": top_terms,
        "burst_terms": bursts[:20],
        "ngrams": ngrams,
        "auto_anchor_terms": auto_anchor_terms,
        "stats": {
            "n_tokens": len(timeline),
            "n_content_lemmas": len(term_stats),
            "n_echoes": len(echoes),
            "n_anchor_echoes": len([e for e in echoes if e["anchor"]]),
            "n_auto_anchor_terms": len(auto_anchor_terms),
            "window_words": window_words,
            "window_s": window_s,
            "anchor_window_words": anchor_window_words,
            "anchor_window_s": anchor_window_s,
        },
    }
