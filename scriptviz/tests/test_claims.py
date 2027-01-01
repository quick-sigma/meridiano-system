from __future__ import annotations

from scriptviz.claims import detect_claims
from scriptviz.config import load_rules

from .helpers import ch, make_script


def _rules():
    return load_rules()


def test_claim_types_and_hedge(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           "En mil novecientos ochenta y seis, Terry Winograd publicó un libro.",
           "El sistema procesa 3 millones de datos por segundo.",
           "Aproximadamente 3 millones de datos pasan por el canal.",
           "Shannon publicó su artículo en 1948."),
    ])
    res = detect_claims(script, _rules())
    claims = res["claims"]
    by_span = {c["char_span"][0]: c for c in claims}
    assert len(claims) == 4
    types = sorted(c["type"] for c in claims)
    assert types.count("UNLABELED_FIGURE") == 1
    assert "DATE_ERA" in types and "QUANT_BOUND" in types
    assert any("ATTRIBUTION" in c["signals"] for c in claims)
    unlabeled = next(c for c in claims if c["type"] == "UNLABELED_FIGURE")
    assert unlabeled["risk"] == "CRIT"
    assert unlabeled["hedged"] is False
    assert "3 millones" in unlabeled["quote"]
    hedged = next(c for c in claims if "Aproximadamente" in c["quote"])
    assert hedged["hedged"] is True
    assert hedged["type"] == "QUANT_BOUND"
    assert hedged["risk"] == "WARN"
    # orden: primero los CRIT
    assert claims[0]["risk"] == "CRIT"


def test_claims_no_sources_status(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "En 1948 Shannon publicó un artículo sobre bits.")])
    res = detect_claims(script, _rules(), sources_text=None)
    assert res["sources_provided"] is False
    assert all(c["source_status"] == "NO_SOURCES_PROVIDED" for c in res["claims"])
    assert res["counts"].get("NO_SOURCES_PROVIDED") == len(res["claims"])


def test_claims_source_matching(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           "En mil novecientos ochenta y seis, Terry Winograd publicó un libro.",
           "El cohete despegó y a los diez segundos se desintegró en el aire."),
    ])
    sources = ["Winograd y Flores, Understanding Computers and Cognition (1986)."]
    res = detect_claims(script, _rules(), sources_text=sources)
    assert res["sources_provided"] is True
    matched = [c for c in res["claims"] if c["source_status"] == "MATCHED_CANDIDATE"]
    unmatched = [c for c in res["claims"] if c["source_status"] == "UNMATCHED"]
    assert matched, res["claims"]
    assert any("winograd" in c["matched_terms"] for c in matched)
    assert unmatched, "la frase del cohete no está en las fuentes"
    assert all(c["matched_terms"] == [] for c in unmatched)


def test_claim_offsets_are_within_beat(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "Uno. En 1948 pasaron 25 bytes. Tres.")])
    res = detect_claims(script, _rules())
    beat = script.all_beats()[0]
    for c in res["claims"]:
        s, e = c["char_span"]
        assert 0 <= s < e <= len(beat.text)
        assert beat.text[s:e] == c["quote"]
