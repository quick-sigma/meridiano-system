from __future__ import annotations

import json
from pathlib import Path

import pytest

from scriptviz import renderer
from system_app import scriptviz_service as svs_mod
from system_app.db import Store
from system_app.scriptviz_service import (
    AuditBundle,
    ScriptVizError,
    audit_project_script,
    clear_project_cache,
    save_audit_report,
)
from system_app.service import SystemService

FIXED = "2027-01-01T12:00:00-03:00"

MD_TEMPLATE = """# DEMO — Guion literario ES (TTS-ready)

**Canal:** MERIDIANO · **Episodio:** 07 · **Versión:** 1.0

## Capítulo 1 · Uno · 00:00–01:00 (01:00)

### Beat cap1b01 · 00:00–01:00 · {words} palabras · Intro

> {text}
"""


def _make_env(tmp_path: Path):
    canal = tmp_path / "Canal"
    ep = canal / "Documentales" / "07_Demo"
    ep.mkdir(parents=True)
    text = "El objeto brilla. El objeto cae."
    beats = {
        "episode": "EP07", "title": "Demo", "version": "1.0", "language": "Spanish",
        "wpm_estimate": 125, "chapters": [
            {"id": "cap1", "title": "Uno", "question": "¿Demo?", "mood": "descubrimiento",
             "start_s": 0.0, "end_s": 60.0,
             "beats": [{"id": "cap1b01", "text": text, "words": 6, "start_s": 0.0, "end_s": 60.0, "tipo": "intro"}]},
        ],
    }
    (ep / "beats_es.json").write_text(json.dumps(beats, ensure_ascii=False), encoding="utf-8")
    (ep / "GUION_LITERARIO_ES.md").write_text(MD_TEMPLATE.format(words=6, text=text), encoding="utf-8")
    (ep / "FUENTES.md").write_text("# Fuentes\n\nEl objeto aparece en el texto.", encoding="utf-8")
    (ep / "INVESTIGACION.md").write_text("# Investigación\n\nNotas sobre el objeto.", encoding="utf-8")
    (ep / "tts_lexicon.json").write_text(json.dumps({"objeto": "objeto"}), encoding="utf-8")
    data = tmp_path / "datos"
    store = Store(data)
    store.upsert_project({
        "id": "ep07", "slug": "07_Demo", "title": "Demo", "dir_rel": "Documentales/07_Demo",
        "scripts": [{"rel_path": "Documentales/07_Demo/GUION_LITERARIO_ES.md", "key": "GUION_LITERARIO_ES.md",
                     "label": "Guión literario · ES"}],
    })
    svc = SystemService(store, canal, data, False)
    return svc, store, canal, ep, data


