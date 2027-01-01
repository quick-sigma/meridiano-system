from __future__ import annotations

from scriptviz.classifier import classify_beats
from scriptviz.config import load_concepts, load_rules, load_tags
from scriptviz.graph import analyze_graph

from .helpers import ch, make_script


def test_classifier_uses_declared_function(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           ("Hola.", {"tipo": "intro"}),
           ("El mecanismo es simple.", {"tipo": "bit:atmosfera:original"}),
           ("En resumen, cerramos.", {"tipo": "out:cierre"}),
           ("La síntesis es esta.", {"tipo": "out:sintesis"})),
    ])
    res = classify_beats(script, load_tags())
    labels = {r["beat_id"]: r for r in res["labels"]}
    assert labels["cap1b01"]["label"] == "ejemplo_cotidiano"
    assert labels["cap1b02"]["label"] == "concepto"
    assert labels["cap1b03"]["label"] == "transicion_meta"
    assert labels["cap1b04"]["label"] == "concepto"
    assert all(r["source"] == "declarado" and not r["ambiguous"] for r in res["labels"])


def test_classifier_heuristics_and_ambiguous(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           "Imagina que abres una puerta y ves la luz de la mañana.",
           "El mecanismo consiste en un proceso que significa cambio.",
           "Nació en Viena y descubrió un patrón nuevo."),
    ])
    res = classify_beats(script, load_tags())
    labels = {r["beat_id"]: r for r in res["labels"]}
    assert labels["cap1b01"]["label"] == "ejemplo_cotidiano"
    assert labels["cap1b02"]["label"] == "concepto"
    # empate ficha/historia -> ambiguo
    tie = labels["cap1b03"]
    assert tie["ambiguous"] is True
    assert tie["confidence"] == 0.5
    assert res["n_ambiguous"] >= 1


def test_graph_matrix_orphans_and_paid_promise(tmp_path):
    concepts_cfg = {
        "concepts": [
            {"name": "objeto", "aliases": ["objeto", "objetos"]},
            {"name": "cuerpo", "aliases": ["cuerpo"]},
            {"name": "cine", "aliases": ["cine"]},
        ],
        "aliases": {},
    }
    script = make_script(tmp_path, [
        ch("cap1",
           "El objeto aparece y el cuerpo también.",
           "Veremos más adelante qué pasa con el objeto.",
           "El objeto vuelve a escena."),
        ch("cap2",
           "El cine aparece una vez."),
    ])
    graph = analyze_graph(script, concepts_cfg, load_rules())
    rows = {r["name"]: r for r in graph["concepts"]}
    assert rows["objeto"]["total"] == 3
    assert rows["objeto"]["counts_by_chapter"] == {"cap1": 3, "cap2": 0}
    assert rows["objeto"]["first_beat"] == "cap1b01"
    assert rows["cuerpo"]["total"] == 1
    # cine es huérfano; cuerpo también (ambos 1)
    assert {o["concept"] for o in graph["orphans"]} == {"cuerpo", "cine"}
    # objeto se promete en cap1b02 y reaparece en cap1b03 -> pagada
    assert graph["unpaid_promises"] == []
    # co-ocurrencia objeto-cuerpo en cap1b01
    edge = next(e for e in graph["edges"] if e["source"] == "cuerpo" and e["target"] == "objeto")
    assert edge["weight"] == 1


def test_graph_unpaid_promise(tmp_path):
    concepts_cfg = {"concepts": [{"name": "objeto", "aliases": ["objeto"]}], "aliases": {}}
    script = make_script(tmp_path, [
        ch("cap1",
           "El objeto está aquí.",
           "Veremos más adelante qué pasa con el objeto.",
           "Nada relevante ocurre después.",
           "Tampoco aquí."),
    ])
    graph = analyze_graph(script, concepts_cfg, load_rules())
    assert len(graph["unpaid_promises"]) == 1
    u = graph["unpaid_promises"][0]
    assert u["concept"] == "objeto" and u["beat_id"] == "cap1b02"
    beat = script.beat_by_id("cap1b02")
    assert beat.text[u["char_span"][0]:u["char_span"][1]].lower().startswith("veremos")


def test_graph_auto_concepts_from_bit_declarations(tmp_path):
    script = make_script(tmp_path, [
        ch("cap1",
           ("La atmósfera cambia.", {"tipo": "bit:atmosfera:original"}),
           ("La captura ocurre.", {"tipo": "bit:captura:simple"}),
           ("La atmósfera vuelve.", {"tipo": "bit:atmosfera:consecuencias"})),
    ])
    graph = analyze_graph(script, load_concepts(), load_rules())
    assert graph["concept_source"] == "declarado"
    names = {r["name"] for r in graph["concepts"]}
    assert names == {"atmosfera", "captura"}
    rows = {r["name"]: r for r in graph["concepts"]}
    assert rows["atmosfera"]["total"] == 2
    assert rows["captura"]["total"] == 1
    assert [o["concept"] for o in graph["orphans"]] == ["captura"]
