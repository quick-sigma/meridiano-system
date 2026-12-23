#!/usr/bin/env python3
"""Compila la extensión nativa de MERIDIANO System (system_app/_native.so)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from system_app.native import build_native  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Compila la extensión C de MERIDIANO System")
    ap.add_argument("--force", action="store_true", help="Recompilar aunque el .so esté actualizado")
    args = ap.parse_args()
    info = build_native(force=args.force)
    if info.get("ok"):
        print(f"OK · {info['path']} · {info.get('compiler')} · {info.get('flags')}")
        return 0
    print("No se pudo compilar la extensión nativa:", info.get("error"), file=sys.stderr)
    print("System seguirá funcionando con el respaldo en Python puro.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
