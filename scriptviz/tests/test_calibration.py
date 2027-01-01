"""Regresión de la calibración de ecos TTS (Fase 6).

Fija el comportamiento de la ventana 25 palabras / 10 s, las stopwords ampliadas
(numerales, fechas y unidades) y los términos ancla automáticos, además del
resultado calibrado de EP07 si el episodio está presente en el checkout.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scriptviz.audit import run_audit
from scriptviz.config import load_rules
from scriptviz.dispersion import analyze_dispersion
from scriptviz.parser import load_script

from .helpers import ch, make_script

CANAL = Path(__file__).resolve().parents[3]
EP07 = CANAL / "Documentales" / "07_La_experiencia_disenada"


def _rules_no_auto():
    rules = copy.deepcopy(load_rules())
    rules["lexical"]["anchor_top_terms"] = 0
    return rules


def test_calibrated_defaults():
    lex = load_rules()["lexical"]
    assert lex["echo_window_words"] == 25
    assert lex["echo_window_s"] == 10.0
    assert lex["anchor_top_terms"] == 12
    assert lex["anchor_top_min_occurrences"] == 8
    assert lex["anchor_window_factor"] == 0.5


def test_auto_anchor_only_fires_on_extreme_proximity(tmp_path):
    fillers = ["alfa", "beta", "gama", "delta", "epsilon", "zeta", "eta", "theta", "iota",
               "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi", "rho"]
    script = make_script(tmp_path, [ch(
        "cap1",
        "El planeta gira. El planeta brilla. El planeta canta. El planeta calla. El planeta ríe.",
        "El planeta gira. El planeta brilla. El planeta cae.",
        " ".join(fillers) + ". El planeta se apaga.",
    )])
    refine = load_rules()
    res = analyze_dispersion(script, refine)
    assert res["stats"]["window_words"] == 25
    assert res["stats"]["anchor_window_words"] == 12
    assert "planeta" in res["auto_anchor_terms"]
    planet_echoes = [e for e in res["echoes"] if e["lemma"] == "planeta"]
    # 8 apariciones; solo los ecos próximos (gap 3, bajo el umbral extremo de 12) disparan y van marcados como anchor
    assert len(planet_echoes) == 7
    assert all(e["gap_words"] == 3 and e["anchor"] is True for e in planet_echoes)

    # sin anchors automáticos, el gap 20 también dispararía y ninguno sería anchor
    plain = analyze_dispersion(script, _rules_no_auto())
    plain_gaps = sorted(e["gap_words"] for e in plain["echoes"] if e["lemma"] == "planeta")
    assert plain_gaps == [3, 3, 3, 3, 3, 3, 3, 20]
    assert all(e["anchor"] is False for e in plain["echoes"] if e["lemma"] == "planeta")


def test_window_boundary_25_words(tmp_path):
    def script_for(filler_count: int):
        fillers = " ".join(f"relleno{i}" for i in range(filler_count)) + "."
        return make_script(tmp_path / f"f{filler_count}", [ch(
            "cap1", "El cristal brilla.", fillers, "El cristal cae.")])

    # gap = filler_count + 3: 21 rellenos -> 24 palabras (dentro); 23 rellenos -> 26 (fuera)
    inside = analyze_dispersion(script_for(21), _rules_no_auto())
    gaps_in = [e["gap_words"] for e in inside["echoes"] if e["lemma"] == "cristal"]
    assert gaps_in == [24]
    outside = analyze_dispersion(script_for(23), _rules_no_auto())
    gaps_out = [e["gap_words"] for e in outside["echoes"] if e["lemma"] == "cristal"]
    assert gaps_out == []


def test_numeric_date_and_unit_stopwords_do_not_echo(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           "En mil novecientos ochenta y seis algo pasó. En mil novecientos noventa pasó otra vez.",
           "La hora pasa. La hora vuelve. El metro llega. El metro se va."),
    ])
    res = analyze_dispersion(script, load_rules())
    lemmas = {e["lemma"] for e in res["echoes"]}
    assert "noveciento" not in lemmas
    assert "hora" not in lemmas
    assert "metro" not in lemmas


@pytest.mark.skipif(not (EP07 / "beats_es.json").is_file(), reason="EP07 no está en este checkout")
def test_ep07_regression_after_calibration():
    """Línea base de calibración (1-ene-2027). Si se edita EP07 o rules.yaml, actualizar con intención."""
    script = load_script(EP07 / "beats_es.json")
    lexicon = json.loads((EP07 / "tts_lexicon.json").read_text(encoding="utf-8"))
    rep = run_audit(script, sources=None, lexicon=lexicon, now="2027-01-01T12:00:00-03:00")
    sc = rep["scorecard"]
    sub = sc["subindices"]
    assert sc["global"] == pytest.approx(82.6951, abs=1e-4)
    assert sc["band"] == "atencion"
    assert sub["pacing_tts"]["score"] == pytest.approx(64.8143, abs=1e-4)
    assert sub["lexical_health"]["score"] == pytest.approx(77.1014, abs=1e-4)
    assert sub["verifiability"]["score"] is None and sub["verifiability"]["status"] == "na"
    assert sub["concept_cohesion"]["score"] == 100.0
    assert sub["editorial_discipline"]["score"] == 100.0
    assert sub["linter_cleanliness"]["score"] == pytest.approx(84.4841, abs=1e-4)
    disp = rep["dispersion"]
    assert len(disp["echoes"]) == 159
    assert disp["stats"]["n_anchor_echoes"] == 23
    assert disp["auto_anchor_terms"] == [
        "aplicacion", "atmosfera", "cosa", "cuerpo", "diseno", "experiencia",
        "fenomenologia", "forma", "hacer", "objeto", "pantalla", "tiempo",
    ]
    assert len(rep["findings"]) == 215
    assert rep["claims"]["counts"].get("NO_SOURCES_PROVIDED") == 26
    # el eco ya no domina el total de hallazgos de forma abrumadora
    echo_share = len(disp["echoes"]) / len(rep["findings"])
    assert 0.5 < echo_share < 0.8