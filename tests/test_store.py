from pathlib import Path

import pytest

from system_app.db import Store


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "data")


def test_comment_lifecycle(store):
    c = store.add_comment("ep01", "content", "asset", "a1", "Clip · Demo", "Revisar crédito", kind="correccion")
    assert c["status"] == "abierto" and c["body"] == "Revisar crédito"
    store.update_comment(c["id"], status="resuelto", body="Crédito corregido")
    got = store.get_comment(c["id"])
    assert got["status"] == "resuelto" and got["body"] == "Crédito corregido"
    store.delete_comment(c["id"])
    assert store.get_comment(c["id"]) is None


def test_annotations_region_roundtrip(store):
    region = {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}
    a = store.add_annotation("ep01", 12.5, "Rótulo demasiado alto", kind="visual", region=region)
    assert a["region"] == region and a["t"] == 12.5
    store.update_annotation(a["id"], status="resuelto", region=None)
    got = store.list_annotations("ep01")[0]
    assert got["status"] == "resuelto" and got["region"] is None


def test_social_comments_and_replies(store):
    c = store.add_social_comment("ep01", "Ana", "¿Cómo lo hicieron?", kind="pregunta", platform="YouTube")
    assert c["status"] == "pendiente"
    store.update_social_comment(c["id"], reply_body="¡Gracias!", status="respondido", replied_at="2026-12-23T10:00:00")
    got = store.list_social_comments("ep01")[0]
    assert got["reply_body"] == "¡Gracias!" and got["status"] == "respondido"
    assert got["replied_at"] == "2026-12-23T10:00:00"


def test_reports_accounts_memories(store):
    rep = store.save_report({"project_id": "ep01", "title": "Informe", "kind": "informe_ia", "summary": "ok", "body": "# Hola"})
    assert rep["id"] and store.list_reports("ep01")[0]["title"] == "Informe"
    store.save_report({**rep, "title": "Informe v2"})
    assert store.get_report(rep["id"])["title"] == "Informe v2"
    store.delete_report(rep["id"])
    assert store.list_reports("ep01") == []

    acc = store.save_account({"platform": "YouTube", "display_name": "MERIDIANO", "handle": "@demo"})
    assert store.list_accounts()[0]["id"] == acc["id"]
    store.save_account({**acc, "followers": "100"})
    assert store.list_accounts()[0]["followers"] == "100"

    mem = store.save_memory({"title": "Recordar", "category": "Guion", "body": "Cerrar con pregunta", "pinned": 1})
    assert store.list_memories()[0]["pinned"] == 1
    store.delete_memory(mem["id"])
    assert store.list_memories() == []


def test_asset_overrides_survive_resync_and_project_counts(store):
    store.upsert_project({"id": "ep09", "slug": "09_Demo", "title": "Demo"})
    base = {"id": "ep09:clip:a.mp4", "project_id": "ep09", "kind": "clip", "rel_path": "Videos/09/a.mp4", "title": "Original"}
    store.replace_assets("ep09", "clip", [base])
    store.set_asset_overrides(base["id"], {"title": "Editado a mano", "creator": "Director"})
    # re-sync con nuevo título base: el override debe sobrevivir
    store.replace_assets("ep09", "clip", [{**base, "title": "Releído del disco"}])
    got = store.get_asset(base["id"])
    assert got["title"] == "Editado a mano" and got["creator"] == "Director"
    assert got["_overrides"]["title"] == "Editado a mano"
    # proyecto con counts
    proj = store.get_project("ep09")
    assert proj["counts"] == {"clip": 1}
    # al desaparecer el archivo, se limpia el asset
    store.replace_assets("ep09", "clip", [])
    assert store.get_assets("ep09", "clip") == []


def test_versions_table(store):
    store.record_version("ep01", "a/b.md", "abc123", "v1", 10, "sha1")
    store.record_version("ep01", "a/b.md", "def456", "v2", 12, "sha2")
    store.record_version("ep01", "a/c.md", "ghi789", "otro", 5, "sha3")
    rows = store.list_versions("a/b.md")
    assert len(rows) == 2 and rows[0]["commit_hash"] == "def456"
    distinct = {d["rel_path"]: d for d in store.distinct_versioned("ep01")}
    assert distinct["a/b.md"]["n"] == 2 and distinct["a/b.md"]["last_commit"] == "def456"

def test_apply_sync_preserves_overrides_and_prunes(store):
    store.upsert_project({"id": "ep01", "slug": "01_A", "title": "A"})
    store.upsert_project({"id": "ep02", "slug": "02_B", "title": "B"})
    a1 = {"id": "ep01:clip:a", "project_id": "ep01", "kind": "clip", "rel_path": "Videos/01/a.mp4", "title": "A clip"}
    b1 = {"id": "ep02:clip:b", "project_id": "ep02", "kind": "clip", "rel_path": "Videos/02/b.mp4", "title": "B clip"}
    store.replace_assets("ep01", "clip", [a1])
    store.replace_assets("ep02", "clip", [b1])
    store.set_asset_overrides(a1["id"], {"title": "A editado"})
    c1 = {"id": "ep03:voice:c", "project_id": "ep03", "kind": "voice", "rel_path": "voz/c.wav", "title": "C voz"}
    store.apply_sync(
        [{"id": "ep01", "slug": "01_A", "title": "A v2"}, {"id": "ep03", "slug": "03_C", "title": "C"}],
        {("ep01", "clip"): [{**a1, "title": "A clip reindexado"}], ("ep03", "voice"): [c1]},
        ["ep01", "ep03"],
    )
    assert [p["id"] for p in store.get_projects()] == ["ep01", "ep03"]
    got = store.get_asset(a1["id"])
    assert got["title"] == "A editado" and got["_overrides"]["title"] == "A editado"
    assert store.get_asset(b1["id"]) is None and store.get_assets("ep02") == []
    assert store.get_asset(c1["id"])["title"] == "C voz"
    project = store.get_project("ep01")
    assert project["title"] == "A v2" and project["counts"] == {"clip": 1}
    store.apply_sync([], {}, [])
    assert store.get_projects() == [] and store.get_asset(c1["id"]) is None
