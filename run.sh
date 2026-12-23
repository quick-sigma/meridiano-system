#!/usr/bin/env bash
# Lanzador de MERIDIANO System.
set -euo pipefail
cd "$(dirname "$0")"

PY="${MERIDIANO_PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
  elif [ -x "$HOME/.venvs/system/bin/python" ]; then
    PY="$HOME/.venvs/system/bin/python"
  else
    echo "No se encontró un entorno con PyQt6. Crea uno con:"
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
  fi
fi
exec "$PY" main.py "$@"
