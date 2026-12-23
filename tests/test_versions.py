from pathlib import Path

import pytest

from system_app.db import Store
from system_app.service import SystemService


@pytest.fixture()
def env(tmp_path):
    root = tmp_path / "Canal"
    root.mkdir()
    data = tmp_path / "data"
    store = Store(data)
    svc = SystemService(store, root, data, False)
    return root, data, store, svc


def test_snapshot_versions_and_reversible_restore(env):
    root, data, store, svc = env
    target = root / "Documentales" / "01_Demo" / "GUION.md"
    target.parent.mkdir(parents=True)
    target.write_text("versión 1", encoding="utf-8")

    v1 = svc.snapshot_asset("Documentales/01_Demo/GUION.md", "Primera versión", "ep01")
    assert not v1.get("unchanged") and len(v1["commit"]) == 40
    target.write_text("versión 2", encoding="utf-8")
    v2 = svc.snapshot_asset("Documentales/01_Demo/GUION.md", "Segunda versión", "ep01")
    assert v2["commit"] != v1["commit"]
    # snapshot sin cambios no duplica
    again = svc.snapshot_asset("Documentales/01_Demo/GUION.md", "Sin cambios", "ep01")
    assert again.get("unchanged") is True
    assert len(svc.versions("Documentales/01_Demo/GUION.md")) == 2

    # restaurar v1: queda registrado como nueva versión de trabajo
    res = svc.restore_version("Documentales/01_Demo/GUION.md", v1["commit"], "ep01")
    assert target.read_text(encoding="utf-8") == "versión 1"
    assert res["commit"] != v1["commit"]
    rows = svc.versions("Documentales/01_Demo/GUION.md")
    assert len(rows) == 3
    # y se puede volver a v2 (la restauración es reversible)
    svc.restore_version("Documentales/01_Demo/GUION.md", v2["commit"], "ep01")
    assert target.read_text(encoding="utf-8") == "versión 2"


def test_restore_backs_up_uncommitted_changes(env):
    root, data, store, svc = env
    target = root / "notas.md"
    target.write_text("publicado", encoding="utf-8")
    v1 = svc.snapshot_asset("notas.md", "v1")
    target.write_text("cambio sin versionar", encoding="utf-8")
    svc.restore_version("notas.md", v1["commit"])
    assert target.read_text(encoding="utf-8") == "publicado"
    messages = [r["message"] for r in svc.versions("notas.md")]
    assert any("Auto: estado previo a restaurar" in m for m in messages)


def test_save_text_file_auto_versions_previous_content(env):
    root, data, store, svc = env
    doc = root / "Brand" / "TRATADO.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("Tratado original", encoding="utf-8")
    out = svc.save_text_file("Brand/TRATADO.md", "Tratado editado", None, "Edición manual")
    assert out["saved"] and out["previous_snapshot"] is not None
    assert doc.read_text(encoding="utf-8") == "Tratado editado"
    rows = svc.versions("Brand/TRATADO.md")
    assert len(rows) == 1 and "Auto: antes de editar" in rows[0]["message"]
    # restaurar la versión previa devuelve el contenido original
    svc.restore_version("Brand/TRATADO.md", out["previous_snapshot"]["commit"])
    assert doc.read_text(encoding="utf-8") == "Tratado original"


def test_reject_paths_outside_channel(env, tmp_path):
    root, data, store, svc = env
    outside = tmp_path / "fuera.txt"
    outside.write_text("no", encoding="utf-8")
    with pytest.raises(Exception):
        svc.snapshot_asset(str(outside), "no permitido")


def test_attach_pdf_copies_and_records_override(env):
    root, data, store, svc = env
    ep = root / "Documentales" / "02_Demo"
    ep.mkdir(parents=True)
    store.upsert_project({"id": "ep02", "slug": "02_Demo", "title": "Demo", "dir_rel": "Documentales/02_Demo"})
    asset = {"id": "ep02:paper:F01:1", "project_id": "ep02", "kind": "paper", "rel_path": "Documentales/02_Demo/FUENTES.md", "title": "Fuente"}
    store.replace_assets("ep02", "paper", [asset])
    src = data / "externo.pdf"
    src.write_bytes(b"%PDF-1.4 demo")
    rel = svc.attach_pdf(store.get_asset(asset["id"]), src)
    assert rel == "Documentales/02_Demo/fuentes_pdf/externo.pdf"
    assert (root / rel).is_file()
    got = store.get_asset(asset["id"])
    assert got["pdf_rel"] == rel and got["has_pdf"] is True
    assert len(svc.versions(rel)) == 1