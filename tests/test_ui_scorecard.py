"""Pruebas de interfaz del Scorecard (offscreen): render, gráficos, edición y navegación."""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from system_app.db import Store  # noqa: E402
from system_app.paths import make_dirs  # noqa: E402
from system_app.service import SystemService  # noqa: E402

CAMPANA = """# Campaña EP01 — «Demo» (MERIDIANO)

**Estado:** ACTIVA · **Inicio:** 23-dic-2026 10:00 (America/Santiago) · **Presupuesto:** 0 USD

## Objetivo (7 días)
Llevar EP01 de **18 vistas** a **≥150 vistas en 7 días**, CTR **≥3.5 %**, retención **≥15 %**, **+17 suscriptores** al canal (42→59), **≥1,500 vistas acumuladas en Shorts** (base 400) y **+30 seguidores nuevos en TikTok** (base 210), con **0 USD**.
"""

BASE = {
    "capturado_en": "2026-12-23T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 42},
    "youtube_ep01": {"vistas": 18, "impresiones": 320, "ctr_pct": 2.5, "duracion_media": "12:05 (21%)", "external_pct": 1.0,
                     "fuentes_pct": {"videos_sugeridos": 44, "exploracion": 30, "busqueda_youtube": 16, "otros": 10}},
    "youtube_shorts": {"S1aaaaaaaaa": {"titulo": "Short uno | MERIDIANO EP01 #Shorts", "vistas": 260, "likes": 9, "se_quedaron_pct": 68.0},
                       "S2aaaaaaaaa": {"titulo": "Short dos | MERIDIANO EP01 #Shorts", "vistas": 140, "likes": 4, "se_quedaron_pct": 52.0},
                       "total_vistas": 400, "total_likes": 13},
    "tiktok": {"seguidores": 210, "total_vistas": 480, "total_likes": 64,
               "videos": [{"id": "tk1", "titulo": "TikTok uno", "vistas": 220, "likes": 31}]},
}
C24 = {
    "checkpoint": "24h", "capturado_en": "2026-12-24T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 47},
    "youtube_ep01": {"vistas": 34, "impresiones": 500, "ctr_pct": 3.2, "duracion_media": "11:20 (24%)", "external_pct": 4.0,
                     "fuentes_pct": {"videos_sugeridos": 42, "exploracion": 36, "busqueda_youtube": 14, "otros": 8}},
    "youtube_shorts": {"S1aaaaaaaaa": {"vistas": 190, "likes": 12, "se_quedaron_pct": 72.0},
                       "S2aaaaaaaaa": {"vistas": 85, "likes": 1, "se_quedaron_pct": 48.0},
                       "total_vistas": 275, "total_likes": 13},
    "tiktok": {"seguidores": 228, "total_vistas": 820, "total_likes": 29,
               "videos": [{"id": "tk1", "vistas": 420, "likes": 18}, {"id": "tk2", "vistas": 200, "likes": 6}]},
}
C72 = {
    "checkpoint": "72h", "capturado_en": "2026-12-26T10:00:00-03:00",
    "youtube_canal": {"suscriptores": 54},
    "youtube_ep01": {"vistas": 84, "impresiones": 1050, "ctr_pct": 3.8, "duracion_media": "12:45 (27%)", "external_pct": 7.0,
                     "fuentes_pct": {"videos_sugeridos": 45, "exploracion": 33, "busqueda_youtube": 12, "sitios_externos_apps": 7, "otros": 3}},
    "youtube_shorts_ep01": {"S1aaaaaaaaa": {"vistas": 360, "likes": 22, "se_quedaron_pct": 74.0, "suscriptores": 2},
                            "S2aaaaaaaaa": {"vistas": 170, "likes": 3, "se_quedaron_pct": 49.0, "suscriptores": 0},
                            "total_vistas": 530, "total_likes": 25},
    "tiktok": {"seguidores": 238, "total_vistas": 1500, "total_likes": 57,
               "videos": [{"id": "tk1", "vistas": 720, "likes": 30}, {"id": "tk2", "vistas": 310, "likes": 9}]},
}


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


def _make_env(tmp_path):
    root = tmp_path / "Canal"
    data = tmp_path / "data"
    camp = root / "Marketing" / "CAMPANA_EP01_DEMO"
    (camp / "resultados").mkdir(parents=True)
    (camp / "CAMPANA.md").write_text(CAMPANA, encoding="utf-8")
    (camp / "baseline_2026-12-23.json").write_text(json.dumps(BASE, ensure_ascii=False), encoding="utf-8")
    (camp / "resultados" / "checkpoint_24h.json").write_text(json.dumps(C24, ensure_ascii=False), encoding="utf-8")
    (camp / "resultados" / "checkpoint_72h.json").write_text(json.dumps(C72, ensure_ascii=False), encoding="utf-8")
    make_dirs(data)
    store = Store(data)
    store.upsert_project({"id": "ep01", "episode": "EP01", "title": "Demo", "slug": "01_Demo",
                          "status": "Publicado", "question": "¿Demo?", "dir_rel": "Documentales/01_Demo",
                          "thumbnail": "", "scripts": [], "chapters": [], "video_candidates": []})
    store.upsert_project({"id": "ep02", "episode": "EP02", "title": "Sin campaña", "slug": "02_Sin",
                          "status": "En producción", "question": "¿Otra?", "dir_rel": "Documentales/02_Sin",
                          "thumbnail": "", "scripts": [], "chapters": [], "video_candidates": []})
    svc = SystemService(store, root, data, False)
    return root, data, store, svc


