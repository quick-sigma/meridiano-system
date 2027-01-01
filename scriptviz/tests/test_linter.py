from __future__ import annotations

import copy

from scriptviz.config import load_rules
from scriptviz.linter import RULE_DIMENSIONS, run_linter

from .helpers import ch, make_script

EMPTY_CLAIMS = {"claims": [], "sources_provided": False}
EMPTY_DISP = {"echoes": [], "burst_terms": [], "ngrams": []}


def _labels(script, label="concepto"):
    return {"labels": [{"beat_id": b.id, "label": label} for b in script.all_beats()]}


def _run(script, rules=None, claims=None, disp=None, labels=None, graph=None):
    rules = rules or load_rules()
    return run_linter(
        script, rules,
        claims if claims is not None else EMPTY_CLAIMS,
        disp if disp is not None else EMPTY_DISP,
        labels if labels is not None else _labels(script),
        graph if graph is not None else {"orphans": [], "unpaid_promises": []},
    )


def _rules_of(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_beat_muy_largo_warn_and_crit(tmp_path):
    warn_text = " ".join(f"palabra{i}" for i in range(230)) + "?"
    crit_text = " ".join(f"vocablo{i}" for i in range(270)) + "?"
    script = make_script(tmp_path, [ch("cap1", warn_text, crit_text)])
    findings = _run(script)
    longs = _rules_of(findings, "BEAT_MUY_LARGO")
    assert len(longs) == 2
    assert all(f["dimension"] == "pacing_tts" for f in longs)
    assert {f["severity"] for f in longs} == {"CRIT", "WARN"}


def test_monotonia_funcional(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "Uno.", "Dos.", "Tres.", "Cuatro.")])
    labels = {"labels": [{"beat_id": b.id, "label": "ejemplo_cotidiano"} for b in script.all_beats()]}
    findings = _run(script, labels=labels)
    mono = _rules_of(findings, "MONOTONIA_FUNCIONAL")
    assert len(mono) == 1
    assert mono[0]["beat_id"] == "cap1b01"
    # 3 seguidos de etiqueta no-concepto no bastan si son 'concepto' (umbral 4)
    labels2 = {"labels": [
        {"beat_id": "cap1b01", "label": "concepto"},
        {"beat_id": "cap1b02", "label": "concepto"},
        {"beat_id": "cap1b03", "label": "concepto"},
        {"beat_id": "cap1b04", "label": "ejemplo_cotidiano"},
    ]}
    script2 = make_script(tmp_path, [ch("cap1", "Uno.", "Dos.", "Tres.", "Final.")])
    findings2 = _run(script2, labels=labels2)
    # con 3 conceptos seguidos y un cuarto de otra etiqueta no hay monotonía
    assert _rules_of(findings2, "MONOTONIA_FUNCIONAL") == []


def test_oracion_asfixiante(tmp_path):
    warn_sent = " ".join(f"palabra{i}" for i in range(33)) + ". Fin."
    crit_sent = " ".join(f"termino{i}" for i in range(46)) + ". Fin."
    script = make_script(tmp_path, [ch("cap1", warn_sent, crit_sent)])
    findings = _rules_of(_run(script), "ORACION_ASFIXIANTE")
    assert len(findings) == 2
    assert {f["severity"] for f in findings} == {"WARN", "CRIT"}
    for f in findings:
        beat = script.beat_by_id(f["beat_id"])
        s, e = f["char_span"]
        assert 0 <= s < e <= len(beat.text)


def test_densidad_puntuacion(tmp_path):
    text = "uno, dos, tres, cuatro, cinco, seis, siete, ocho, nueve, diez."
    script = make_script(tmp_path, [ch("cap1", text)])
    dens = _rules_of(_run(script), "DENSIDAD_PUNTUACION")
    assert len(dens) == 1 and dens[0]["severity"] == "WARN"


