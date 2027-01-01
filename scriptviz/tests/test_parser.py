"""Pruebas de Fase 1: parser, oraciones, offsets, normalización y configuración."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scriptviz.config import config_hash, load_concepts, load_rules, load_tags
from scriptviz.models import canonical_dumps
from scriptviz.parser import ParseError, cross_check, load_script, parse_beats_json, parse_guion_markdown
from scriptviz.textnorm import (
    count_words,
    normalize_analysis,
    split_sentences,
    strip_markdown_inline,
)

CANAL = Path(__file__).resolve().parents[3]
EP07 = CANAL / "Documentales" / "07_La_experiencia_disenada"


def _beat_dict(bid: str, text: str, declared: int | None = None, **extra):
    d = {"id": bid, "text": text}
    if declared is not None:
        d["words"] = declared
    d.update(extra)
    return d


def _minimal_json(tmp_path: Path, chapters, **meta) -> Path:
    data = {
        "title": meta.pop("title", "Prueba"),
        "episode": "EP99",
        "wpm_estimate": 125,
        "pause_between_beats_s": 0.45,
        "chapters": chapters,
    }
    data.update(meta)
    p = tmp_path / "beats_es.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


# ------------------------------------------------------------------ parser JSON
def test_parse_beats_json_minimal(tmp_path):
    chapters = [
        {"id": "cap1", "title": "Uno", "question": "¿P1?", "mood": "descubrimiento", "start_s": 0.0, "end_s": 10.0,
         "beats": [_beat_dict("cap1b01", "Primera oración. Segunda oración.", 4, tipo="intro", tipo_label="Introducción")]},
        {"id": "cap2", "title": "Dos", "beats": [_beat_dict("cap2b01", "Otra frase con 3.5 y 1.000.", 6)]},
    ]
    p = _minimal_json(tmp_path, chapters)
    script = parse_beats_json(p)
    assert [c.id for c in script.chapters] == ["cap1", "cap2"]
    beats = script.all_beats()
    assert [b.id for b in beats] == ["cap1b01", "cap2b01"]
    assert beats[0].sentences[0].text == "Primera oración."
    assert beats[0].sentences[1].text == "Segunda oración."
    assert beats[0].declared_function == "intro"
    assert beats[0].word_count_declared == 4
    assert beats[0].word_count_actual == 4
    assert script.wpm_target == 125.0
    assert script.pause_between_beats_s == 0.45
    assert script.pause_between_chapters_s == 2.0
    assert not [w for w in script.warnings if w["code"] == "WORD_COUNT_MISMATCH"]


def test_duplicate_beat_ids_fail(tmp_path):
    chapters = [{"id": "cap1", "title": "Uno", "beats": [
        _beat_dict("dup", "Hola mundo."), _beat_dict("dup", "Otra cosa.")]}]
    p = _minimal_json(tmp_path, chapters)
    with pytest.raises(ParseError, match="duplicado"):
        parse_beats_json(p)


def test_duplicate_chapter_ids_fail(tmp_path):
    chapters = [{"id": "cap1", "title": "Uno", "beats": [_beat_dict("b1", "Hola.")]},
                {"id": "cap1", "title": "Dos", "beats": [_beat_dict("b2", "Chao.")]}]
    p = _minimal_json(tmp_path, chapters)
    with pytest.raises(ParseError, match="duplicado"):
        parse_beats_json(p)


def test_word_count_mismatch_warns(tmp_path):
    chapters = [{"id": "cap1", "title": "Uno", "beats": [
        _beat_dict("b1", "uno dos tres cuatro cinco seis siete ocho nueve diez", 20)]}]
    p = _minimal_json(tmp_path, chapters)
    script = parse_beats_json(p)
    warns = [w for w in script.warnings if w["code"] == "WORD_COUNT_MISMATCH"]
    assert len(warns) == 1
    assert warns[0]["beat_id"] == "b1"
    assert warns[0]["details"]["declared"] == 20
    assert warns[0]["details"]["actual"] == 10


def test_missing_title_fails(tmp_path):
    p = tmp_path / "beats_es.json"
    p.write_text(json.dumps({"chapters": []}), encoding="utf-8")
    with pytest.raises(ParseError, match="title"):
        parse_beats_json(p)


# ------------------------------------------------------------------ oraciones / offsets
def test_split_sentences_offsets_exact():
    text = (
        "El Dr. Pérez llegó a las 3.5 de la tarde. ¿Viste el p. ej. de 1.000 casos? "
        "«Dijo: hola.» Luego se fue."
    )
    spans = split_sentences(text)
    assert len(spans) == 4
    for sp in spans:
        assert text[sp.start_char:sp.end_char] == sp.text
    assert spans[0].text.startswith("El Dr. Pérez")
    assert spans[1].text.startswith("¿Viste el p. ej.")
    assert spans[2].text == "«Dijo: hola.»"
    assert spans[3].text == "Luego se fue."


def test_split_sentences_no_mutation_and_trim():
    text = "  Hola.   Mundo!  "
    spans = split_sentences(text)
    assert [s.text for s in spans] == ["Hola.", "Mundo!"]
    assert all(text[s.start_char:s.end_char] == s.text for s in spans)


def test_count_words_and_normalize():
    assert count_words("El niño come 3.5 manzanas.") == 5
    assert normalize_analysis("  El NIÑO comió  ") == "el nino comio"
    assert strip_markdown_inline("**Hola** *mundo* [enlace](https://x.cl) `código`") == "Hola mundo enlace código"


# ------------------------------------------------------------------ Markdown
def test_parse_guion_markdown_synthetic(tmp_path):
    md = """# UN TÍTULO — Guion literario ES (TTS-ready)