def test_scorecard_tab_renders_interacts_and_opens_report(tmp_path, qapp):
    from system_app.ui.marketing import MarketingSection
    from system_app.ui.scorecard import (
        PiecesCard, ReportsFooterCard, ScorecardEditDialog, TrendCard,
    )
    root, data, store, svc = _make_env(tmp_path)
    project = store.get_project("ep01")
    section = MarketingSection(svc, project)
    section.resize(1120, 900)
    section.show()
    qapp.processEvents()
    tab = section.scorecard
    tab._reload_campaigns()
    qapp.processEvents()
    assert tab._data is not None and tab._data["schema"] == "meridiano.scorecard/1"
    assert tab._data["score"]["value"] is not None
    assert section.tabs._buttons[0].text() == "Scorecard"  # primera pestaña
    # pintar todo el panel y componentes gráficos (forzando paintEvent)
    pix = section.grab()
    assert not pix.isNull() and pix.width() > 600
    assert tab.combo.count() == 1 and "EP01" in tab.combo.currentText()
    # chips de tendencia y selector de piezas
    tc = tab.findChild(TrendCard)
    assert tc is not None and len(tc._buttons) >= 4
    tc._buttons[1][0].click()
    qapp.processEvents()
    assert tc._buttons[1][0].isChecked()
    pc = tab.findChild(PiecesCard)
    assert pc is not None and pc.btn_tiktok.isEnabled()
    pc.btn_tiktok.click()
    qapp.processEvents()
    assert pc._source == "tiktok"
    pix2 = section.grab()
    assert not pix2.isNull()
    # edición manual a través del diálogo
    dlg = ScorecardEditDialog(section, tab._data)
    dlg.ed_resumen.setPlainText("Resumen editado desde la UI")
    dlg._accept()
    manual = dlg.manual()
    assert manual["resumen"] == "Resumen editado desde la UI"
    data2 = svc.save_scorecard_manual("ep01", manual)
    assert data2["verdict"]["resumen"].startswith("Resumen editado desde la UI")
    tab._load_campaign(tab.combo.currentIndex())
    qapp.processEvents()
    assert tab._data["verdict"]["resumen"].startswith("Resumen editado desde la UI")
    # abrir informe desde el componente de informes -> cambia a pestaña de informes
    footer = tab.findChild(ReportsFooterCard)
    assert footer is not None
    tab._on_open_report()
    qapp.processEvents()
    assert section.tabs.currentIndex() == 4 and section.stack.currentWidget() is section.reports
    section.tabs.set_current(0)
    qapp.processEvents()
    assert section.stack.currentWidget() is tab
    section.close()
    qapp.processEvents()


def test_scorecard_project_without_campaign_uses_placeholder(tmp_path, qapp):
    from system_app.ui.marketing import MarketingSection
    root, data, store, svc = _make_env(tmp_path)
    project2 = store.get_project("ep02")
    section = MarketingSection(svc, project2)
    section.resize(1120, 900)
    section.show()
    qapp.processEvents()
    tab = section.scorecard
    tab._reload_campaigns()
    qapp.processEvents()
    assert tab.combo.itemText(0).startswith("— EP02 sin campaña")
    assert tab._data is None
    assert not tab.btn_rebuild.isEnabled() and not tab.btn_edit.isEnabled()
    pix = section.grab()
    assert not pix.isNull()
    # elegir la campaña EP01 desde el selector la carga
    tab.combo.setCurrentIndex(1)
    qapp.processEvents()
    assert tab._data is not None and tab._data["campaign"]["episode"] == "EP01"
    section.close()
    qapp.processEvents()

def test_scorecard_tab_exports_png_pdf_and_html(tmp_path, qapp):
    from system_app.ui.marketing import MarketingSection

    root, data, store, svc = _make_env(tmp_path)
    project = store.get_project("ep01")
    section = MarketingSection(svc, project)
    section.resize(1120, 900)
    section.show()
    qapp.processEvents()
    tab = section.scorecard
    tab._reload_campaigns()
    qapp.processEvents()
    assert tab.btn_export.isEnabled()

    rp = tab._export_png()
    assert rp is not None and rp["format"] == "png" and rp["size"] > 5000
    png_path = Path(rp["path"])
    assert png_path.is_file() and png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert png_path.parent == root / "Marketing" / "INFORMES"

    rpdf = tab._export_report("pdf")
    assert rpdf is not None and rpdf["format"] == "pdf" and rpdf["size"] > 5000
    assert Path(rpdf["path"]).read_bytes()[:5] == b"%PDF-"

    rhtml = tab._export_report("html")
    assert rhtml is not None and Path(rhtml["path"]).read_text(encoding="utf-8").startswith("<!DOCTYPE html>")

    section.close()
    qapp.processEvents()
