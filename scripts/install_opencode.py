#!/usr/bin/env python3
"""Instala las skills y el servidor MCP de MERIDIANO System en OpenCode.

Hace dos cosas (idempotente):
1. Copia las skills de `System/skills/` a la carpeta de skills de OpenCode
   (`~/.config/opencode/skills/` por defecto).
2. Registra el servidor MCP local `meridiano-system` en `opencode.json`
   (respalda la configuración antes de modificarla).

Uso:
    python scripts/install_opencode.py
    python scripts/install_opencode.py --dry-run
    python scripts/install_opencode.py --skills-dir ~/.config/opencode/skills \
        --config ~/.config/opencode/opencode.json --python /ruta/venv/bin/python
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from system_app.paths import resolve_channel_root, resolve_data_dir  # noqa: E402

SERVER_KEY = "meridiano-system"


def install_skills(skills_dir: Path, dry_run: bool = False) -> list[str]:
    src_root = ROOT / "skills"
    installed: list[str] = []
    if not src_root.is_dir():
        print("No existe la carpeta skills/ en el repositorio.")
        return installed
    for skill_dir in sorted(p for p in src_root.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
        dst = skills_dir / skill_dir.name
        installed.append(skill_dir.name)
        if dry_run:
            print(f"[dry-run] copiar skill {skill_dir.name} -> {dst}")
            continue
        skills_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(skill_dir, dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        print(f"skill instalada: {skill_dir.name} -> {dst}")
    return installed


def resolve_mcp_paths(channel: str | None, data_dir: str | None, force_demo: bool = False):
    channel_root, is_demo = resolve_channel_root(channel, force_demo=force_demo)
    resolved_data = resolve_data_dir(channel_root, is_demo, data_dir)
    return channel_root, resolved_data, is_demo


def update_opencode_config(config_path: Path, python_path: str, channel_root: Path,
                           data_dir: Path, is_demo: bool, dry_run: bool = False) -> dict:
    cfg: dict = {}
    if config_path.is_file():
        raw = config_path.read_text(encoding="utf-8")
        try:
            cfg = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as exc:
            raise SystemExit(f"No se pudo leer {config_path}: {exc}. Corrígelo o usa --config con otro archivo.")
    environment = {
        "MERIDIANO_CANAL": str(channel_root),
        "MERIDIANO_DATA_DIR": str(data_dir),
    }
    if is_demo:
        environment["MERIDIANO_DEMO"] = "1"
    entry = {
        "type": "local",
        "command": [python_path, str(ROOT / "mcp_server.py")],
        "enabled": True,
        "environment": environment,
    }
    # El esquema actual de OpenCode usa mcp.servers (como en esta máquina).
    mcp_block = cfg.setdefault("mcp", {})
    if "servers" not in mcp_block and isinstance(mcp_block, dict) and mcp_block and not any(
            isinstance(v, dict) and "command" in v for v in mcp_block.values()):
        mcp_block["servers"] = {}
    servers = mcp_block.setdefault("servers", {}) if isinstance(mcp_block, dict) else None
    if servers is None:
        raise SystemExit("La sección 'mcp' de opencode.json no tiene el formato esperado.")
    servers[SERVER_KEY] = entry
    if dry_run:
        print(f"[dry-run] actualizar {config_path} -> mcp.servers.{SERVER_KEY}")
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        return entry
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if config_path.is_file():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = config_path.with_name(f"{config_path.name}.bak-{stamp}")
        n = 2
        while backup.exists():
            backup = config_path.with_name(f"{config_path.name}.bak-{stamp}-{n}")
            n += 1
        shutil.copy2(config_path, backup)
        print(f"respaldo de configuración: {backup}")
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(config_path, 0o600)
    except OSError:
        pass
    print(f"MCP '{SERVER_KEY}' registrado en {config_path}")
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description="Instala skills y MCP de MERIDIANO System en OpenCode")
    ap.add_argument("--skills-dir", default="~/.config/opencode/skills", help="Carpeta de skills de OpenCode")
    ap.add_argument("--config", default="~/.config/opencode/opencode.json", help="Archivo opencode.json")
    ap.add_argument("--python", default=sys.executable, help="Intérprete Python con PyQt6 y mcp instalados")
    ap.add_argument("--channel", default=None, help="Raíz del canal (por defecto autodetecta o demo)")
    ap.add_argument("--data-dir", default=None, help="Directorio de datos de System")
    ap.add_argument("--demo", action="store_true", help="Forzar canal de demostración")
    ap.add_argument("--no-skills", action="store_true", help="No copiar skills")
    ap.add_argument("--no-mcp", action="store_true", help="No modificar opencode.json")
    ap.add_argument("--dry-run", action="store_true", help="Mostrar qué se haría sin escribir")
    args = ap.parse_args()

    python_path = str(Path(args.python).expanduser())
    config_path = Path(args.config).expanduser()
    skills_dir = Path(args.skills_dir).expanduser()
    channel_root, data_dir, is_demo = resolve_mcp_paths(args.channel, args.data_dir, args.demo)

    print("MERIDIANO System · instalador para OpenCode")
    print(f"  repositorio : {ROOT}")
    print(f"  canal       : {channel_root} ({'demo' if is_demo else 'canal real'})")
    print(f"  datos       : {data_dir}")
    print(f"  python      : {python_path}")
    if importlib.util.find_spec("mcp") is None:
        print("  AVISO: el intérprete no tiene el paquete 'mcp'. Instálalo con:")
        print(f"    {python_path} -m pip install -r {ROOT / 'requirements-mcp.txt'}")
    if not args.no_skills:
        installed = install_skills(skills_dir, args.dry_run)
        print(f"  skills      : {len(installed)} ({', '.join(installed) if installed else 'ninguna'})")
    if not args.no_mcp:
        update_opencode_config(config_path, python_path, channel_root, data_dir, is_demo, args.dry_run)
    print("\nListo. Reinicia OpenCode para que cargue el servidor MCP 'meridiano-system' y las skills nuevas.")
    print("Prueba en OpenCode: 'Usa overview e inbox del MCP meridiano-system'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())