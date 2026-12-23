"""Pruebas del lanzador scripts/start_system.py y de la skill de arranque."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_start_skill_exists_and_is_documented():
    skill = ROOT / "skills" / "iniciar-meridiano-system" / "SKILL.md"
    assert skill.is_file()
    text = skill.read_text(encoding="utf-8")
    assert "name: iniciar-meridiano-system" in text
    assert "scripts/start_system.py" in text
    assert "--status" in text and "--stop" in text


def test_start_system_dry_run_demo(tmp_path):
    env = dict(os.environ)
    env["DISPLAY"] = env.get("DISPLAY", ":0")
    data_dir = tmp_path / "datos_demo"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "start_system.py"), "--demo", "--dry-run", "--data-dir", str(data_dir)],
        cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=40,
    )
    assert proc.returncode == 0, proc.stderr
    assert "DRY_RUN" in proc.stdout
    assert "demo" in proc.stdout and "canal de demostración" not in proc.stdout  # etiqueta modo demo
    assert "python      : /" in proc.stdout  # encontró un intérprete con PyQt6
    assert "pantalla    : DISPLAY=" in proc.stdout


def test_start_system_rejects_tiny_disk_threshold_if_any(tmp_path):
    # --dry-run no debe fallar por umbral; comprobamos que el parámetro se refleja en la salida
    env = dict(os.environ)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "start_system.py"), "--demo", "--dry-run", "--min-free-mb", "999999999",
         "--data-dir", str(tmp_path / "datos")],
        cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=40,
    )
    assert proc.returncode == 0
    assert "999999999" in proc.stdout