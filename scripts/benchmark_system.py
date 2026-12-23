#!/usr/bin/env python3
"""Benchmark reproducible de MERIDIANO System (sincronización, UI y C nativo).

Uso:
    python3 scripts/benchmark_system.py            # resumen legible
    python3 scripts/benchmark_system.py --json     # solo JSON
    python3 scripts/benchmark_system.py --runs 5   # repeticiones (def. 3)

Usa el canal de demostración local y un directorio temporal; no toca data/ real.
La parte de UI se ejecuta con QT_QPA_PLATFORM=offscreen si no hay pantalla.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _median(xs: list[float]) -> float:
    return round(statistics.median(xs), 4) if xs else 0.0


def bench_sync(runs: int = 3) -> dict:
    from system_app.db import Store
    from system_app.ingest import sync_channel
    from system_app.paths import resolve_channel_root
    root, _ = resolve_channel_root(force_demo=True)
    cold, cached = [], []
    for i in range(runs):
        data = Path(tempfile.mkdtemp(prefix=f"meridiano_sync_{i}_"))
        try:
            store = Store(data)
            t = time.perf_counter(); sync_channel(store, root, data); cold.append(time.perf_counter() - t)
            t = time.perf_counter(); sync_channel(store, root, data); cached.append(time.perf_counter() - t)
            # tercera pasada para calentar páginas/SQLite
            t = time.perf_counter(); sync_channel(store, root, data); cached.append(time.perf_counter() - t)
        finally:
            shutil.rmtree(data, ignore_errors=True)
    return {"cold_s": _median(cold), "cached_s": _median(cached), "runs": runs,
            "cold_all": [round(v, 4) for v in cold], "cached_all": [round(v, 4) for v in cached]}


def bench_native(runs: int = 5) -> dict:
    from system_app import native
    raw = os.urandom(4_400_000 * 2)  # ~4.4 M muestras s16 (~9 MB)
    t = time.perf_counter(); py = native.waveform_peaks_python(raw, 150); t_py = time.perf_counter() - t
    times_c = []
    for _ in range(runs):
        t = time.perf_counter(); c = native.waveform_peaks_s16(raw, 150); times_c.append(time.perf_counter() - t)
    info = native.native_info()
    return {
        "samples": 4_400_000, "buckets": 150,
        "python_ms": round(t_py * 1000, 1), "c_ms": round(_median(times_c) * 1000, 1),
        "speedup": round(t_py / _median(times_c), 1) if _median(times_c) > 0 else None,
        "equal": max(abs(a - b) for a, b in zip(py, c)) < 1e-9 if len(py) == len(c) else False,
        "native_available": info.get("available"), "compiler": info.get("compiler") or None,
    }


def bench_ui(runs: int = 3) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from system_app.app import build_application
    from system_app.async_tasks import active_tasks
    from system_app.db import Store
    from system_app.ingest import sync_channel
    from system_app.paths import make_dirs, resolve_channel_root
    from system_app.service import service_bootstrap
    from system_app.ui.main_window import MainWindow
    root, _ = resolve_channel_root(force_demo=True)
    data = Path(tempfile.mkdtemp(prefix="meridiano_ui_bench_"))
    make_dirs(data)
    store = Store(data); sync_channel(store, root, data); svc = service_bootstrap(store, root, data, True)
    app, _ = build_application(["--version"])
    win = MainWindow(root, data, True, preloaded_service=svc)
    win.resize(1600, 990); win.show()

    def spin(ms: float) -> None:
        end = time.perf_counter() + ms / 1000.0
        while time.perf_counter() < end:
            app.processEvents(); time.sleep(0.008)

    spin(300)
    open_returns, open_settled, tab_times, wave_times = [], [], {}, {}
    for i in range(runs):
        win.go_home(); spin(150)
        t = time.perf_counter(); win.open_project("ep01"); open_returns.append(time.perf_counter() - t)
        # dejar que se monte el reproductor diferido y terminen tareas de fondo
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 2.0:
            app.processEvents()
            page = win._project_page
            cv = page._views[0].views[0] if page and page._views.get(0) else None
            if cv is not None and cv._player is not None and active_tasks() == 0:
                break
            time.sleep(0.005)
        open_settled.append(time.perf_counter() - t)
        page = win._project_page; cont = page._views[0]
        if i == 0:
            for idx, name in ((1, "voz"), (2, "musica"), (3, "papers"), (4, "guion")):
                t = time.perf_counter(); cont.tabs.set_current(idx); dt = time.perf_counter() - t
                tab_times[name] = round(dt * 1000, 1)
                t0 = time.perf_counter()
                while time.perf_counter() - t0 < 1.5:
                    app.processEvents()
                    if active_tasks() == 0:
                        break
                    time.sleep(0.005)
                wave_times[name] = round((time.perf_counter() - t0) * 1000, 1) if active_tasks() == 0 else -1
    win.close(); app.processEvents()
    shutil.rmtree(data, ignore_errors=True)
    return {"open_project_return_ms": round(_median(open_returns) * 1000, 1),
            "open_project_settled_ms": round(_median(open_settled) * 1000, 1),
            "tab_build_ms": tab_times, "tab_background_wait_ms": wave_times, "runs": runs}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--skip-ui", action="store_true")
    args = ap.parse_args()
    result = {"sync": bench_sync(args.runs), "native": bench_native(5)}
    if not args.skip_ui:
        result["ui"] = bench_ui(args.runs)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        s = result["sync"]; n = result["native"]
        print("== Sincronización (canal demo, /tmp) ==")
        print(f"  frío : {s['cold_s']*1000:.0f} ms (mediana de {s['runs']})")
        print(f"  caché: {s['cached_s']*1000:.0f} ms")
        print("== Forma de onda (4.4 M muestras s16, 150 buckets) ==")
        print(f"  Python: {n['python_ms']} ms · C: {n['c_ms']} ms · speedup {n['speedup']}x · iguales={n['equal']} · native={n['native_available']}")
        if "ui" in result:
            u = result["ui"]
            print("== Interfaz (offscreen, EP01 demo) ==")
            print(f"  open_project retorno: {u['open_project_return_ms']} ms · con reproductor montado: {u['open_project_settled_ms']} ms")
            print(f"  construcción de pestañas (ms): {u['tab_build_ms']}")
            print(f"  espera de tareas de fondo (ms): {u['tab_background_wait_ms']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())