def test_eco_tts_from_dispersion(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "El objeto brilla. El objeto cae.")])
    beat = script.all_beats()[0]
    idx = beat.text.index("objeto", 10)
    disp = {"echoes": [{"lemma": "objeto", "surface": "objeto", "beat_id": beat.id,
                        "char_span": [idx, idx + 6], "gap_words": 3, "gap_s": 1.2, "anchor": False}],
            "burst_terms": [], "ngrams": []}
    eco = _rules_of(_run(script, disp=disp), "ECO_TTS")
    assert len(eco) == 1
    assert eco[0]["dimension"] == "lexical_health"
    assert beaten_quote(beat, eco[0]) == "objeto"


def beaten_quote(beat, finding):
    s, e = finding["char_span"]
    return beat.text[s:e]


def test_claim_sin_fuente_segun_riesgo_y_ausencia_fuentes(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "El sistema mueve 3 millones de datos.")])
    beat = script.all_beats()[0]
    unmatched = [{"id": "c1", "beat_id": beat.id, "type": "UNLABELED_FIGURE", "risk": "CRIT",
                  "source_status": "UNMATCHED", "quote": beat.text, "char_span": [0, len(beat.text)]}]
    res = _rules_of(_run(script, claims={"claims": unmatched, "sources_provided": True}), "CLAIM_SIN_FUENTE")
    assert len(res) == 1 and res[0]["severity"] == "CRIT"
    res_no = _rules_of(_run(script, claims={"claims": [dict(unmatched[0], source_status="NO_SOURCES_PROVIDED")],
                                            "sources_provided": False}), "CLAIM_SIN_FUENTE")
    assert res_no == []


def test_concepto_huerfano_y_sin_cierre(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "La atmósfera cambia.", "Termina aquí sin más.")])
    graph = {"orphans": [{"concept": "atmósfera", "beat_id": "cap1b01", "count": 1}], "unpaid_promises": []}
    findings = _run(script, graph=graph)
    orph = _rules_of(findings, "CONCEPTO_HUERFANO")
    assert len(orph) == 1 and orph[0]["severity"] == "INFO"
    assert orph[0]["dimension"] == "concept_cohesion"
    bridges = _rules_of(findings, "SIN_CIERRE_PUENTE")
    assert len(bridges) == 1 and bridges[0]["beat_id"] == "cap1b02"
    script2 = make_script(tmp_path, [ch("cap1", "Otra cosa.", "¿Y qué viene después?")])
    findings2 = _run(script2, graph={"orphans": [], "unpaid_promises": []})
    assert _rules_of(findings2, "SIN_CIERRE_PUENTE") == []


def test_gancho_aplazamiento_y_allowlist(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "Esto es importante. Te lo contaré más adelante.")])
    findings = _run(script)
    hooks = _rules_of(findings, "GANCHO_APLAZAMIENTO")
    assert len(hooks) == 1
    assert hooks[0]["dimension"] == "editorial_discipline"
    assert hooks[0]["severity"] == "WARN"
    beat = script.all_beats()[0]
    assert beaten_quote(beat, hooks[0]).lower() == "te lo contaré más adelante"

    rules = copy.deepcopy(load_rules())
    rules["editorial"]["hook_allowlist"] = ["te lo contar"]
    assert _rules_of(_run(script, rules=rules), "GANCHO_APLAZAMIENTO") == []


def test_every_rule_has_dimension_and_offsets_valid(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1", " ".join(f"palabra{i}" for i in range(280)) + ".",
           " ".join(f"vocablo{i}" for i in range(50)) + ".",
           "Uno, dos, tres, cuatro, cinco, seis, siete, ocho, nueve, diez.",
           "Te lo contaré más adelante."),
    ])
    findings = _run(script, graph={"orphans": [{"concept": "x", "beat_id": "cap1b01", "count": 1}], "unpaid_promises": []})
    assert findings
    for f in findings:
        assert f["rule_id"] in RULE_DIMENSIONS
        beat = script.beat_by_id(f["beat_id"])
        s, e = f["char_span"]
        assert 0 <= s <= e <= len(beat.text)
        assert f["severity"] in ("CRIT", "WARN", "INFO")
