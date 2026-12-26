#!/usr/bin/env python3
"""Captura las pantallas de MERIDIANO System para la documentación.

Uso:
  python scripts/capture_screenshots.py --mode real --canal .. --data-dir ./data --out docs/capturas
  python scripts/capture_screenshots.py --mode demo --out docs/capturas

Funciona con cualquier backend de Qt (xcb, wayland u offscreen). Para capturar
fotogramas reales del video se recomienda ejecutarlo con el backend xcb.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402
from system_app.app import build_application  # noqa: E402
from system_app.db import Store  # noqa: E402
from system_app.ingest import sync_channel  # noqa: E402
from system_app.paths import make_dirs, resolve_channel_root, resolve_data_dir  # noqa: E402
from system_app.service import service_bootstrap  # noqa: E402
from system_app.ui.main_window import MainWindow  # noqa: E402


def spin(app, ms: int = 450) -> None:
    end = time.time() + ms / 1000.0
    while time.time() < end:
        app.processEvents()
        time.sleep(0.012)


def grab(win, out: Path, name: str) -> None:
    from PyQt6.QtGui import QCursor
    out.mkdir(parents=True, exist_ok=True)
    try:
        QCursor.setPos(3, 3)
    except Exception:
        pass
    win.repaint()
    for _ in range(10):
        QApplication.processEvents()
        time.sleep(0.04)
    win.repaint()
    QApplication.processEvents()
    win.grab().save(str(out / name))
    print("capturada", name)


def capture_real(app, win, out: Path) -> None:
    win.grab().save(str(out / "01_inicio_proyectos.png")); print("capturada 01_inicio_proyectos.png")
    win.open_project("ep01"); spin(app, 800)
    page = win._project_page
    cont = page._views[0]
    cv = cont.views[0]
    ext = next((a for a in cv._assets if a.get("origin") == "external"), cv._assets[0])
    cv._select(ext); spin(app, 900)
    grab(win, out, "02_contenido_clips.png")
    cont.tabs.set_current(1); spin(app, 700)
    grab(win, out, "04_contenido_voz.png")
    cont.tabs.set_current(2); spin(app, 800)
    grab(win, out, "05_contenido_musica.png")
    cont.tabs.set_current(3); spin(app, 700)
    grab(win, out, "06_contenido_papers.png")
    cont.tabs.set_current(4); spin(app, 800)
    grab(win, out, "07_contenido_guion.png")
    page.select_section(1); spin(app, 600)
    mk = page._views[1]
    mk.tabs.set_current(1); spin(app, 400)
    grab(win, out, "08_marketing_cuentas.png")
    mk.tabs.set_current(3); spin(app, 800)
    grab(win, out, "09_marketing_estrategia.png")
    # clip de creación propia (EP03 tiene animaciones propias)
    try:
        win.open_project("ep03"); spin(app, 1500)
        p3 = win._project_page
        cv3 = p3._views[0].views[0]
        own = next((a for a in cv3._assets if a.get("origin") == "own"), None)
        if own:
            cv3._select(own); spin(app, 1700)
            grab(win, out, "03_contenido_clip_propio.png")
    except Exception as exc:
        print("sin clip propio:", exc)


def capture_demo(app, win, out: Path) -> None:
    win.open_project("ep01"); spin(app, 900)
    page = win._project_page
    page.select_section(1); spin(app, 800)
    mk = page._views[1]
    mk.tabs.set_current(0); spin(app, 1500)
    grab(win, out, "17_marketing_scorecard.png")
    mk.tabs.set_current(2); spin(app, 500)
    grab(win, out, "10_marketing_redes.png")
    mk.tabs.set_current(4); spin(app, 500)
    grab(win, out, "11_marketing_informes.png")
    page.select_section(2); spin(app, 1400)
    pv = page._views[2]
    if pv.player is not None:
        try:
            pv.player.set_position_seconds(0.4)
            pv.player.play(); spin(app, 1500)
            pv.player.pause(); pv.player.set_position_seconds(6.0); spin(app, 900)
        except Exception:
            pass
    grab(win, out, "12_previsualizacion_anotaciones.png")
    page.select_section(3); spin(app, 600)
    grab(win, out, "13_comentarios_respuestas.png")
    win.go_memory(); spin(app, 500)
    mem = win.memory
    mem.tabs.set_current(1); spin(app, 400)
    grab(win, out, "14_memoria_identidad.png")
    mem.tabs.set_current(2); spin(app, 400)
    grab(win, out, "15_memoria_pedernal.png")
    mem.tabs.set_current(0); spin(app, 400)
    grab(win, out, "16_memoria_recuerdos.png")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["real", "demo"], default="demo")
    ap.add_argument("--canal")
    ap.add_argument("--data-dir")
    ap.add_argument("--out", default=str(ROOT / "docs" / "capturas"))
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=990)
    args = ap.parse_args()
    app, _ = build_application(["--version"])
    demo = args.mode == "demo"
    if demo:
        root, is_demo = resolve_channel_root(force_demo=True)
        dd = Path(args.data_dir) if args.data_dir else resolve_data_dir(root, True)
    else:
        root, is_demo = resolve_channel_root(args.canal, force_demo=False)
        dd = Path(args.data_dir) if args.data_dir else resolve_data_dir(root, False)
    make_dirs(dd)
    store = Store(dd)
    if not store.get_projects():
        sync_channel(store, root, dd)
    svc = service_bootstrap(store, root, dd, demo)
    win = MainWindow(root, dd, demo, preloaded_service=svc)
    win.resize(args.width, args.height)
    win.show()
    spin(app, 900)
    out = Path(args.out)
    if demo:
        capture_demo(app, win, out)
    else:
        capture_real(app, win, out)
    spin(app, 300)
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())