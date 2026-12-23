import json
from pathlib import Path

from system_app.ingest import (
    _norm_level, clean_md, extract_urls, fmt_duration, human_size, parse_fuentes, parse_info_txt,
)
from system_app.service import episode_dir_matches


def test_clean_md_and_helpers():
    assert clean_md("USGS, *Mineral Commodity Summaries 2026 — Silicon*") == "USGS, Mineral Commodity Summaries 2026 — Silicon"
    assert fmt_duration(3725) == "1:02:05"
    assert fmt_duration(65) == "01:05"
    assert human_size(1536).startswith("1.5")
    assert extract_urls("Ver https://example.org/a y https://example.org/b.") == ["https://example.org/a", "https://example.org/b"]


def test_parse_info_txt(tmp_path):
    p = tmp_path / "clip.mp4.info.txt"
    p.write_text("""=== CITA / ATRIBUCIÓN (formato TASL) ===
Título: Un video
Autor: Canal Demo
Fuente: https://example.org/v
Licencia: CC BY 4.0
Fecha de consulta: 2026-12-23
Tipo: video
Crédito en pantalla: Canal Demo — Un video
Cita sugerida: "Un video" por Canal Demo
""", encoding="utf-8")
    info = parse_info_txt(p)
    assert info["title"] == "Un video" and info["creator"] == "Canal Demo"
    assert info["source"] == "https://example.org/v" and info["credit_line"] == "Canal Demo — Un video"


def test_parse_fuentes_multiple_table_formats(tmp_path):
    p = tmp_path / "FUENTES.md"
    p.write_text("""# FUENTES

## 1. Tabla con código

| # | Fuente | URL | Datos que sostiene | Nivel |
|---|---|---|---|---|
| F01 | Aristóteles, *Historia animalium* | https://example.org/a | Observación de animales | A |
| F02 | Revisión académica | https://example.org/b | Contexto | B |

## 2. Tabla sin código

| Dato | Fuente | URL | Consulta | Confianza |
|---|---|---|---|---|
| China concentró el 80 % | USGS, *Mineral Commodity Summaries 2026* | https://example.org/c.pdf | 22-dic-2026 | Alto |
| Dato con matiz | Informe técnico | https://example.org/d | 23-dic-2026 | Media-Alta (revisión técnica) |

## 3. Tabla con valor narrado

| Dato / afirmación | Valor narrado | Fuente | Nivel |
|---|---|---|---|
| Leibniz describe el binario | 1703 | Leibniz, Explication (1703) | Alto |
""", encoding="utf-8")
    rows = parse_fuentes(p)
    assert len(rows) == 5
    assert rows[0]["code"] == "F01" and rows[0]["title"] == "Aristóteles, Historia animalium"
    assert rows[0]["url"] == "https://example.org/a" and rows[0]["level"] == "A"
    assert rows[0]["section"] == "1. Tabla con código"
    # sin código: no debe confundirse el título de la fuente con un código
    assert rows[2]["code"] == "F03" and rows[2]["title"].startswith("USGS, Mineral Commodity")
    assert rows[2]["annotation"].startswith("China concentró")
    assert rows[2]["level"] == "A"
    assert rows[3]["level"] == "B"
    assert rows[4]["annotation"].startswith("Leibniz describe el binario")
    assert "Valor narrado: 1703" in rows[4]["annotation"]
    assert rows[4]["title"].startswith("Leibniz, Explication")


def test_norm_level():
    assert _norm_level("Alto") == "A"
    assert _norm_level("A") == "A"
    assert _norm_level("Media-Alta (revisión técnica)") == "B"
    assert _norm_level("Media") == "B"
    assert _norm_level("Baja") == "C"
    assert _norm_level("C") == "C"
    assert _norm_level("") == "—"


def test_episode_dir_matches():
    assert episode_dir_matches("CAMPANA_EP01_EL_VIAJE", "01")
    assert episode_dir_matches("CAMPANA_EP01", "01")
    assert episode_dir_matches("CAMPANA_EP1", "1")
    assert not episode_dir_matches("CAMPANA_EP02", "01")
    assert not episode_dir_matches("CAMPANA_EP010", "01")
    assert episode_dir_matches("CAMPANA_EP03", "03")