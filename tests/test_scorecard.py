"""Pruebas del Scorecard de marketing: parser, evaluación, persistencia y Git."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from system_app.db import Store
from system_app.marketing_scorecard import (
    SCHEMA, build_scorecard, collect_report_refs, normalize_snapshot, parse_goals_from_text,
    scorecard_to_json, validate_scorecard,
)
from system_app.service import SystemService

CAMPANA_MD = """# Campaña EP01 — «Demo» (MERIDIANO)

**Estado:** ACTIVA · **Inicio:** 23-dic-2026 10:00 (America/Santiago) · **Presupuesto:** 0 USD

## Objetivo (7 días)
Llevar EP01 de **18 vistas** a **≥150 vistas en 7 días**, CTR **≥3.5 %** (base 2.5 %), retención **≥15 %** (base 21 %), **+17 suscriptores** al canal (42→59), **≥1,500 vistas acumuladas en Shorts YouTube EP01** (base 640), **+30 seguidores nuevos en TikTok** (base 210) y **≥8 % de tráfico externo** en EP01, con **0 USD**.
"""

BASE = {
    "capturado_en": "2026-12-23T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 42},
    "youtube_ep01": {"id": "demo", "vistas": 18, "impresiones": 320, "ctr_pct": 2.5,
                     "duracion_media": "12:05 (21%)", "external_pct": 1.0,
                     "fuentes_pct": {"videos_sugeridos": 44, "exploracion": 30, "busqueda_youtube": 16, "otros": 10}},
    "youtube_shorts": {
        "S1aaaaaaaaa": {"titulo": "Short uno | MERIDIANO EP01 #Shorts", "vistas": 260, "likes": 9, "se_quedaron_pct": 68.0, "suscriptores": 0},
        "S2aaaaaaaaa": {"titulo": "Short dos | MERIDIANO EP01 #Shorts", "vistas": 140, "likes": 4, "se_quedaron_pct": 52.0, "suscriptores": 0},
        "total_vistas": 400, "total_likes": 13,
    },
    "tiktok": {"seguidores": 210, "total_vistas": 480, "total_likes": 64, "videos": [
        {"id": "tk1", "titulo": "TikTok uno", "vistas": 220, "likes": 31},
    ]},
}

C24 = {
    "checkpoint": "24h", "capturado_en": "2026-12-24T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 47},
    "youtube_ep01": {"id": "demo", "vistas": 34, "impresiones": 500, "ctr_pct": 3.2,
                     "duracion_media": "11:20 (24%)", "external_pct": 4.2,
                     "fuentes_pct": {"videos_sugeridos": 42, "exploracion": 36, "busqueda_youtube": 14, "otros": 8}},
    "youtube_shorts": {
        "S1aaaaaaaaa": {"vistas": 190, "likes": 12, "se_quedaron_pct": 72.0, "suscriptores": 1},
        "S2aaaaaaaaa": {"vistas": 85, "likes": 1, "se_quedaron_pct": 48.0, "suscriptores": 0},
        "total_vistas": 275, "total_likes": 13,
    },
    "tiktok": {"seguidores": 228, "total_vistas": 820, "total_likes": 29, "videos": [
        {"id": "tk1", "vistas": 420, "likes": 18}, {"id": "tk2", "vistas": 200, "likes": 6}, {"id": "tk3", "vistas": 200, "likes": 5},
    ]},
}

C72 = {
    "checkpoint": "72h", "capturado_en": "2026-12-26T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 54},
    "youtube_ep01": {"id": "demo", "vistas": 84, "impresiones": 1050, "ctr_pct": 3.8,
                     "duracion_media": "12:45 (27%)", "external_pct": 7.0,
                     "fuentes_pct": {"videos_sugeridos": 45, "exploracion": 33, "busqueda_youtube": 12, "sitios_externos_apps": 7, "otros": 3}},
    "youtube_shorts_ep01": {
        "S1aaaaaaaaa": {"vistas": 360, "likes": 22, "se_quedaron_pct": 74.0, "suscriptores": 2},
        "S2aaaaaaaaa": {"vistas": 170, "likes": 3, "se_quedaron_pct": 49.0, "suscriptores": 0},
        "total_vistas": 530, "total_likes": 25,
    },
    "tiktok": {"seguidores": 238, "total_vistas": 1500, "total_likes": 57, "videos": [
        {"id": "tk1", "vistas": 720, "likes": 30}, {"id": "tk2", "vistas": 310, "likes": 9}, {"id": "tk3", "vistas": 470, "likes": 18},
    ]},
    "reddit": {"r_uno": {"puntos": 8, "comentarios": 4}, "r_dos": {"puntos": 2, "comentarios": 1}},
    "quora": {"respuestas": 2},
    "spotify": {"escuchas": 12, "seguidores": 3},
}

REPORT_MD = """# Informe de efectividad — Campaña EP01 «Demo»

