"""Carga y mezcla de configuración de scriptviz (determinista)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import canonical_dumps
from .textnorm import sha256_text

CONFIG_DIR = Path(__file__).resolve().parent / "config"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: la configuración debe ser un mapa YAML")
    return data


def load_rules(path: Path | str | None = None) -> dict[str, Any]:
    base = _load_yaml(CONFIG_DIR / "rules.yaml")
    if path is None:
        return base
    override = _load_yaml(Path(path))
    return _deep_merge(base, override)


def load_tags(path: Path | str | None = None) -> dict[str, Any]:
    base = _load_yaml(CONFIG_DIR / "tags.yaml")
    if path is None:
        return base
    override = _load_yaml(Path(path))
    return _deep_merge(base, override)


def load_concepts(path: Path | str | None = None) -> dict[str, Any]:
    base = json.loads((CONFIG_DIR / "concepts.json").read_text(encoding="utf-8"))
    if path is None:
        return base
    override = json.loads(Path(path).read_text(encoding="utf-8"))
    return _deep_merge(base, override)


def config_hash(obj: Any) -> str:
    return sha256_text(canonical_dumps(obj))
