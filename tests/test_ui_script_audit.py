from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from scriptviz.textnorm import count_words
from system_app.db import Store
from system_app.service import SystemService

FIXED = "2027-01-01T12:00:00-03:00"

MD_TEMPLATE = """# DEMO — Guion literario ES (TTS-ready)

**Canal:** MERIDIANO · **Episodio:** 07 · **Versión:** 1.0

## Capítulo 1 · Uno · 00:00–02:00 (02:00)

### Beat cap1b01 · 00:00–01:00 · {w1} palabras · Intro

> {t1}

### Beat cap1b02 · 01:00–02:00 · {w2} palabras · Intro

> {t2}
"""

TEXT1 = "El objeto brilla. El objeto cae."
TEXT2 = "En 1948 el objeto publicó 25 bits. Un cohete se desintegró en 1969."


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


def _wait(qapp, predicate, timeout: float = 15.0, what: str = "condición"):
    t0 = time.time()
    while not predicate():
        qapp.processEvents()
        time.sleep(0.01)
        if time.time() - t0 > timeout:
            raise AssertionError(f"timeout esperando {what}")
    qapp.processEvents()


def _make_env(tmp_path: Path):
    canal = tmp_path / "Canal"
    ep = canal / "Documentales" / "07_Demo"
    ep.mkdir(parents=True)
    beats = {
        "episode": "EP07", "title": "Demo", "version": "1.0", "language": "Spanish",
        "wpm_target": 125, "chapters": [
            {"id": "cap1", "title": "Uno", "question": "¿Demo?", "mood": "descubrimiento",
             "start_s": 0.0, "end_s": 120.0,
             "beats": [
                 {"id": "cap1b01", "text": TEXT1, "words": count_words(TEXT1), "start_s": 0.0, "end_s": 60.0, "tipo": "intro"},
                 {"id": "cap1b02", "text": TEXT2, "words": count_words(TEXT2), "start_s": 60.0, "end_s": 120.0, "tipo": "intro"},
             ]},
        ],
    }
    (ep / "beats_es.json").write_text(json.dumps(beats, ensure_ascii=False), encoding="utf-8")
    (ep / "GUION_LITERARIO_ES.md").write_text(
        MD_TEMPLATE.format(w1=count_words(TEXT1), t1=TEXT1, w2=count_words(TEXT2), t2=TEXT2), encoding="utf-8")
    (ep / "FUENTES.md").write_text("# Fuentes\n\nEl objeto aparece en el texto. Bits y bytes.", encoding="utf-8")
    (ep / "INVESTIGACION.md").write_text("# Investigación\n\nNotas sobre el objeto y los bits.", encoding="utf-8")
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


SCRIPT_REL = "Documentales/07_Demo/GUION_LITERARIO_ES.md"


def _open_editor(qapp, svc, canal):
    from system_app.ui.script_editor import GuionEditor
    ed = GuionEditor(svc, canal, SCRIPT_REL, project_id="ep07")
    ed.resize(1180, 860)
    ed.show()
    qapp.processEvents()
    return ed


def _audit_via_tab(qapp, ed):
    ed.audit_panel.ensure_audit()
    qapp.processEvents()
    assert ed.side_stack.currentIndex() == 1
    _wait(qapp, lambda: not ed.audit_panel.loading and ed.audit_panel.report is not None, what="auditoría")
    return ed.audit_panel


def test_audit_subtab_autoloads_in_background_and_renders_views(qapp, tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    ed = _open_editor(qapp, svc, canal)
    assert [b.text() for b in ed.side_tabs._buttons][:3] == ["Diseños · 0", "Auditoría", "Comentarios"]
    # la pestaña Guión muestra la Auditoría por defecto y la lanza automáticamente
    assert ed.side_tabs.currentIndex() == 1
    assert ed.side_stack.currentIndex() == 1
    panel = ed.audit_panel
    _wait(qapp, lambda: not panel.loading and panel.report is not None, what="auditoría automática al abrir Guión")

    # Reauditar arranca en segundo plano: la UI no se bloquea (loading síncrono antes de procesar eventos)
    panel.reaudit()
    assert panel.loading is True
    qapp.processEvents()
    _wait(qapp, lambda: not panel.loading and panel.report is not None, what="reauditoría")
    assert panel.report["scorecard"]["global"] > 0
    assert "Listo" in panel.status_lbl.text()
    pix = panel.grab()
    assert not pix.isNull()

    # recorrer las 6 vistas y comprobar que cada una pinta sin errores
    for key in ("scorecard", "findings", "timeline", "scouting", "claims", "graph"):
        panel.set_view(key)
        qapp.processEvents()
        assert not panel.grab().isNull(), key
        if key == "findings":
            assert len(panel.finding_cards) >= 1
            assert len(panel.finding_cards) <= 25
        if key == "claims":
            assert len(panel.claim_cards) >= 1
        if key == "timeline":
            assert panel.findChildren(__import__("PyQt6.QtWidgets", fromlist=["QProgressBar"]).QProgressBar)
        if key == "graph":
            assert panel.findChild(__import__("PyQt6.QtWidgets", fromlist=["QTableWidget"]).QTableWidget, "auditConceptTable") is not None

    # filtro por severidad
    panel.set_view("findings")
    qapp.processEvents()
    panel._on_find_sev("CRIT")
    qapp.processEvents()
    assert all(c._severity == "CRIT" for c in panel.finding_cards)
    panel._on_find_sev("Todos")
    qapp.processEvents()
    # filtro de claims UNMATCHED
    panel.set_view("claims")
    qapp.processEvents()
    panel._on_claim_status("UNMATCHED")
    qapp.processEvents()
    assert all(c._source_status == "UNMATCHED" for c in panel.claim_cards)
    ed.close()
    qapp.processEvents()


def test_click_finding_locates_and_handles_drift(qapp, tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    ed = _open_editor(qapp, svc, canal)
    panel = _audit_via_tab(qapp, ed)
    panel.set_view("findings")
    qapp.processEvents()

    # hallazgo con cita localizable (ECO_TTS sobre "objeto")
    card = next((c for c in panel.finding_cards if c._beat_id == "cap1b01" and c._quote), panel.finding_cards[0])
    card.activate()
    qapp.processEvents()
    assert ed._editing is True
    selected = ed.editor.textCursor().selectedText().replace("\u2029", " ")
    assert selected, "debe quedar un fragmento seleccionado en el editor"
    text_now = ed.editor.toPlainText()
    beat_pos = text_now.index("### Beat cap1b01")
    assert text_now.index(selected.split()[0], beat_pos) >= beat_pos
    assert ed._locate_from_audit("cap1b01", "El objeto brilla.") == "exact"
    cur = ed.editor.textCursor()
    assert ed.editor.toPlainText()[cur.selectionStart():cur.selectionEnd()] == "El objeto brilla."

    # claim -> también localiza
    panel.set_view("claims")
    qapp.processEvents()
    claim_card = panel.claim_cards[0]
    claim_card.activate()
    qapp.processEvents()
    sel_claim = ed.editor.textCursor().selectedText().replace("\u2029", " ")
    assert sel_claim and len(sel_claim) > 5

    # guion editado a mano: la cita ya no coincide -> respaldo enfoca el beat y avisa
    edited = ed.editor.toPlainText().replace("El objeto cae.", "El objeto ya no está.")
    assert edited != ed.editor.toPlainText()
    ed.editor.setPlainText(edited)
    qapp.processEvents()
    status = ed._locate_from_audit("cap1b01", "El objeto cae.")
    assert status == "beat"
    cur = ed.editor.textCursor()
    assert "### Beat cap1b01" in ed.editor.toPlainText()[cur.selectionStart():cur.selectionEnd()]

    # beat inexistente -> aviso sin excepción
    assert ed._locate_from_audit("cap9b99", "texto que no existe") == "not_found"
    ed.close()
    qapp.processEvents()


def test_save_marks_stale_and_reaudit_refreshes(qapp, tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    ed = _open_editor(qapp, svc, canal)
    panel = _audit_via_tab(qapp, ed)
    fp1 = panel.report["fingerprint"]

    # guardar guion desde el editor -> auditoría queda desactualizada pero no se relanza sola
    ed._toggle_edit()
    qapp.processEvents()
    ed.editor.setPlainText(ed.editor.toPlainText() + "\n\nNota nueva al final.\n")
    ed._save()
    qapp.processEvents()
    assert panel._stale is True
    assert "Reauditar" in panel.status_lbl.text()
    assert panel.report["fingerprint"] == fp1  # no se ha reauditado aún

    # al volver a abrir la subpestaña o pulsar Reauditar, se recalcula en segundo plano
    panel.reaudit()
    assert panel.loading is True
    qapp.processEvents()
    _wait(qapp, lambda: not panel.loading, what="reauditoría")
    assert panel._stale is False
    assert panel.bundle is not None and panel.bundle.cache_hit is False
    assert "recién auditado" in panel.status_lbl.text()

    # cambio de archivo en disco (beats_es.json) detectado por firma al abrir la subpestaña
    panel.set_view("findings")
    qapp.processEvents()
    beats_path = ep / "beats_es.json"
    beats = json.loads(beats_path.read_text(encoding="utf-8"))
    beats["chapters"][0]["beats"][1]["text"] = "En 1950 el cohete despegó y se desintegró."
    beats_path.write_text(json.dumps(beats, ensure_ascii=False), encoding="utf-8")
    ed.side_tabs.set_current(0, emit=True)
    ed.side_tabs.set_current(1, emit=True)
    qapp.processEvents()
    _wait(qapp, lambda: not panel.loading and panel.report is not None, what="auditoría tras cambio en disco")
    assert panel.report["fingerprint"] != fp1
    assert panel.bundle is not None and panel.bundle.cache_hit is False
    ed.close()
    qapp.processEvents()


def test_panel_saves_versioned_report_and_deduplicates(qapp, tmp_path):
    svc, store, canal, ep, data = _make_env(tmp_path)
    ed = _open_editor(qapp, svc, canal)
    panel = _audit_via_tab(qapp, ed)
    panel.save_report()
    assert panel.loading is True
    qapp.processEvents()
    _wait(qapp, lambda: not panel.loading and panel._last_save is not None, timeout=25.0, what="guardado")
    first = panel._last_save
    assert first["saved"] is True and first["deduplicated"] is False
    assert first["version"] == "v1"
    vdir = Path(first["version_dir"])
    assert vdir.parent == ep / "auditoria" / "beats_es"
    assert (vdir / "dashboard.html").is_file() and (vdir / "manifest.json").is_file()
    assert "Guardado v1" in panel.status_lbl.text()

    panel._last_save = None
    panel.save_report()
    assert panel.loading is True
    qapp.processEvents()
    _wait(qapp, lambda: not panel.loading and panel._last_save is not None, timeout=25.0, what="segundo guardado")
    second = panel._last_save
    assert second["saved"] is False and second["deduplicated"] is True
    assert second["version"] == "v1"
    assert sorted(p.name for p in (ep / "auditoria" / "beats_es").iterdir()) == [first["version_label"]]
    ed.close()
    qapp.processEvents()
