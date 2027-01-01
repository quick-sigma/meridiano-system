from __future__ import annotations

import copy

from scriptviz.audit import run_audit
from scriptviz.config import load_concepts, load_rules

from .helpers import ch, make_script


def _rules_zero_factors() -> dict:
    rules = copy.deepcopy(load_rules())
    rules["pacing"]["density_factor"] = 0.0
    rules["lexical"]["density_factor"] = 0.0
    rules["linter"]["cleanliness_factor"] = 0.0
    return rules


def test_cap_applies_with_crit_in_pacing(tmp_path):
    text = " ".join(f"gato{i}" for i in range(46)) + "."
    script = make_script(tmp_path, [ch("cap1", text)])
    concepts = {"concepts": [{"name": "gato", "aliases": ["gato"]}], "aliases": {}}
    rules = _rules_zero_factors()
    rep = run_audit(script, rules=rules, concepts_cfg=concepts, now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    assert any(f["severity"] == "CRIT" and f["dimension"] == "pacing_tts" for f in rep["findings"])
    assert sc["computed_global"] > 85.0
    assert sc["global"] == 85.0
    assert sc["computed_global"] != sc["global"]
    cap = sc["caps_applied"][0]
    assert "pacing_tts" in cap["reason"] and cap["reduced"] is True
    # desglose explícito presente
    assert "weighted" in sc["subindices"]["pacing_tts"]


def test_cap_applies_with_crit_in_verifiability(tmp_path):
    script = make_script(tmp_path, [ch("cap1",
        "El sistema procesa 3 millones de datos. El sistema sigue.")])
    concepts = {"concepts": [{"name": "sistema", "aliases": ["sistema"]}], "aliases": {}}
    rules = _rules_zero_factors()
    rep = run_audit(script, rules=rules, concepts_cfg=concepts,
                    sources=["Un documento sin relación con el tema."],
                    now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    assert sc["subindices"]["verifiability"]["score"] == 88.0
    assert sc["computed_global"] > 85.0
    assert sc["global"] == 85.0
    assert "verifiability" in sc["caps_applied"][0]["reason"]
    assert sc["caps_applied"][0]["reduced"] is True


def test_verifiability_na_renormalizes_weights(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "El gato duerme tranquilo en casa.")])
    concepts = {"concepts": [{"name": "gato", "aliases": ["gato", "gatos"]}], "aliases": {}}
    rep = run_audit(script, concepts_cfg=concepts, sources=None, now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    ver = sc["subindices"]["verifiability"]
    assert ver["status"] == "na" and ver["score"] is None
    assert ver["weight_used"] == 0.0
    assert sc["na_dimensions"] == ["verifiability"]
    assert abs(sum(sc["weights_used"].values()) - 1.0) < 1e-9
    manual = sum(s["score"] * sc["weights_used"][d] for d, s in sc["subindices"].items()
                 if s["score"] is not None)
    assert abs(manual - sc["computed_global"]) < 1e-3
    assert sc["caps_applied"] == []
    # claims sin fuentes marcados NO_SOURCES_PROVIDED
    assert all(c["source_status"] == "NO_SOURCES_PROVIDED" for c in rep["claims"]["claims"])


def test_editorial_discipline_separate_from_concept_cohesion(tmp_path):
    script = make_script(tmp_path, [ch("cap1",
        "El objeto brilla. El objeto cae. No te pierdas lo que viene.")])
    concepts = {"concepts": [{"name": "objeto", "aliases": ["objeto", "objetos"]}], "aliases": {}}
    rep = run_audit(script, concepts_cfg=concepts, now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    hooks = [f for f in rep["findings"] if f["rule_id"] == "GANCHO_APLAZAMIENTO"]
    assert len(hooks) == 1
    assert sc["subindices"]["editorial_discipline"]["score"] == 94.0
    assert sc["subindices"]["editorial_discipline"]["deduction"] == 6.0
    assert sc["subindices"]["concept_cohesion"]["score"] == 100.0
    lc = sc["subindices"]["linter_cleanliness"]
    assert lc["breakdown"][1]["metric"] == "excluidos_editorial"
    assert lc["breakdown"][1]["count"] == 1
    # el peso de linter_cleanliness no contiene el hook
    structural = [f for f in rep["findings"] if f["dimension"] != "editorial_discipline"]
    from scriptviz.scorecard import _density_weights
    w = _density_weights(load_rules())
    expected = sum(w[f["severity"]] for f in structural)
    assert lc["weighted"] == round(expected, 4)


def test_editorial_allowlist_no_penalty(tmp_path):
    script = make_script(tmp_path, [ch("cap1",
        "El objeto brilla. El objeto cae. No te pierdas lo que viene.")])
    concepts = {"concepts": [{"name": "objeto", "aliases": ["objeto", "objetos"]}], "aliases": {}}
    rules = copy.deepcopy(load_rules())
    rules["editorial"]["hook_allowlist"] = ["no te pierdas"]
    rep = run_audit(script, rules=rules, concepts_cfg=concepts, now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    assert [f for f in rep["findings"] if f["rule_id"] == "GANCHO_APLAZAMIENTO"] == []
    assert sc["subindices"]["editorial_discipline"]["score"] == 100.0


def test_breakdown_points_sum_to_deduction(tmp_path):
    text = " ".join(f"palabra{i}" for i in range(230)) + ", uno, dos."
    script = make_script(tmp_path, [ch("cap1", text)])
    rep = run_audit(script, now="2027-01-01T00:00:00-03:00")
    sc = rep["scorecard"]
    for dim, data in sc["subindices"].items():
        if data["score"] is None:
            continue
        assert 0.0 <= data["score"] <= 100.0
        if dim == "pacing_tts":
            total = sum(b["points"] for b in data["breakdown"])
            assert abs(total - data["deduction"]) < 0.01
        if dim == "linter_cleanliness":
            assert data["breakdown"][0]["density_per_1000_words"] == data["density_per_1000_words"]
