from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from scriptviz.audit import run_audit, run_audit_fingerprint
from scriptviz.linter import RULE_DIMENSIONS
from scriptviz.models import canonical_dumps
from scriptviz.parser import load_script

CANAL = Path(__file__).resolve().parents[3]
EP07 = CANAL / "Documentales" / "07_La_experiencia_disenada"
EP05 = CANAL / "Documentales" / "05_La_forma_de_los_datos"


def _sources(base: Path) -> list[str]:
    return [p.read_text(encoding="utf-8") for p in (base / "FUENTES.md", base / "INVESTIGACION.md") if p.is_file()]


@pytest.mark.skipif(not EP07.is_dir(), reason="EP07 no está en este checkout")
def test_ep07_determinism_performance_and_offsets():
    script = load_script(EP07 / "beats_es.json")
    lexicon = json.loads((EP07 / "tts_lexicon.json").read_text(encoding="utf-8")) if (EP07 / "tts_lexicon.json").is_file() else None
    sources = _sources(EP07)
    fixed = "2027-01-01T12:00:00-03:00"
    t0 = time.perf_counter()
    rep1 = run_audit(script, sources=sources, lexicon=lexicon, now=fixed)
    elapsed = time.perf_counter() - t0
    rep2 = run_audit(script, sources=sources, lexicon=lexicon, now=fixed)
    assert elapsed < 2.0, f"auditoría demasiado lenta: {elapsed:.3f}s"
    assert canonical_dumps(rep1) == canonical_dumps(rep2)
    assert run_audit_fingerprint(rep1) == run_audit_fingerprint(rep2)
    assert rep1["schema"] == "scriptviz.audit/1.0"
    # generado en otro instante: mismo fingerprint
    rep3 = run_audit(script, sources=sources, lexicon=lexicon, now="2027-01-02T09:00:00-03:00")
    assert run_audit_fingerprint(rep3) == run_audit_fingerprint(rep1)
    # offsets de findings y claims dentro de su beat
    for f in rep1["findings"]:
        assert f["rule_id"] in RULE_DIMENSIONS
        beat = script.beat_by_id(f["beat_id"])
        assert beat is not None
        s, e = f["char_span"]
        assert 0 <= s <= e <= len(beat.text)
    for c in rep1["claims"]["claims"]:
        beat = script.beat_by_id(c["beat_id"])
        s, e = c["char_span"]
        assert 0 <= s < e <= len(beat.text)
        assert beat.text[s:e] == c["quote"]
    # scorecard completo con desglose
    sc = rep1["scorecard"]
    for key in ("global", "band", "computed_global", "caps_applied", "subindices", "weights_used"):
        assert key in sc
    assert set(sc["subindices"]) == {"pacing_tts", "lexical_health", "verifiability",
                                     "concept_cohesion", "editorial_discipline", "linter_cleanliness"}


@pytest.mark.skipif(not EP05.is_dir(), reason="EP05 no está en este checkout")
def test_ep05_with_sources_performance():
    script = load_script(EP05 / "beats_es.json")
    sources = _sources(EP05)
    t0 = time.perf_counter()
    rep = run_audit(script, sources=sources, now="2027-01-01T12:00:00-03:00")
    elapsed = time.perf_counter() - t0
    assert elapsed < 2.0, f"auditoría demasiado lenta: {elapsed:.3f}s"
    assert rep["claims"]["sources_provided"] is True
    assert rep["scorecard"]["subindices"]["verifiability"]["status"] == "ok"
    assert rep["graph"]["n_concepts"] > 0
    assert rep["findings"], "EP05 debe producir hallazgos de diagnóstico"


def test_ep07_without_sources_sets_na_and_no_claim_lint(tmp_path):
    if not EP07.is_dir():
        pytest.skip("EP07 no está en este checkout")
    script = load_script(EP07 / "GUION_LITERARIO_ES.md")
    rep = run_audit(script, sources=None, now="2027-01-01T12:00:00-03:00")
    assert rep["claims"]["sources_provided"] is False
    assert all(c["source_status"] == "NO_SOURCES_PROVIDED" for c in rep["claims"]["claims"])
    assert not [f for f in rep["findings"] if f["rule_id"] == "CLAIM_SIN_FUENTE"]
    assert rep["scorecard"]["subindices"]["verifiability"]["status"] == "na"