**Canal:** MERIDIANO · **Episodio:** 12 · **Versión:** 2.0 · **Duración estimada:** 10:00 a 125 palabras/min + pausas de 0.45 s entre beats y 2 s por capítulo

## Capítulo 1 · Primero · 00:00–05:00 (05:00)

**Subtítulo:** Sub uno
**Pregunta del capítulo:** ¿Pregunta uno?
**Música / mood:** asombro · **Palabras:** 6 · **Beats:** 1

### Beat cap1b01 · 00:00–01:00 · 6 palabras · Intro

> Uno dos tres. Cuatro cinco seis.

**Fuentes (cita en pantalla):** — nada

## Capítulo 2 · Segundo · 05:02–10:00 (04:58)

### Beat cap2b01 · 05:02–06:00 · 5 palabras

> Siete ocho nueve diez once.
"""
    p = tmp_path / "GUION_LITERARIO_ES.md"
    p.write_text(md, encoding="utf-8")
    s = parse_guion_markdown(p)
    assert s.title == "UN TÍTULO"
    assert s.episode == "12"
    assert s.version == "2.0"
    assert s.wpm_target == 125.0
    assert [c.id for c in s.chapters] == ["cap1", "cap2"]
    assert s.chapters[0].subtitle == "Sub uno"
    assert s.chapters[0].question == "¿Pregunta uno?"
    assert s.chapters[0].mood == "asombro"
    assert len(s.all_beats()) == 2
    b = s.all_beats()[0]
    assert b.text == "Uno dos tres. Cuatro cinco seis."
    assert b.word_count_declared == 6
    assert b.word_count_actual == 6
    assert b.sentences[0].text == "Uno dos tres."
    assert not [w for w in s.warnings if w["code"] == "WORD_COUNT_MISMATCH"]


@pytest.mark.skipif(not EP07.is_dir(), reason="EP07 no está en este checkout")
def test_ep07_json_and_markdown_equivalent():
    js = load_script(EP07 / "beats_es.json")
    md = load_script(EP07 / "GUION_LITERARIO_ES.md")
    assert len(js.chapters) == len(md.chapters) == 3
    assert len(js.all_beats()) == len(md.all_beats()) == 53
    assert js.total_words == md.total_words
    assert cross_check(js, md) == []
    for beat in md.all_beats():
        for sent in beat.sentences:
            assert 0 <= sent.start_char < sent.end_char <= len(beat.text)
            assert beat.text[sent.start_char:sent.end_char] == sent.text


@pytest.mark.skipif(
    not (CANAL / "Documentales" / "04_El_lenguaje_de_los_sistemas" / "beats_es.json").is_file(),
    reason="EP04 no está en este checkout",
)
def test_cross_check_detects_ep04_representation_drift():
    ep04 = CANAL / "Documentales" / "04_El_lenguaje_de_los_sistemas"
    js = load_script(ep04 / "beats_es.json")
    md = load_script(ep04 / "GUION_LITERARIO_ES.md")
    warnings = cross_check(js, md)
    codes = {w["code"] for w in warnings}
    assert "CROSS_INPUT_WORD_COUNT" in codes or "CROSS_INPUT_BEATS" in codes
    assert all(w["severity"] == "WARN" for w in warnings)


# ------------------------------------------------------------------ determinismo / config
def test_canonical_dumps_is_stable():
    a = {"b": [1.23456, 2.0], "a": {"z": -0.0, "y": 3}}
    b = {"a": {"y": 3, "z": 0.0}, "b": [1.2346, 2.0]}
    assert canonical_dumps(a) == canonical_dumps(b)
    assert canonical_dumps(a, pretty=True) == canonical_dumps(b, pretty=True)


def test_config_defaults_and_hash_deterministic():
    rules = load_rules()
    tags = load_tags()
    concepts = load_concepts()
    assert rules["pacing"]["beat_warn_words"] == 220
    assert rules["editorial"]["hook_severity"] == "WARN"
    assert rules["editorial"]["hook_allowlist"] == []
    assert "ficha" in tags["labels"]
    assert concepts["concepts"] == []
    assert config_hash(rules) == config_hash(load_rules())
    assert config_hash(rules) != config_hash({**rules, "version": 2})