## Resumen ejecutivo
- El video crece en ritmo y la retención cumple; el tráfico externo sigue bajo.

## Veredicto
En ritmo con una meta en riesgo.

**Acción recomendada:** mantener la miniatura actual y reforzar la difusión externa.
"""


def make_channel(root: Path, with_report: bool = True, progress: bool = True) -> Path:
    (root / "Brand").mkdir(parents=True, exist_ok=True)
    (root / "Brand" / "README.md").write_text("# Brand\n", encoding="utf-8")
    camp = root / "Marketing" / "CAMPANA_EP01_DEMO"
    (camp / "resultados").mkdir(parents=True, exist_ok=True)
    (camp / "CAMPANA.md").write_text(CAMPANA_MD, encoding="utf-8")
    (camp / "baseline_2026-12-23.json").write_text(json.dumps(BASE, ensure_ascii=False), encoding="utf-8")
    if progress:
        (camp / "resultados" / "checkpoint_24h.json").write_text(json.dumps(C24, ensure_ascii=False), encoding="utf-8")
        (camp / "resultados" / "checkpoint_72h.json").write_text(json.dumps(C72, ensure_ascii=False), encoding="utf-8")
    if with_report:
        inf = root / "Marketing" / "INFORMES"
        inf.mkdir(parents=True, exist_ok=True)
        (inf / "INFORME_EFECTIVIDAD_2026-12-26.md").write_text(REPORT_MD, encoding="utf-8")
        # informe de otro episodio que NO debe aparecer en el scorecard de EP01
        (inf / "INFORME_LANZAMIENTO_EP02_2026-12-25.md").write_text(
            "# Informe de lanzamiento — Campaña EP02 «Otro»\n\n## Resumen ejecutivo\n- Otro episodio.\n", encoding="utf-8")
    return root / "Marketing" / "CAMPANA_EP01_DEMO"


def test_parse_goals_from_real_episode_sentences():
    ep01 = ("Llevar EP01 (subida nueva) de ~1 vista inicial a **≥150 vistas en 7 días**, CTR ≥3.5 %, "
            "retención media ≥15 %, +17 suscriptores (28→45), 1.500 vistas acumuladas en Shorts y "
            "≥30 seguidores nuevos en TikTok, con 0 USD.")
    ep02 = ("Llevar EP02 de **14 vistas** (base 25-dic 12:39) a **≥150 vistas en 7 días**, CTR **≥3.5 %**, "
            "retención media **≥15 %**, **+17 suscriptores** al canal (34→51), **≥1,500 vistas acumuladas en "
            "Shorts YouTube EP02** (base 475), **+30 seguidores nuevos en TikTok** (base 188) y "
            "**≥8 % de tráfico externo** en EP02, con **0 USD**.")
    ep03 = ("Llevar EP03 de **50 vistas** a **≥150 vistas en 7 días**, CTR ≥3.5 % (base 2.9 %), "
            "retención ≥15 % (base 31 %), **+17 suscriptores** al canal (37→54), **≥1,000 vistas acumuladas en "
            "Shorts YouTube EP03** (base 203), **+30 seguidores nuevos en TikTok** (base 196) y "
            "**≥8 % de tráfico externo** en EP03, con **0 USD**.")
    g1 = parse_goals_from_text(f"## Objetivo de la campaña\n{ep01}\n")
    assert g1["vistas_video"]["target"] == 150 and g1["ctr"]["target"] == 3.5
    assert g1["retencion"]["target"] == 15 and g1["suscriptores"]["target"] == 17
    assert g1["shorts_vistas"]["target"] == 1500 and g1["tiktok_seguidores"]["target"] == 30
    assert "trafico_externo" not in g1  # EP01 no fijó meta de externo en el texto
    g2 = parse_goals_from_text(f"## Objetivo de la campaña (7 días desde 25-dic)\n{ep02}\n")
    assert g2["shorts_vistas"]["target"] == 1500  # 1,500 no debe leerse como 1.5
    assert g2["trafico_externo"]["target"] == 8 and g2["suscriptores"]["target"] == 17
    g3 = parse_goals_from_text(f"## Objetivo de la campaña (7 días)\n{ep03}\n")
    assert g3["shorts_vistas"]["target"] == 1000 and g3["trafico_externo"]["target"] == 8
    assert parse_goals_from_text("sin metas aquí") == {}


def test_normalize_snapshot_variants():
    s24 = normalize_snapshot(C24, source_file="x.json")
    assert s24["label"] == "24h" and s24["video"]["vistas"] == 34
    assert s24["video"]["retencion_pct"] == 24.0  # derivada de "11:20 (24%)"
    assert s24["channel"]["suscriptores"] == 47
    ids = {p["id"] for p in s24["shorts"]}
    assert ids == {"S1aaaaaaaaa", "S2aaaaaaaaa"} and s24["shorts_total_vistas"] == 275
    assert s24["tiktok"]["seguidores"] == 228 and s24["tiktok"]["vistas"] == 820
    assert [v["id"] for v in s24["tiktok"]["videos"]] == ["tk1", "tk2", "tk3"]
    # sin totales explícitos: se suman las piezas
    raw = {"youtube_shorts_ep01": {"S1aaaaaaaaa": {"vistas": 10}, "S2aaaaaaaaa": {"vistas": 5}}}
    s = normalize_snapshot(raw, label="72h")
    assert s["shorts_total_vistas"] == 15
    # fuentes normalizadas y totales de Reddit/Quora/Spotify
    s72 = normalize_snapshot(C72, source_file="y.json")
    assert s72["reddit"] == {"posts": 2, "puntos": 10.0, "comentarios": 5.0}
    assert s72["quora"]["respuestas"] == 2 and s72["spotify"]["escuchas"] == 12
    assert s72["video"]["fuentes"]["Sitios externos"] == 7
    # referencia de línea base con enteros por ID
    base = normalize_snapshot({"capturado_en": "2026-12-23T10:00:00-03:00", "youtube_shorts": {"total_vistas": 393, "kL04NP2_geQ": 197, "y3j85UBoYm8": 196}},
                              label="Base", kind_hint="base")
    assert base["kind"] == "base" and base["shorts_total_vistas"] == 393 and len(base["shorts"]) == 2


def test_build_scorecard_evaluates_goals_and_score(tmp_path):
    cdir = make_channel(tmp_path)
    reports = [{"id": "rp1", "title": "Informe de efectividad — Campaña EP01 «Demo» (26-dic-2026)",
                "kind": "informe_ia", "report_date": "2026-12-26",
                "summary": "El video crece en ritmo y la retención cumple.", "body": REPORT_MD}]
    project = {"id": "ep01", "episode": "EP01", "title": "Demo"}
    data = build_scorecard(tmp_path, project, "Marketing/CAMPANA_EP01_DEMO", reports=reports, now="2026-12-26T12:00:00-03:00")
    assert validate_scorecard(data) == []
    assert data["schema"] == SCHEMA
    camp = data["campaign"]
    assert camp["episode"] == "EP01" and camp["status"] == "ACTIVA" and camp["budget"] == "0 USD"
    assert camp["start"].startswith("2026-12-23T10:00") and camp["window_hours"] == 168.0
    assert [s["label"] for s in data["snapshots"]] == ["Base", "24h", "72h"]
    latest = data["latest"]
    assert latest["label"] == "72h" and latest["hours_from_start"] == 72.0
    assert abs(latest["window_pct"] - 72 / 168) < 1e-3 and latest["remaining_hours"] == 96.0
    goals = {g["id"]: g for g in data["goals"]}
    assert set(goals) == {"vistas_video", "ctr", "retencion", "suscriptores", "shorts_vistas", "tiktok_seguidores", "trafico_externo"}
    assert goals["vistas_video"]["current"] == 84 and goals["vistas_video"]["target"] == 150
    assert goals["vistas_video"]["status"] == "en_ritmo" and goals["vistas_video"]["projected"] > 150
    assert goals["ctr"]["status"] == "cumplida" and goals["retencion"]["status"] == "cumplida"
    assert goals["suscriptores"]["baseline"] == 42 and goals["suscriptores"]["current"] == 12  # 54 - 42
    assert goals["suscriptores"]["target"] == 17 and goals["suscriptores"]["status"] == "en_ritmo"
    assert goals["shorts_vistas"]["current"] == 530 and goals["shorts_vistas"]["target"] == 1500
    assert goals["tiktok_seguidores"]["current"] == 28 and goals["tiktok_seguidores"]["status"] == "en_ritmo"
    assert goals["trafico_externo"]["current"] == 7.0 and goals["trafico_externo"]["status"] == "en_riesgo"
    assert data["score"]["n_goals"] == 7 and data["score"]["n_met"] == 2
    assert 0 < data["score"]["value"] < 100 and data["score"]["band"] in ("fuerte", "en_curso")
    # KPIs de canal y video
    assert data["kpis"]["suscriptores"] == 54 and data["kpis"]["suscriptores_delta"] == 12
    assert data["kpis"]["tiktok_delta"] == 28 and data["kpis"]["external_pct"] == 7.0
    # piezas: títulos fusionados entre checkpoints, mejor short marcado
    shorts = data["pieces"]["shorts"]
    assert shorts[0]["titulo_corto"] == "Short uno" and shorts[0]["vistas"] == 360
    assert data["pieces"]["best_short"] == "S1aaaaaaaaa"
    tiktok = data["pieces"]["tiktok"]
    assert tiktok[0]["titulo"] == "TikTok uno" and tiktok[0]["vistas"] == 720
    # tráfico ordenado
    labels = [s["label"] for s in data["traffic"]["sources"]]
    assert labels[0] == "Sugeridos" and "Sitios externos" in labels
    # alertas
    ids = {a["id"] for a in data["alerts"]}
    assert "shorts_retencion_baja" in ids and "externo_bajo" in ids and "mejor_short" in ids
    assert all(a["severity"] in ("alta", "media", "info", "ok") for a in data["alerts"])
    # veredicto extraído del informe
    v = data["verdict"]
    assert v["resumen"].startswith("El video crece") and "En ritmo" in v["veredicto"]
    assert v["accion_recomendada"].startswith("mantener la miniatura")
    assert v["fuente_id"] == "rp1"
    # serialización estricta
    assert json.loads(scorecard_to_json(data))["schema"] == SCHEMA


def test_report_refs_do_not_mix_episodes(tmp_path):
    make_channel(tmp_path, with_report=True)
    bundle = collect_report_refs(tmp_path, [], "ep01", episode="EP01")
    titles = [r["title"] for r in bundle["refs"]]
    assert any("EP01" in t for t in titles)
    assert not any("EP02" in t for t in titles)  # no contamina con otro episodio


def test_manual_overrides_are_applied_and_preserved(tmp_path):
    cdir = make_channel(tmp_path)
    project = {"id": "ep01", "episode": "EP01", "title": "Demo"}
    manual = {"resumen": "Resumen manual", "accion_recomendada": "Acción manual",
              "goals": {"ctr": {"target": 4.2, "weight": 3}}}
    data = build_scorecard(tmp_path, project, "Marketing/CAMPANA_EP01_DEMO", reports=[], manual=manual)
    assert data["verdict"]["resumen"] == "Resumen manual" and data["verdict"]["manual"] is True
    g = {x["id"]: x for x in data["goals"]}
    assert g["ctr"]["target"] == 4.2 and g["ctr"]["weight"] == 3.0 and g["ctr"]["manual"] is True
    assert g["ctr"]["status"] == "en_riesgo"  # 3.8 < 4.2, avance 90 %
    # se guarda en disco: regenerar sin pasar manual debe conservarlo
    (cdir / "scorecard.json").write_text(scorecard_to_json(data), encoding="utf-8")
    data2 = build_scorecard(tmp_path, project, "Marketing/CAMPANA_EP01_DEMO", reports=[])
    assert data2["manual"]["resumen"] == "Resumen manual"
    assert {x["id"]: x for x in data2["goals"]}["ctr"]["target"] == 4.2
    # manual={} lo borra y vuelve a los valores automáticos
    data3 = build_scorecard(tmp_path, project, "Marketing/CAMPANA_EP01_DEMO", reports=[], manual={})
    g3 = {x["id"]: x for x in data3["goals"]}
    assert g3["ctr"]["target"] == 3.5 and data3["manual"] == {}
    assert not data3["verdict"]["manual"] or data3["verdict"]["resumen"] == ""


def test_without_progress_has_no_score_and_single_alert(tmp_path):
    make_channel(tmp_path, progress=False)
    data = build_scorecard(tmp_path, {"id": "ep01", "episode": "EP01"},
                           "Marketing/CAMPANA_EP01_DEMO", reports=[])
    assert validate_scorecard(data) == []
    assert data["score"]["value"] is None and data["score"]["band"] == "sin_datos"
    assert all(g["status"] == "sin_datos" for g in data["goals"])
    assert [a["id"] for a in data["alerts"]] == ["sin_checkpoint"]
    assert data["verdict"]["accion_recomendada"]


def test_validate_scorecard_catches_errors():
    cdir = None
    base = {
        "schema": "otra", "project_id": "ep01", "campaign": {"episode": "EP01", "dir": "x", "window_hours": 168},
        "score": {"value": 150}, "verdict": {}, "goals": [{"id": "x", "status": "raro"}], "snapshots": [],
        "kpis": {}, "alerts": [{"severity": "urgente"}], "pieces": {}, "traffic": {},
    }
    errs = validate_scorecard(base)
    joined = " | ".join(errs)
    assert "schema" in joined and "score fuera de rango" in joined and "estado de meta inválido" in joined
    assert "severidad de alerta inválida" in joined
    bad_nan = dict(base)
    bad_nan["schema"] = SCHEMA
    bad_nan["campaign"] = {"episode": "EP01", "dir": "x", "window_hours": 168}
    bad_nan["score"] = {"value": 50}
    bad_nan["goals"] = []
    bad_nan["alerts"] = []
    bad_nan["kpis"] = {"x": float("nan")}
    assert any("NaN" in e for e in validate_scorecard(bad_nan))


def test_service_scorecard_persist_git_and_manual(tmp_path):
    root = tmp_path / "Canal"
    cdir = make_channel(root)
    data_dir = tmp_path / "data"
    store = Store(data_dir)
    svc = SystemService(store, root, data_dir, False)
    camps = svc.list_campaigns()
    assert len(camps) == 1 and camps[0]["project_id"] == "ep01" and camps[0]["episode"] == "EP01"
    data = svc.get_scorecard("ep01")
    rel = "Marketing/CAMPANA_EP01_DEMO/scorecard.json"
    assert (root / rel).is_file() and data["schema"] == SCHEMA
    assert len(svc.versions(rel)) == 1
    assert any(v["message"].startswith("Scorecard inicial") for v in svc.versions(rel))
    cached = store.get_scorecard("ep01")
    assert cached and cached["data"]["score"]["value"] == data["score"]["value"]
    # edición manual: persiste, versiona y conserva al regenerar
    d2 = svc.save_scorecard_manual("ep01", {"resumen": "Edición manual", "goals": {"ctr": {"target": 4.0, "weight": 2}}})
    assert d2["verdict"]["resumen"] == "Edición manual"
    goals = {g["id"]: g for g in d2["goals"]}
    assert goals["ctr"]["target"] == 4.0 and goals["ctr"]["weight"] == 2.0
    vers = svc.versions(rel)
    assert len(vers) >= 2 and any("editado a mano" in v["message"] for v in vers)
    d3 = svc.rebuild_scorecard("ep01")  # sin manual explícito: conserva la edición
    assert d3["manual"]["resumen"] == "Edición manual" and {g["id"]: g for g in d3["goals"]}["ctr"]["target"] == 4.0
    # borrar overrides
    d4 = svc.save_scorecard_manual("ep01", {})
    assert not d4["manual"] and {g["id"]: g for g in d4["goals"]}["ctr"]["target"] == 3.5
    # validación de ediciones inválidas
    with pytest.raises(ValueError):
        svc.save_scorecard_manual("ep01", {"goals": {"ctr": {"target": "mucho"}}})
    with pytest.raises(ValueError):
        svc.save_scorecard_manual("ep01", {"goals": {"ctr": {"weight": -2}}})
    # bandeja y snapshot completo incluyen scorecard
    inbox = (data_dir / "exports" / "opencode_inbox.md").read_text(encoding="utf-8")
    assert "Scorecards de campaña" in inbox and "scorecard.json" in inbox
    snap = store.export_snapshot()
    assert snap["scorecards"] and snap["scorecards"][0]["project_id"] == "ep01"
    # sin campaña devuelve None; con campaign_dir desconocido y proyecto sin campaña también
    assert svc.get_scorecard("ep99") is None

def test_scorecard_export_html_pdf_png_and_versioning(tmp_path):
    root = tmp_path / "Canal"
    make_channel(root)
    data_dir = tmp_path / "data"
    store = Store(data_dir)
    svc = SystemService(store, root, data_dir, False)

    # HTML por defecto en Marketing/INFORMES y versionado en Git local
    rh = svc.export_scorecard("ep01", "html")
    assert rh["format"] == "html" and rh["size"] > 2000 and rh["versioned"] is True
    hp = Path(rh["path"])
    assert hp.is_file() and hp.parent == root / "Marketing" / "INFORMES"
    assert rh["rel_path"].startswith("Marketing/INFORMES/scorecard_EP01_")
    html = hp.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    for needle in ("Scorecard de campaña", "Metas de la campaña", "Indicadores clave", "Alertas", "Scorecard"):
        assert needle in html
    assert "Cumplida" in html or "En ritmo" in html
    assert any("Scorecard exportado (HTML)" in v["message"] for v in svc.versions(rh["rel_path"]))

    # PDF real (cabecera %PDF) por defecto en INFORMES
    rp = svc.export_scorecard("ep01", "pdf")
    pp = Path(rp["path"])
    raw = pp.read_bytes()
    assert rp["format"] == "pdf" and raw[:5] == b"%PDF-" and len(raw) > 5000
    assert rp["size"] == len(raw) and pp.parent == root / "Marketing" / "INFORMES"
    assert any("Scorecard exportado (PDF)" in v["message"] for v in svc.versions(rp["rel_path"]))

    # PNG del panel (bytes desde la UI)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    rpng = svc.save_scorecard_png("ep01", png)
    assert Path(rpng["path"]).suffix == ".png" and Path(rpng["path"]).read_bytes() == png
    assert rpng["format"] == "png" and rpng["versioned"] is True
    assert any("Scorecard exportado (PNG)" in v["message"] for v in svc.versions(rpng["rel_path"]))

    # output_path explícito (fuera de la raíz: sin Git) y overwrite
    target = tmp_path / "custom" / "scorecard.html"
    r1 = svc.export_scorecard("ep01", "html", output_path=str(target))
    assert target.is_file() and r1["versioned"] is False
    with pytest.raises(ValueError):
        svc.export_scorecard("ep01", "html", output_path=str(target))
    r2 = svc.export_scorecard("ep01", "html", output_path=str(target), overwrite=True)
    assert target.is_file() and r2["size"] == r1["size"]

    # validaciones
    with pytest.raises(ValueError):
        svc.export_scorecard("ep01", "jpg")
    with pytest.raises(ValueError):
        svc.save_scorecard_png("ep01", b"no es png")
    with pytest.raises(ValueError):
        svc.export_scorecard("ep99")
