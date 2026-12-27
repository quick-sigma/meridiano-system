"""Pruebas end-to-end de la capa MCP (stdio) sobre un canal mínimo temporal."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def make_channel(base: Path) -> Path:
    canal = base / "Canal"
    (canal / "Brand").mkdir(parents=True)
    (canal / "memory").mkdir(parents=True)
    (canal / "Brand" / "README.md").write_text("# Brand demo\n", encoding="utf-8")
    ep = canal / "Documentales" / "01_Demo"
    (ep / "audio" / "voz").mkdir(parents=True)
    (ep / "proyecto.json").write_text(json.dumps({
        "episode": "EP01", "title": "Demo", "subtitle": "Sub",
        "question": "¿Cómo funciona la demo?", "status": "Publicado",
        "description": "Documental de prueba.",
    }, ensure_ascii=False), encoding="utf-8")
    (ep / "GUION_ES.md").write_text("# Guion demo\n\nHola mundo en markdown.\n", encoding="utf-8")
    (ep / "FUENTES.md").write_text(
        "# FUENTES\n\n## 1. Tabla\n\n| # | Fuente | URL | Datos que sostiene | Nivel |\n|---|---|---|---|---|\n"
        "| F01 | Fuente de prueba | https://example.org/f | Sostiene un dato | A |\n", encoding="utf-8")
    (canal / "memory" / "preferencias_contenido.md").write_text("# Preferencias\n\nTono sereno.\n", encoding="utf-8")
    return canal


def _data(result) -> dict:
    assert not result.isError, result.content[0].text if result.content else "tool error"
    return json.loads(result.content[0].text)


async def _run_flow(canal: Path, data: Path, monkeypatch) -> None:
    env = dict(os.environ)
    env["MERIDIANO_CANAL"] = str(canal)
    env["MERIDIANO_DATA_DIR"] = str(data)
    env.pop("MERIDIANO_DEMO", None)
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            assert init.serverInfo.name == "meridiano-system"
            tools = {t.name for t in (await session.list_tools()).tools}
            for name in ("overview", "inbox", "list_assets", "snapshot_asset", "restore_version",
                         "add_comment", "resolve_comment", "add_annotation", "reply_social_comment",
                         "save_memory", "update_identity", "write_document", "read_document",
                         "list_script_designs", "add_script_design", "resolve_script_design",
                         "attach_script_design_media", "list_campaigns", "get_scorecard",
                         "rebuild_scorecard", "save_scorecard", "export_scorecard"):
                assert name in tools, name
            assert len(tools) >= 54

            # contexto y proyectos
            ov = _data(await session.call_tool("overview", {}))
            assert ov["modo"] == "canal real"
            assert [p["id"] for p in ov["proyectos"]] == ["ep01"]
            assert ov["pendientes"]["comentarios_abiertos"] == 0
            projs = _data(await session.call_tool("list_projects", {}))
            assert projs["total"] == 1 and projs["projects"][0]["title"] == "Demo"
            proj = _data(await session.call_tool("get_project", {"project_id": "ep01"}))
            assert proj["question"] == "¿Cómo funciona la demo?"
            assert proj["marketing_docs"] == []

            # activos, búsqueda y metadatos manuales
            papers = _data(await session.call_tool("list_assets", {"project_id": "ep01", "kind": "paper"}))
            assert papers["total"] == 1
            aid = papers["assets"][0]["id"]
            assert papers["assets"][0]["level"] == "A"
            full = _data(await session.call_tool("get_asset", {"asset_id": aid}))
            assert full["title"] == "Fuente de prueba"
            found = _data(await session.call_tool("search", {"query": "prueba"}))
            assert any(h["kind"] == "asset" and h["id"] == aid for h in found["results"])
            _data(await session.call_tool("update_asset_metadata", {"asset_id": aid, "overrides": {"notes": "Nota MCP", "annotation": "Anotación editada"}}))
            full2 = _data(await session.call_tool("get_asset", {"asset_id": aid}))
            assert full2["notes"] == "Nota MCP" and full2["annotation"] == "Anotación editada"
            bad = await session.call_tool("update_asset_metadata", {"asset_id": aid, "overrides": {"rel_path": "x"}})
            assert bad.isError
            _data(await session.call_tool("update_asset_metadata", {"asset_id": aid, "reset": True}))
            assert _data(await session.call_tool("get_asset", {"asset_id": aid}))["annotation"] == "Sostiene un dato"
            upd = _data(await session.call_tool("update_project", {"project_id": "ep01", "overrides": {"status": "Programado"}}))
            assert upd["project"]["status"] == "Programado"

            # documentos: lectura, escritura con auto-versionado y restauración reversible
            script = "Documentales/01_Demo/GUION_ES.md"
            doc = _data(await session.call_tool("read_document", {"path": script}))
            assert "Hola mundo" in doc["content"] and doc["next_offset"] is None
            wr = _data(await session.call_tool("write_document", {"path": script, "content": "# Guion demo\n\nEditado por MCP.\n", "message": "Edición MCP"}))
            assert wr["saved"] and wr["previous_snapshot"]["commit"]
            assert "Editado por MCP" in (canal / script).read_text(encoding="utf-8")
            vers = _data(await session.call_tool("list_versions", {"path": script}))
            assert len(vers["versions"]) == 1
            prev_commit = vers["versions"][0]["commit_hash"]
            restored = _data(await session.call_tool("restore_version", {"path": script, "commit": prev_commit}))
            assert restored["restored"]
            assert "Hola mundo" in (canal / script).read_text(encoding="utf-8")
            vers2 = _data(await session.call_tool("list_versions", {"path": script}))
            assert len(vers2["versions"]) == 3  # original + backup automático + restauración
            assert any("Restauración" in v["message"] for v in vers2["versions"])
            snap = _data(await session.call_tool("snapshot_asset", {"path": script, "message": "Snapshot manual MCP"}))
            assert snap["snapshot"]["unchanged"] is True  # ya coincide con la versión de trabajo
            vassets = _data(await session.call_tool("versioned_assets", {}))
            assert any(v["rel_path"] == script for v in vassets["assets"])
            unsupported = await session.call_tool("read_document", {"path": "Brand"})
            assert unsupported.isError

            # comentarios + bandeja
            c = _data(await session.call_tool("add_comment", {
                "project_id": "ep01", "section": "content", "target_type": "script",
                "target_id": script, "target_label": "Guión · ES", "body": "Revisar el cierre", "kind": "correccion"}))
            cid = c["comment"]["id"]
            ib = _data(await session.call_tool("inbox", {}))
            assert any(x["id"] == cid for x in ib["comentarios"]) and ib["counts"]["comentarios"] == 1
            md = (await session.call_tool("inbox", {"format": "markdown"})).content[0].text
            assert "Revisar el cierre" in md and "# Bandeja de OpenCode" in md
            _data(await session.call_tool("resolve_comment", {"comment_id": cid, "note": "Aplicado"}))
            ib2 = _data(await session.call_tool("inbox", {}))
            assert ib2["counts"]["comentarios"] == 0
            ib3 = _data(await session.call_tool("inbox", {"include_resolved": True}))
            assert ib3["comentarios"][0]["status"] == "resuelto"
            _data(await session.call_tool("reopen_comment", {"comment_id": cid}))
            assert _data(await session.call_tool("inbox", {}))["counts"]["comentarios"] == 1
            refused = await session.call_tool("delete_comment", {"comment_id": cid})
            assert refused.isError
            _data(await session.call_tool("delete_comment", {"comment_id": cid, "confirm": True}))

            # anotaciones de previsualización
            an = _data(await session.call_tool("add_annotation", {
                "project_id": "ep01", "t": 12.5, "body": "Rótulo muy alto", "kind": "visual",
                "region": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.15}}))
            anid = an["annotation"]["id"]
            dropped = await session.call_tool("add_annotation", {"project_id": "ep01", "t": 1, "body": "x", "region": {"x": 2, "y": 0, "w": 0.1, "h": 0.1}})
            assert dropped.isError
            anns = _data(await session.call_tool("list_annotations", {"project_id": "ep01"}))
            assert anns["total"] == 1 and anns["annotations"][0]["region"]["w"] == 0.3
            _data(await session.call_tool("resolve_annotation", {"annotation_id": anid}))
            assert _data(await session.call_tool("list_annotations", {"project_id": "ep01"}))["total"] == 0
            assert _data(await session.call_tool("list_annotations", {"project_id": "ep01", "include_resolved": True}))["total"] == 1
            _data(await session.call_tool("reopen_annotation", {"annotation_id": anid}))
            assert _data(await session.call_tool("list_annotations", {"project_id": "ep01"}))["total"] == 1

            # diseños visuales de guion (anclados a fragmento + adjunto)
            sd = _data(await session.call_tool("add_script_design", {
                "project_id": "ep01", "script_rel": script, "quote": "Hola mundo",
                "title": "Apertura", "description": "Plano macro con rótulo", "kind": "visual"}))
            sdid = sd["design"]["id"]
            assert sd["design"]["line_start"] == 3 and sd["design"]["anchor_ok"] is True
            sd_img = canal / "referencia.png"
            sd_img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 24)
            at = _data(await session.call_tool("attach_script_design_media", {"design_id": sdid, "media_path": str(sd_img)}))
            assert at["attachment"]["kind"] == "imagen" and at["design"]["attachments"][0]["exists"] is True
            listed = _data(await session.call_tool("list_script_designs", {"project_id": "ep01"}))
            assert listed["total"] == 1 and listed["designs"][0]["title"] == "Apertura"
            ib_d = _data(await session.call_tool("inbox", {}))
            assert ib_d["counts"]["disenos_guion"] == 1 and ib_d["disenos_guion"][0]["id"] == sdid
            md_d = (await session.call_tool("inbox", {"format": "markdown"})).content[0].text
            assert "Diseños visuales del guion abiertos (1)" in md_d and "Hola mundo" in md_d
            found_d = _data(await session.call_tool("search", {"query": "rótulo", "kinds": ["script_design"]}))
            assert found_d["total_matches"] >= 1
            upd = _data(await session.call_tool("update_script_design", {"design_id": sdid, "description": "Plano corregido"}))
            assert upd["design"]["description"] == "Plano corregido"
            _data(await session.call_tool("resolve_script_design", {"design_id": sdid, "note": "Hecho"}))
            assert _data(await session.call_tool("inbox", {}))["counts"]["disenos_guion"] == 0
            assert _data(await session.call_tool("list_script_designs", {"project_id": "ep01"}))["total"] == 0
            assert _data(await session.call_tool("list_script_designs", {"project_id": "ep01", "include_done": True}))["total"] == 1
            _data(await session.call_tool("reopen_script_design", {"design_id": sdid}))
            assert _data(await session.call_tool("get_script_design", {"design_id": sdid}))["status"] == "abierto"
            refused_d = await session.call_tool("delete_script_design", {"design_id": sdid})
            assert refused_d.isError
            _data(await session.call_tool("delete_script_design", {"design_id": sdid, "confirm": True}))
            assert _data(await session.call_tool("list_script_designs", {"project_id": "ep01", "include_done": True}))["total"] == 0

            # comentarios de redes y respuestas
            sc = _data(await session.call_tool("add_social_comment", {
                "project_id": "ep01", "author": "Ana", "body": "¿Cómo lo hicieron?", "kind": "pregunta", "platform": "YouTube"}))
            scid = sc["comment"]["id"]
            rep = _data(await session.call_tool("reply_social_comment", {"comment_id": scid, "reply_body": "¡Gracias, Ana! Con mucho cuidado.", "mark_as": "respondido"}))
            assert rep["comment"]["status"] == "respondido" and rep["comment"]["reply_body"].startswith("¡Gracias")
            assert _data(await session.call_tool("list_social_comments", {"project_id": "ep01", "status": "pendiente"}))["total"] == 0

            # informes, cuentas, memorias e identidad
            rp = _data(await session.call_tool("save_report", {
                "project_id": "ep01", "title": "Informe MCP", "kind": "informe_ia", "summary": "Resumen", "body": "# Cuerpo"}))
            rid = rp["report"]["id"]
            assert _data(await session.call_tool("list_reports", {"project_id": "ep01"}))["total"] == 1
            assert _data(await session.call_tool("get_report", {"report_id": rid}))["body"] == "# Cuerpo"
            _data(await session.call_tool("save_report", {"project_id": "ep01", "report_id": rid, "title": "Informe MCP v2", "body": "# Nuevo"}))
            assert _data(await session.call_tool("get_report", {"report_id": rid}))["title"] == "Informe MCP v2"
            _data(await session.call_tool("delete_report", {"report_id": rid, "confirm": True}))

            acc = _data(await session.call_tool("save_account", {"platform": "YouTube", "display_name": "Demo", "handle": "@demo"}))
            assert any(a["id"] == acc["account"]["id"] for a in _data(await session.call_tool("list_accounts", {}))["accounts"])
            _data(await session.call_tool("delete_account", {"account_id": acc["account"]["id"], "confirm": True}))

            mem = _data(await session.call_tool("save_memory", {"title": "Recuerdo MCP", "body": "Cerrar con pregunta", "category": "Guion", "pinned": True}))
            mid = mem["memory"]["id"]
            assert _data(await session.call_tool("list_memories", {"query": "MCP"}))["total"] == 1
            _data(await session.call_tool("delete_memory", {"memory_id": mid, "confirm": True}))
            ident = _data(await session.call_tool("update_identity", {"patch": {"tagline": "Lema MCP"}}))
            assert ident["identity"]["tagline"] == "Lema MCP" and _data(await session.call_tool("get_identity", {}))["name"] == "MERIDIANO"
            mascot = _data(await session.call_tool("update_mascot", {"patch": {"species": "Búho MCP"}}))
            assert mascot["mascot"]["species"] == "Búho MCP" and _data(await session.call_tool("get_mascot", {}))["name"] == "Pedernal"

            # scorecard de campaña de marketing (creado en disco a mitad del flujo)
            camp = canal / "Marketing" / "CAMPANA_EP01_DEMO"
            (camp / "resultados").mkdir(parents=True, exist_ok=True)
            (camp / "CAMPANA.md").write_text(
                "# Campaña EP01 — «Demo» (MERIDIANO)\n\n**Estado:** ACTIVA · **Inicio:** 23-dic-2026 10:00 (America/Santiago) · **Presupuesto:** 0 USD\n\n"
                "## Objetivo (7 días)\nLlevar EP01 de **18 vistas** a **≥150 vistas en 7 días**, CTR ≥3.5 %, retención ≥15 %, "
                "+17 suscriptores, ≥1,500 vistas acumuladas en Shorts y +30 seguidores nuevos en TikTok.\n", encoding="utf-8")
            (camp / "baseline_2026-12-23.json").write_text(json.dumps({
                "capturado_en": "2026-12-23T10:00:00-03:00", "youtube_canal": {"suscriptores": 42},
                "youtube_ep01": {"vistas": 18, "impresiones": 320, "ctr_pct": 2.5, "duracion_media": "12:05 (21%)"},
                "tiktok": {"seguidores": 210}}, ensure_ascii=False), encoding="utf-8")
            (camp / "resultados" / "checkpoint_24h.json").write_text(json.dumps({
                "checkpoint": "24h", "capturado_en": "2026-12-24T10:00:00-03:00",
                "youtube_canal": {"suscriptores": 47},
                "youtube_ep01": {"vistas": 34, "impresiones": 500, "ctr_pct": 3.2, "duracion_media": "11:20 (24%)"},
                "tiktok": {"seguidores": 228}}, ensure_ascii=False), encoding="utf-8")
            camps = _data(await session.call_tool("list_campaigns", {}))
            assert camps["total"] == 1 and camps["campaigns"][0]["project_id"] == "ep01"
            sc = _data(await session.call_tool("get_scorecard", {"project_id": "ep01"}))
            assert sc["schema"] == "meridiano.scorecard/1"
            assert sc["score"]["value"] is not None and len(sc["goals"]) == 6
            goals = {g["id"]: g for g in sc["goals"]}
            assert goals["vistas_video"]["target"] == 150 and goals["shorts_vistas"]["target"] == 1500
            assert goals["suscriptores"]["current"] == 5  # 47 - 42
            reb = _data(await session.call_tool("rebuild_scorecard", {"project_id": "ep01"}))
            assert reb["file"].endswith("scorecard.json") and reb["scorecard"]["schema"] == "meridiano.scorecard/1"
            saved = _data(await session.call_tool("save_scorecard", {
                "project_id": "ep01", "manual": {"resumen": "Resumen guardado por MCP", "goals": {"ctr": {"target": 4.0}}}}))
            assert saved["scorecard"]["verdict"]["resumen"] == "Resumen guardado por MCP"
            assert {g["id"]: g for g in saved["scorecard"]["goals"]}["ctr"]["target"] == 4.0
            exp_sc = _data(await session.call_tool("export_scorecard", {"project_id": "ep01", "format": "html"}))
            assert exp_sc["format"] == "html" and exp_sc["versioned"] is True
            assert Path(exp_sc["path"]).is_file() and "Marketing/INFORMES" in exp_sc["rel_path"]
            gp = _data(await session.call_tool("get_project", {"project_id": "ep01"}))
            assert gp["scorecard"]["score"]["value"] is not None and gp["campaign"]["project_id"] == "ep01"
            no_camp = await session.call_tool("get_scorecard", {"project_id": "ep99"})
            assert no_camp.isError

            # export completo y error de recurso inexistente
            exp = _data(await session.call_tool("export_state", {}))
            assert Path(exp["path"]).is_file()
            missing = await session.call_tool("get_project", {"project_id": "ep99"})
            assert missing.isError


def test_mcp_stdio_flow(tmp_path, monkeypatch):
    canal = make_channel(tmp_path)
    asyncio.run(_run_flow(canal, tmp_path / "datos", monkeypatch))