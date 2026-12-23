"""Rutas del Sistema MERIDIANO.

El programa puede ejecutarse de dos formas:

* Dentro del canal real (`Canal/System`): detecta `Canal/Documentales` y `Canal/Brand`.
* Desde un clon del repositorio: usa el canal de demostración incluido en
  `demo_data/Canal`, de modo que el portafolio funcione sin los assets privados.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = APP_DIR / "assets"
DEMO_CHANNEL_DIR = APP_DIR / "demo_data" / "Canal"


def is_channel_root(path: Path) -> bool:
    return (path / "Documentales").is_dir() and (path / "Brand").is_dir()


def resolve_channel_root(explicit: str | None = None, force_demo: bool = False) -> tuple[Path, bool]:
    """Devuelve (raíz del canal, es_demo)."""
    if explicit:
        root = Path(explicit).expanduser().resolve()
        return root, (not is_channel_root(root)) or force_demo
    if force_demo:
        return DEMO_CHANNEL_DIR.resolve(), True
    env = os.environ.get("MERIDIANO_CANAL")
    if env:
        root = Path(env).expanduser().resolve()
        return root, not is_channel_root(root)
    candidate = APP_DIR.parent
    if is_channel_root(candidate):
        return candidate.resolve(), False
    return DEMO_CHANNEL_DIR.resolve(), True


def resolve_data_dir(channel_root: Path, is_demo: bool, explicit: str | None = None) -> Path:
    """Directorio de datos locales (SQLite, repositorio Git de assets, exportaciones)."""
    if explicit:
        data_dir = Path(explicit).expanduser().resolve()
    elif os.environ.get("MERIDIANO_DATA_DIR"):
        data_dir = Path(os.environ["MERIDIANO_DATA_DIR"]).expanduser().resolve()
    elif is_demo:
        data_dir = APP_DIR / "data_demo"
    else:
        data_dir = APP_DIR / "data"
    # No crear el directorio aquí: --status/--dry-run/--stop solo leen rutas y en
    # sistemas de archivos lentos (p. ej. NTFS saturado) un mkdir puede bloquear.
    # Los llamadores que escriben usan make_dirs().
    return data_dir


def make_dirs(data_dir: Path) -> dict[str, Path]:
    dirs = {
        "exports": data_dir / "exports",
        "cache": data_dir / "cache",
        "thumbs": data_dir / "thumbs",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs
