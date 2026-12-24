#!/usr/bin/env python3
"""CLI local de MERIDIANO System: versiones Git de assets, restauración y bandeja OpenCode.

Ejemplos:
  python scripts/asset_cli.py snapshot Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md -m "Guion aprobado v2"
  python scripts/asset_cli.py versions Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md
  python scripts/asset_cli.py restore Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md <commit>
  python scripts/asset_cli.py inbox --print
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from system_app.db import Store  # noqa: E402
from system_app.ingest import fmt_duration, human_size, sync_channel  # noqa: E402
from system_app.paths import make_dirs, resolve_channel_root, resolve_data_dir  # noqa: E402
from system_app.service import service_bootstrap  # noqa: E402


def build(args) -> tuple[object, Store]:
    channel_root, is_demo = resolve_channel_root(args.canal, force_demo=args.demo)
    data_dir = resolve_data_dir(channel_root, is_demo, args.data_dir)
    make_dirs(data_dir)
    store = Store(data_dir)
    if not store.get_projects():
        sync_channel(store, channel_root, data_dir)
    service = service_bootstrap(store, channel_root, data_dir, is_demo)
    return service, store


def project_for_path(service, rel_path: str) -> str | None:
    m = re.search(r"Documentales/(\d+)_", rel_path)
    if m:
        return f"ep{m.group(1).zfill(2)}"
    m2 = re.search(r"/Videos/(\d+)_", rel_path)
    if m2:
        return f"ep{m2.group(1).zfill(2)}"
    return None


def rel_from_arg(service, value: str) -> str:
    p = Path(value)
    if not p.is_absolute():
        p = service.root / p
    return service.fs.rel_path(p)


def main() -> int:
    ap = argparse.ArgumentParser(description="CLI de assets y versiones locales de MERIDIANO System")
    ap.add_argument("--canal", help="Raíz del canal")
    ap.add_argument("--demo", action="store_true", help="Usar canal de demostración")
    ap.add_argument("--data-dir", help="Directorio de datos locales")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot", help="Crear una versión (commit Git) de un archivo")
    p_snap.add_argument("path")
    p_snap.add_argument("-m", "--message", default="", help="Mensaje de la versión")
    p_snap.add_argument("--auto", action="store_true", help="Marcar como automática")
    p_snap.add_argument("--json", action="store_true")

    p_ver = sub.add_parser("versions", help="Listar versiones de un archivo o del proyecto")
    p_ver.add_argument("path", nargs="?")
    p_ver.add_argument("--json", action="store_true")

    p_res = sub.add_parser("restore", help="Restaurar una versión anterior (reversible)")
    p_res.add_argument("path")
    p_res.add_argument("commit")
    p_res.add_argument("--json", action="store_true")

    p_inbox = sub.add_parser("inbox", help="Exportar la bandeja de OpenCode y mostrar su ruta")
    p_inbox.add_argument("--print", action="store_true", dest="do_print")

    p_exp = sub.add_parser("export", help="Exportar un volcado JSON completo del estado")
    p_exp.add_argument("--print", action="store_true", dest="do_print")

    p_sync = sub.add_parser("sync", help="Reindexar el canal en SQLite")
    p_sync.add_argument("--json", action="store_true")

    p_des = sub.add_parser("designs", help="Listar diseños visuales de guion")
    p_des.add_argument("--project", help="ID de proyecto (p. ej. ep01)")
    p_des.add_argument("--script", help="Ruta relativa del guion")
    p_des.add_argument("--all", action="store_true", help="Incluir implementados y descartados")
    p_des.add_argument("--json", action="store_true")

    args = ap.parse_args()
    service, store = build(args)

    if args.cmd == "snapshot":
        rel = rel_from_arg(service, args.path)
        pid = project_for_path(service, rel)
        info = service.snapshot_asset(rel, args.message or f"Versión manual · {Path(rel).name}", pid, None, auto=args.auto)
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        elif info.get("unchanged"):
            print(f"Sin cambios: {rel} ya coincide con la última versión ({info.get('commit', '')[:10]}).")
        else:
            print(f"Versión creada: {info['commit'][:10]} · {rel} · {human_size(info['size'])}")
        return 0

    if args.cmd == "versions":
        rel = rel_from_arg(service, args.path) if args.path else None
        pid = project_for_path(service, rel) if rel else None
        rows = service.versions(rel, pid)
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2, default=str))
        elif not rows:
            print("Sin versiones registradas.")
        else:
            for r in rows:
                print(f"{r['short']}  {r['created_at'][:19].replace('T', ' ')}  {human_size(r['size']):>9}  {r['message']}")
        return 0

    if args.cmd == "restore":
        rel = rel_from_arg(service, args.path)
        pid = project_for_path(service, rel)
        try:
            info = service.restore_version(rel, args.commit, pid)
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(f"Restaurado {rel} al contenido de {args.commit[:10]} · nueva versión de trabajo {info['commit'][:10]}")
        return 0

    if args.cmd == "inbox":
        service.export_inbox()
        path = service.exports_dir / "opencode_inbox.md"
        print(path)
        if args.do_print:
            print(path.read_text(encoding="utf-8"))
        return 0

    if args.cmd == "export":
        path = service.export_full_snapshot()
        print(path)
        if args.do_print:
            print(path.read_text(encoding="utf-8"))
        return 0

    if args.cmd == "sync":
        counts = sync_channel(store, service.root, service.data_dir)
        service.export_inbox()
        print(json.dumps(counts, ensure_ascii=False) if args.json else f"Sincronizado: {counts}")
        return 0

    if args.cmd == "designs":
        items = service.list_script_designs(project_id=args.project, script_rel=args.script)
        if not args.all:
            items = [d for d in items if d["status"] == "abierto"]
        for d in items:
            d["attachments"] = service._attach_abs(d.get("attachments") or [])
        if args.json:
            print(json.dumps(items, ensure_ascii=False, indent=2))
        elif not items:
            print("Sin diseños visuales abiertos.")
        else:
            for d in items:
                title = d.get("title") or "Diseño sin título"
                print(f"{d['id']}  [{d['kind']} · {d['status']}]  {title}")
                print(f"  Guion: {d['script_rel']} · líneas {d.get('line_start')}–{d.get('line_end')}")
                quote = " ".join((d.get("quote") or "").split())
                print(f"  Fragmento: «{quote[:160]}{'…' if len(quote) > 160 else ''}»")
                if d.get("description"):
                    print(f"  Descripción: {d['description']}")
                for a in d["attachments"]:
                    print(f"  Adjunto ({a.get('kind')}): {a.get('rel_path')}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())