def test_adapter_prefers_beats_json_and_uses_cache(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    b1 = audit_project_script(svc, "ep07", now=FIXED)
    assert isinstance(b1, AuditBundle)
    assert b1.cache_hit is False
    assert b1.request.input_path == ep / "beats_es.json"
    assert b1.request.alternative_path == ep / "GUION_LITERARIO_ES.md"
    assert [p.name for p in b1.request.source_paths] == ["FUENTES.md", "INVESTIGACION.md"]
    assert b1.request.lexicon_path == ep / "tts_lexicon.json"
    assert b1.report["cross_check"]["used"] is True
    assert b1.report["cross_check"]["n_warnings"] == 0
    fp = b1.report["fingerprint"]
    assert b1.cache_dir == data / "auditorias" / "ep07" / "beats_es" / fp
    assert (b1.cache_dir / "audit_report.json").is_file()
    assert (b1.cache_dir / "reporte_auditoria.md").is_file()
    assert (b1.cache_dir / "dashboard.html").is_file()
    manifest = json.loads((b1.cache_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["fingerprint"] == fp
    assert manifest["input_signature"] == b1.cache_key
    assert manifest["adapter_version"] == svs_mod.ADAPTER_VERSION
    roles = sorted(f["role"] for f in manifest["files"])
    assert roles == ["alternative", "input", "lexicon", "source", "source"]
    for f in manifest["files"]:
        assert len(f["sha256"]) == 64 and f["mtime_ns"] > 0 and f["size"] > 0
    assert set(manifest["artifacts"]) == {"audit_report.json", "reporte_auditoria.md", "dashboard.html"}

    b2 = audit_project_script(svc, "ep07")
    assert b2.cache_hit is True
    assert b2.cache_dir == b1.cache_dir
    assert b2.report["fingerprint"] == fp
    assert b2.report["generated_at"] == b1.report["generated_at"]


def test_cache_invalidates_on_sources_lexicon_and_engine(tmp_path, monkeypatch):
    svc, store, canal, ep, data = _make_env(tmp_path)
    b1 = audit_project_script(svc, "ep07", now=FIXED)
    (ep / "FUENTES.md").write_text("# Fuentes\n\nEl objeto aparece.\nLínea nueva.\n", encoding="utf-8")
    b2 = audit_project_script(svc, "ep07", now=FIXED)
    assert b2.cache_hit is False
    assert b2.cache_key != b1.cache_key
    assert b2.report["fingerprint"] != b1.report["fingerprint"]
    assert b1.cache_dir.is_dir() and b2.cache_dir.is_dir()

    # el lexicón también invalida
    (ep / "tts_lexicon.json").write_text(json.dumps({"objeto": "objeto", "otra": "otra"}), encoding="utf-8")
    b3 = audit_project_script(svc, "ep07", now=FIXED)
    assert b3.cache_hit is False and b3.cache_key != b2.cache_key

    # cambio de motor (p. ej. código de scriptviz/cli) invalida aunque los archivos no cambien
    assert audit_project_script(svc, "ep07").cache_hit is True
    monkeypatch.setattr(svs_mod, "engine_hash", lambda: "f" * 64)
    b4 = audit_project_script(svc, "ep07", now=FIXED)
    assert b4.cache_hit is False
    assert b4.cache_key != b3.cache_key
    assert audit_project_script(svc, "ep07").cache_hit is True


def test_cache_refresh_and_corruption_recovery(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    b1 = audit_project_script(svc, "ep07", now=FIXED)
    # refresh explícito recalcula aunque haya caché válida
    b2 = audit_project_script(svc, "ep07", refresh=True, now=FIXED)
    assert b2.cache_hit is False and b2.cache_dir == b1.cache_dir
    # artefacto corrupto -> no se sirve caché rota
    (b1.cache_dir / "dashboard.html").unlink()
    b3 = audit_project_script(svc, "ep07", now=FIXED)
    assert b3.cache_hit is False
    assert (b3.cache_dir / "dashboard.html").is_file()
    assert audit_project_script(svc, "ep07").cache_hit is True


def test_cross_check_warns_on_markdown_drift(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    (ep / "GUION_LITERARIO_ES.md").write_text(
        MD_TEMPLATE.format(words=6, text="El objeto brilla. El objeto cae. Texto extra."), encoding="utf-8")
    b = audit_project_script(svc, "ep07", now=FIXED)
    codes = [w["code"] for w in b.report["warnings"]]
    assert "CROSS_INPUT_WORD_COUNT" in codes
    assert b.report["cross_check"]["used"] is True
    assert b.report["cross_check"]["n_warnings"] >= 1


def test_resolve_errors(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    with pytest.raises(ScriptVizError):
        audit_project_script(svc, "ep99")
    with pytest.raises(ScriptVizError):
        audit_project_script(svc, "ep07", "Documentales/07_Demo/NO_EXISTE.md")


def test_save_versioned_dedup_and_previous_fingerprint(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    bundle = audit_project_script(svc, "ep07", now=FIXED)
    res1 = save_audit_report(svc, "ep07", bundle=bundle, now=FIXED)
    assert res1["saved"] is True and res1["deduplicated"] is False
    assert res1["version"] == "v1" and res1["version_label"] == "v1_20270101"
    vdir1 = Path(res1["version_dir"])
    assert vdir1 == ep / "auditoria" / "beats_es" / "v1_20270101"
    assert sorted(p.name for p in vdir1.iterdir()) == ["audit_report.json", "dashboard.html", "manifest.json", "reporte_auditoria.md"]
    m1 = json.loads((vdir1 / "manifest.json").read_text(encoding="utf-8"))
    assert m1["fingerprint"] == bundle.report["fingerprint"]
    assert m1["previous_fingerprint"] is None
    assert res1["snapshot_errors"] == []
    assert len(res1["snapshots"]) == 4
    # Git local registró versiones
    rel_report = res1["rel_dir"] + "/audit_report.json"
    assert svc.versions(rel_path=rel_report), "debe quedar versión en el Git local"

    # mismo fingerprint -> deduplica y no crea v2
    res2 = save_audit_report(svc, "ep07", bundle=bundle, now=FIXED)
    assert res2["saved"] is False and res2["deduplicated"] is True
    assert res2["version"] == "v1"
    assert sorted(p.name for p in (ep / "auditoria" / "beats_es").iterdir()) == ["v1_20270101"]

    # nueva fuente -> nueva versión con referencia al fingerprint previo
    (ep / "FUENTES.md").write_text("# Fuentes\n\nOtro contenido distinto.\n", encoding="utf-8")
    bundle2 = audit_project_script(svc, "ep07", now=FIXED)
    res3 = save_audit_report(svc, "ep07", bundle=bundle2, now=FIXED)
    assert res3["saved"] is True and res3["version"] == "v2"
    assert res3["version_label"] == "v2_20270101"
    m2 = json.loads((Path(res3["version_dir"]) / "manifest.json").read_text(encoding="utf-8"))
    assert m2["previous_fingerprint"] == bundle.report["fingerprint"]
    assert m2["fingerprint"] == bundle2.report["fingerprint"]
    assert m2["fingerprint"] != m2["previous_fingerprint"]
    assert (Path(res3["version_dir"]) / "audit_report.json").is_file()
    assert sorted(p.name for p in (ep / "auditoria" / "beats_es").iterdir()) == ["v1_20270101", "v2_20270101"]

    # mismo día: siguiente versión usa v3 con la misma fecha
    (ep / "FUENTES.md").write_text("# Fuentes\n\nTercer contenido.\n", encoding="utf-8")
    bundle3 = audit_project_script(svc, "ep07", now=FIXED)
    res4 = save_audit_report(svc, "ep07", bundle=bundle3, now=FIXED)
    assert res4["version"] == "v3" and res4["version_label"] == "v3_20270101"


def test_save_snapshot_failure_does_not_lose_artifacts(tmp_path, monkeypatch):
    svc, store, canal, ep, data = _make_env(tmp_path)
    bundle = audit_project_script(svc, "ep07", now=FIXED)

    def boom(*_a, **_k):
        raise RuntimeError("git caído")

    monkeypatch.setattr(svc, "snapshot_asset", boom)
    res = save_audit_report(svc, "ep07", bundle=bundle, now=FIXED)
    assert res["saved"] is True
    assert res["snapshots"] == []
    assert res["snapshot_errors"] and "git caído" in res["snapshot_errors"][0]
    assert (Path(res["version_dir"]) / "manifest.json").is_file()


def test_clear_project_cache(tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    bundle = audit_project_script(svc, "ep07", now=FIXED)
    assert bundle.cache_dir.is_dir()
    n = clear_project_cache(svc, "ep07")
    assert n == 1
    assert not bundle.cache_dir.exists()