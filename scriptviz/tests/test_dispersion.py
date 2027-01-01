from __future__ import annotations

import copy

from scriptviz.config import load_rules
from scriptviz.dispersion import analyze_dispersion

from .helpers import ch, make_script


def test_echo_detection_and_offsets(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "El objeto brilla. El objeto cae.")])
    res = analyze_dispersion(script, load_rules())
    beat = script.all_beats()[0]
    echo = next(e for e in res["echoes"] if e["lemma"] == "objeto")
    assert echo["gap_words"] == 3
    assert echo["anchor"] is False
    s, e = echo["char_span"]
    assert beat.text[s:e] == "objeto"


def test_anchor_term_needs_extreme_proximity(tmp_path):
    filler = " ".join(["alfa", "beta", "gama", "delta", "épsilon", "zeta"] * 2)
    script = make_script(tmp_path, [
        ch("cap1", "El objeto brilla mucho en la noche.", filler + ".", "El objeto cae."),
    ])
    rules = load_rules()
    plain = analyze_dispersion(script, rules)
    assert any(e["lemma"] == "objeto" and not e["anchor"] for e in plain["echoes"])

    anchored_rules = copy.deepcopy(rules)
    anchored_rules["anchor_terms"] = ["objeto"]
    anchored = analyze_dispersion(script, anchored_rules)
    objeto_echoes = [e for e in anchored["echoes"] if e["lemma"] == "objeto"]
    assert objeto_echoes == []
    assert anchored["stats"]["window_words"] == 25
    assert anchored["stats"]["anchor_window_words"] == 12


def test_ngram_saturation_and_term_stats(tmp_path):
    txt = "La forma de los datos importa. La forma de los datos decide. La forma de los datos limita."
    script = make_script(tmp_path, [ch("cap1", txt)])
    res = analyze_dispersion(script, load_rules())
    gram = next(g for g in res["ngrams"] if g["ngram"] == "forma dato")
    assert gram["count"] == 3
    assert gram["max_share"] == 1.0
    term = next(t for t in res["terms"] if t["lemma"] == "dato")
    assert term["count"] == 3
    assert "$" not in term


def test_cv_and_burstiness_computed(tmp_path):
    script = make_script(tmp_path, [ch("cap1",
        "objeto uno. objeto dos. " + " ".join(f"relleno{i}" for i in range(20)) + ". objeto tres.")])
    res = analyze_dispersion(script, load_rules())
    t = next(x for x in res["terms"] if x["lemma"] == "objeto")
    assert t["count"] == 3
    assert t["mean_gap_words"] > 0
    assert t["cv_gap"] >= 0
    assert isinstance(t["centralized"], bool)
    assert "burstiness" in t and "fano_gap" in t
