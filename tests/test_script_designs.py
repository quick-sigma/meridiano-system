"""Pruebas de diseños visuales de guion: anclaje, persistencia, adjuntos, bandeja y editor."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from system_app.db import Store
from system_app.ingest import sync_channel
from system_app.script_designs import (
    anchor_quote, excerpt_for_export, line_numbers_for_range, media_kind,
    reanchor_changes, safe_filename,
)
from system_app.service import service_bootstrap


def make_channel(base: Path) -> Path:
    canal = base / "Canal"
    (canal / "Brand").mkdir(parents=True)
    (canal / "memory").mkdir(parents=True)
    (canal / "Brand" / "README.md").write_text("# Brand demo\n", encoding="utf-8")
    ep = canal / "Documentales" / "01_Demo"
    (ep / "audio" / "voz").mkdir(parents=True)
    (ep / "proyecto.json").write_text(json.dumps({
        "episode": "EP01", "title": "Demo", "subtitle": "Sub",
        "question": "¿Cómo funciona la demo?", "status": "En producción",
        "description": "Documental de prueba.",
    }, ensure_ascii=False), encoding="utf-8")
    (ep / "GUION_ES.md").write_text(
        "# Guion demo\n\nPrimer párrafo con una idea.\n\n"
        "Un chip de calidad exige silicio puro.\n\n"
        "Cierre con una pregunta abierta.\n",
        encoding="utf-8",
    )
    (canal / "memory" / "preferencias_contenido.md").write_text("# Preferencias\n\nTono sereno.\n", encoding="utf-8")
    return canal


@pytest.fixture()
def env(tmp_path):
    canal = make_channel(tmp_path)
    data = tmp_path / "datos"
    store = Store(data)
    sync_channel(store, canal, data)
    svc = service_bootstrap(store, canal, data, False)
    return svc, store, canal


def test_anchor_quote_exact_fuzzy_and_line_numbers():
    text = "Línea uno\n\nEl chip exige silicio puro.\n\nOtra cosa."
    s0, e0, ok = anchor_quote(text, "silicio puro")
    assert ok and text[s0:e0] == "silicio puro"
    assert line_numbers_for_range(text, s0, e0) == (3, 3)
    # espacios/saltos diferentes
    s, e, ok = anchor_quote(text, "El   chip   exige\n silicio   puro")
    assert ok and text[s:e].split() == "El chip exige silicio puro".split()
    # repetida: elige la más cercana al offset anterior
    text2 = "alpha beta alpha"
    s, e, ok = anchor_quote(text2, "alpha", start_offset=6)
    assert ok and s == 11
    # no encontrada
    s, e, ok = anchor_quote("abcdef", "zzz", start_offset=2)
    assert not ok and s == 2
    # reanclaje: insertar texto delante desplaza offsets
    designs = [{"id": "sd_1", "quote": "silicio puro", "start_offset": s0, "end_offset": e0,
                "line_start": 3, "line_end": 3, "anchor_ok": True}]
    new_text = "CABECERA NUEVA\n\n" + text
    changes = reanchor_changes(designs, new_text)
    assert len(changes) == 1 and changes[0]["start_offset"] == s0 + len("CABECERA NUEVA\n\n")
    assert changes[0]["line_start"] == 5


def test_media_helpers():
    assert media_kind("foto.PNG") == "imagen"
    assert media_kind("clip.mp4") == "video"
    assert media_kind("doc.pdf") == "otro"
    assert safe_filename("../extraño video (1).MP4") == "extrano_video_1.mp4" or safe_filename("clip (1).mp4") == "clip_1.mp4"
    assert excerpt_for_export("a  b\n c") == "a b c"


def test_design_crud_attachments_reanchor_and_inbox(env, tmp_path):
    svc, store, canal = env
    script = "Documentales/01_Demo/GUION_ES.md"
    text = (canal / script).read_text(encoding="utf-8")
    quote = "Un chip de calidad exige silicio puro."
    start = text.index(quote)
    d = svc.add_script_design("ep01", script, quote=quote, start_offset=start,
                              end_offset=start + len(quote), title="Chip de silicio",
                              description="Macro del dado de silicio con reflejo iridiscente.", kind="imagen")
    assert d["id"].startswith("sd_") and d["line_start"] == 5 and d["anchor_ok"] is True

    # adjuntar imagen y video
    img = tmp_path / "referencia chip.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 40)
    vid = tmp_path / "plano.mp4"
    vid.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 40)
    att_img = svc.attach_design_media(d["id"], img)
    att_vid = svc.attach_design_media(d["id"], vid)
    assert att_img["kind"] == "imagen" and att_vid["kind"] == "video"
    assert (canal / att_img["rel_path"]).is_file() and att_img["rel_path"].startswith("Documentales/01_Demo/diseno_visual/")
    assert (canal / att_vid["rel_path"]).is_file()
    assert att_img["versioned"] is True
    d2 = store.get_script_design(d["id"])
    assert len(d2["attachments"]) == 2

    # actualizar descripción / estado
    upd = svc.update_script_design(d["id"], title="Dado de silicio", description="Nuevo texto visual", kind="video")
    assert upd["title"] == "Dado de silicio" and upd["description"] == "Nuevo texto visual" and upd["kind"] == "video"
    with pytest.raises(ValueError):
        svc.update_script_design(d["id"], kind="inventado")

    # bandeja de OpenCode contiene el diseño con fragmento y adjuntos
    svc.export_inbox()
    md = (svc.exports_dir / "opencode_inbox.md").read_text(encoding="utf-8")
    assert "Diseños visuales del guion abiertos (1)" in md
    assert "Dado de silicio" in md and quote in md and "Nuevo texto visual" in md
    assert att_img["rel_path"] in md and att_vid["rel_path"] in md
    payload = json.loads((svc.exports_dir / "opencode_inbox.json").read_text(encoding="utf-8"))
    assert payload["disenos_guion_abiertos"][0]["id"] == d["id"]
    assert len(payload["disenos_guion_abiertos"][0]["attachments"]) == 2
    assert payload["disenos_guion_abiertos"][0]["attachments"][0]["abs_path"].endswith(".png")

    # guardar guion con texto insertado antes reancla el diseño
    new_text = "PREFACIO NUEVO\n\n" + text
    res = svc.save_text_file(script, new_text, "ep01", "Prueba reanclaje")
    assert res["designs_reanchored"] == 1
    d3 = store.get_script_design(d["id"])
    assert d3["start_offset"] == start + len("PREFACIO NUEVO\n\n")
    assert d3["anchor_ok"] is True

    # resolver, reabrir y eliminar
    done = svc.resolve_script_design(d["id"], note="Aplicado en edición")
    assert done["status"] == "implementado"
    svc.export_inbox()
    md2 = (svc.exports_dir / "opencode_inbox.md").read_text(encoding="utf-8")
    assert "Sin diseños visuales abiertos." in md2
    reopened = svc.reopen_script_design(d["id"])
    assert reopened["status"] == "abierto"
    # quitar un adjunto
    assert svc.remove_design_attachment(d["id"], att_vid["id"]) is True
    assert not (canal / att_vid["rel_path"]).exists()
    assert len(store.get_script_design(d["id"])["attachments"]) == 1
    # eliminar diseño y archivo restante
    assert svc.delete_script_design(d["id"]) is True
    assert store.get_script_design(d["id"]) is None
    assert not (canal / att_img["rel_path"]).exists()
    snap = store.export_snapshot()
    assert "script_designs" in snap


def test_store_script_designs_roundtrip(tmp_path):
    store = Store(tmp_path / "data")
    d = store.add_script_design("ep01", "Documentales/01/GUION.md", "hola", 0, 4,
                                line_start=1, line_end=1, title="T", description="D", kind="visual",
                                attachments=[{"id": "ad_1", "name": "a.png", "rel_path": "x/a.png", "kind": "imagen"}])
    got = store.get_script_design(d["id"])
    assert got["attachments"][0]["name"] == "a.png" and got["anchor_ok"] is True
    store.update_script_design(d["id"], status="implementado", quote="hola mundo", anchor_ok=False)
    got2 = store.get_script_design(d["id"])
    assert got2["status"] == "implementado" and got2["anchor_ok"] is False and got2["quote"] == "hola mundo"
    assert len(store.list_script_designs("ep01", status="implementado")) == 1
    assert store.list_script_designs("ep01", status="abierto") == []
    store.delete_script_design(d["id"])
    assert store.get_script_design(d["id"]) is None


# ------------------------------------------------------------------ UI (offscreen)
@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


def test_guion_editor_split_flow(qapp, env, tmp_path):
    svc, store, canal = env
    from PyQt6.QtGui import QTextCursor
    from system_app.ui.script_editor import GuionEditor

    script = "Documentales/01_Demo/GUION_ES.md"
    ed = GuionEditor(svc, canal, script, project_id="ep01")
    ed.resize(1200, 820)
    ed.show()
    qapp.processEvents()
    assert not ed._editing and ed.edit_host.isHidden()
    ed._toggle_edit()
    qapp.processEvents()
    assert ed._editing

    # seleccionar el fragmento y crear diseño desde la selección
    text = ed.editor.toPlainText()
    quote = "Un chip de calidad exige silicio puro."
    s = text.index(quote)
    cur = QTextCursor(ed.editor.document())
    cur.setPosition(s)
    cur.setPosition(s + len(quote), QTextCursor.MoveMode.KeepAnchor)
    ed.editor.setTextCursor(cur)
    qapp.processEvents()
    sel = ed._get_selection()
    assert sel and sel[0] == quote

    before = len(ed.design_panel.designs)
    d = ed.design_panel.create_from_selection()
    qapp.processEvents()
    assert d is not None and len(ed.design_panel.designs) == before + 1
    assert ed.design_panel.current_design_id == d["id"]
    assert store.get_script_design(d["id"])["quote"] == quote

    # editar título/descripción y adjuntar imagen desde el detalle
    detail = ed.design_panel.detail
    detail.title_edit.setText("Dado de silicio")
    detail.desc_edit.setPlainText("Macro con reflejo iridiscente y rótulo.")
    assert detail.is_dirty()
    assert detail.commit(silent=False) is True
    saved = store.get_script_design(d["id"])
    assert saved["title"] == "Dado de silicio" and saved["description"].startswith("Macro")
    img = tmp_path / "ref.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 30)
    assert detail.attach_files([str(img)]) == 1
    qapp.processEvents()
    saved = store.get_script_design(d["id"])
    assert len(saved["attachments"]) == 1 and saved["attachments"][0]["kind"] == "imagen"
    assert (canal / saved["attachments"][0]["rel_path"]).is_file()

    # guardar guion: sale de edición y conserva el diseño reanclado
    ed._save()
    qapp.processEvents()
    assert not ed._editing
    assert len(store.list_script_designs("ep01", script)) == 1
    assert ed.design_panel.designs[0]["title"] == "Dado de silicio"

    # crear un diseño sobre texto aún no guardado (solo en el editor)
    ed._toggle_edit()
    qapp.processEvents()
    new_quote = "Frase nueva escrita solo en el editor."
    ed.editor.appendPlainText("\n\n" + new_quote)
    qapp.processEvents()
    text2 = ed.editor.toPlainText()
    pos2 = text2.index(new_quote)
    cur = QTextCursor(ed.editor.document())
    cur.setPosition(pos2)
    cur.setPosition(pos2 + len(new_quote), QTextCursor.MoveMode.KeepAnchor)
    ed.editor.setTextCursor(cur)
    d2 = ed.design_panel.create_from_selection()
    saved2 = store.get_script_design(d2["id"])
    assert saved2["anchor_ok"] is True
    assert saved2["line_start"] == text2.count("\n", 0, pos2) + 1
    ed._save()
    qapp.processEvents()
    assert store.get_script_design(d2["id"])["anchor_ok"] is True
    assert len(store.list_script_designs("ep01", script)) == 2
    ed.close()
    ed.deleteLater()
    qapp.processEvents()
