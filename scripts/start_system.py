#!/usr/bin/env python3
"""Arranque y verificación de MERIDIANO System.

Uso recomendado (desde cualquier intérprete Python 3):
    python3 scripts/start_system.py            # inicia la interfaz (canal real)
    python3 scripts/start_system.py --demo     # canal de demostración
    python3 scripts/start_system.py --status   # ¿está abierta?
    python3 scripts/start_system.py --stop     # ciérrala limpiamente
    python3 scripts/start_system.py --dry-run  # muestra qué haría sin iniciar

El script elige un intérprete que tenga PyQt6 (--python, MERIDIANO_PYTHON, .venv,
~/.venvs/system, sys.executable), comprueba pantalla y espacio libre, evita instancias
duplicadas y lanza `main.py` en segundo plano con log y PID.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from system_app.paths import make_dirs, resolve_channel_root, resolve_data_dir  # noqa: E402

MAIN = ROOT / "main.py"


def find_python(explicit: str | None) -> tuple[str | None, list[str]]:
    candidates: list[str] = []
    for c in (explicit, os.environ.get("MERIDIANO_PYTHON"), sys.executable,
              str(ROOT / ".venv" / "bin" / "python"), str(Path.home() / ".venvs" / "system" / "bin" / "python"),
              "python3"):
        if c and c not in candidates:
            candidates.append(c)
    tried: list[str] = []
    for cand in candidates:
        path = cand if Path(cand).is_file() else shutil.which(cand)
        if not path:
            continue
        tried.append(path)
        probe = subprocess.run([path, "-c", "import PyQt6, markdown"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=25)
        if probe.returncode == 0:
            return path, tried
    return None, tried


def prepare_display(env: dict) -> tuple[str, str]:
    """Asegura DISPLAY/XAUTHORITY para una sesión gráfica local si el entorno no los trae."""
    display = env.get("DISPLAY") or ""
    wayland = env.get("WAYLAND_DISPLAY") or ""
    if not display and not wayland:
        if Path("/tmp/.X11-unix/X0").exists() or Path("/tmp/.X11-unix/X99").exists():
            display = ":0"
            env["DISPLAY"] = display
            env["XDG_RUNTIME_DIR"] = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        elif Path(f"/run/user/{os.getuid()}/wayland-0").exists():
            wayland = "wayland-0"
            env["WAYLAND_DISPLAY"] = wayland
            env["XDG_RUNTIME_DIR"] = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    if display and not env.get("XAUTHORITY"):
        xauth = Path.home() / ".Xauthority"
        if xauth.is_file():
            env["XAUTHORITY"] = str(xauth)
    return display, wayland


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
    except Exception:
        return ""


def _proc_args(pid: int) -> list[str]:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        return [a.decode("utf-8", "replace") for a in raw.split(b"\x00") if a]
    except Exception:
        return []


def _proc_cwd(pid: int) -> Path | None:
    try:
        return Path(os.readlink(f"/proc/{pid}/cwd")).resolve()
    except Exception:
        return None


def _is_our_process(pid: int) -> bool:
    args = _proc_args(pid)
    if not args or "start_system" in " ".join(args):
        return False
    if str(MAIN) in " ".join(args):
        return True
    # lanzado como `python main.py` desde la carpeta System (p. ej. ./run.sh)
    if any(a.endswith("main.py") for a in args[1:]) and _proc_cwd(pid) == ROOT.resolve():
        return True
    return False


def _proc_data_dir(pid: int) -> Path | None:
    """Deduce el directorio de datos de una instancia de System a partir de sus argumentos."""
    args = _proc_args(pid)
    cwd = _proc_cwd(pid) or ROOT
    for i, a in enumerate(args):
        if a == "--data-dir" and i + 1 < len(args):
            p = Path(args[i + 1]).expanduser()
            return (p if p.is_absolute() else cwd / p).resolve()
        if a.startswith("--data-dir="):
            p = Path(a.split("=", 1)[1]).expanduser()
            return (p if p.is_absolute() else cwd / p).resolve()
    canal = None
    demo = "--demo" in args
    for i, a in enumerate(args):
        if a == "--canal" and i + 1 < len(args):
            canal = args[i + 1]
    try:
        root, is_demo = resolve_channel_root(canal, force_demo=demo)
        return resolve_data_dir(root, is_demo, None).resolve()
    except Exception:
        return None


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running_pids(pid_file: Path, expected_data_dir: Path | None = None) -> list[int]:
    pids: list[int] = []
    if pid_file.is_file():
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip().split()[0])
            if _alive(pid) and _is_our_process(pid):
                pids.append(pid)
        except Exception:
            pass
    # buscar también instancias lanzadas a mano (./run.sh) que no escribieron el pidfile
    proc = Path("/proc")
    expected = expected_data_dir.resolve() if expected_data_dir else None
    if proc.is_dir():
        for p in proc.iterdir():
            if not p.name.isdigit():
                continue
            pid = int(p.name)
            if pid in pids or pid == os.getpid():
                continue
            if not (_alive(pid) and _is_our_process(pid)):
                continue
            if expected is not None:
                inferred = _proc_data_dir(pid)
                if inferred is not None and inferred != expected:
                    continue
            pids.append(pid)
    return pids


def tail_log(log_path: Path, lines: int = 18) -> str:
    if not log_path.is_file():
        return "(sin log)"
    try:
        content = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(content[-lines:]) or "(log vacío)"
    except Exception:
        return "(no se pudo leer el log)"


def window_count(env: dict, timeout: float = 2.0) -> int:
    wmctrl = shutil.which("wmctrl")
    if not wmctrl or not env.get("DISPLAY"):
        return 0
    try:
        out = subprocess.run([wmctrl, "-l"], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, timeout=timeout).stdout
        return sum(1 for ln in out.splitlines() if "MERIDIANO System" in ln)
    except Exception:
        return 0


def do_status(pid_file: Path, log_path: Path, data_dir: Path | None = None) -> int:
    pids = running_pids(pid_file, data_dir)
    if pids:
        print(f"RUNNING pid={','.join(map(str, pids))} log={log_path}")
    else:
        print(f"STOPPED log={log_path}")
    return 0


def do_stop(pid_file: Path, wait: int = 8, data_dir: Path | None = None) -> int:
    pids = running_pids(pid_file, data_dir)
    if not pids:
        try:
            pid_file.unlink(missing_ok=True)
        except Exception:
            pass
        print("STOPPED (no estaba en ejecución)")
        return 0
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.time() + wait
    while time.time() < deadline and any(_alive(p) for p in pids):
        time.sleep(0.2)
    remaining = [p for p in pids if _alive(p)]
    for pid in remaining:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        pid_file.unlink(missing_ok=True)
    except Exception:
        pass
    print(f"STOPPED pid={','.join(map(str, pids))}" + (f" (forzado: {remaining})" if remaining else ""))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Inicia MERIDIANO System (interfaz PyQt6)")
    ap.add_argument("--demo", action="store_true", help="Usar el canal de demostración")
    ap.add_argument("--canal", default=None, help="Raíz del canal (por defecto autodetecta)")
    ap.add_argument("--data-dir", default=None, help="Directorio de datos de System")
    ap.add_argument("--python", default=None, help="Intérprete con PyQt6 (por defecto autodetecta)")
    ap.add_argument("--wait", type=int, default=20, help="Segundos máximos para verificar el arranque (def. 20)")
    ap.add_argument("--min-free-mb", type=int, default=1024, help="Espacio libre mínimo en / en MB (def. 1024)")
    ap.add_argument("--status", action="store_true", help="Solo mostrar si está en ejecución")
    ap.add_argument("--stop", action="store_true", help="Cerrar la instancia en ejecución")
    ap.add_argument("--dry-run", action="store_true", help="Mostrar qué se haría sin iniciar")
    args = ap.parse_args()

    channel_root, is_demo = resolve_channel_root(args.canal, force_demo=args.demo)
    data_dir = resolve_data_dir(channel_root, is_demo, args.data_dir)
    logs_dir = data_dir / "logs"
    pid_file = data_dir / "system_ui.pid"
    log_path = logs_dir / "system_ui.log"

    if args.status:
        return do_status(pid_file, log_path, data_dir)
    if args.stop:
        return do_stop(pid_file, 8, data_dir)

    # Evitar duplicados (solo instancias del mismo directorio de datos)
    pids = running_pids(pid_file, data_dir)
    if pids:
        print(f"ALREADY_RUNNING pid={','.join(map(str, pids))} modo={'demo' if is_demo else 'canal real'} datos={data_dir} log={log_path}")
        if args.dry_run:
            print("dry-run: no se inicia una segunda instancia")
        return 0

    py, tried = find_python(args.python)
    disk = shutil.disk_usage("/")
    free_mb = disk.free // (1024 * 1024)
    probe_dir = data_dir if data_dir.exists() else data_dir.parent
    while not probe_dir.exists() and probe_dir != probe_dir.parent:
        probe_dir = probe_dir.parent
    data_free_mb = shutil.disk_usage(probe_dir).free // (1024 * 1024)
    env = os.environ.copy()
    display, wayland = prepare_display(env)

    if args.dry_run:
        print("DRY_RUN")
        print(f"  python      : {py or 'NO ENCONTRADO'} (probados: {tried})")
        print(f"  canal       : {channel_root} ({'demo' if is_demo else 'canal real'})")
        print(f"  datos       : {data_dir}")
        print(f"  log         : {log_path}")
        print(f"  pidfile     : {pid_file}")
        print(f"  pantalla    : DISPLAY={display or '-'} WAYLAND_DISPLAY={wayland or '-'}")
        print(f"  / libre     : {free_mb} MB (mínimo {args.min_free_mb} MB)")
        print(f"  datos libre : {data_free_mb} MB")
        print(f"  comando     : {py or '<python>'} {MAIN}" + (" --demo" if args.demo else ""))
        return 0 if py else 2

    if not py:
        print("ERROR: no se encontró un intérprete con PyQt6 y markdown.", file=sys.stderr)
        print("Probados: " + ", ".join(tried), file=sys.stderr)
        print("Crea el entorno: cd System && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt", file=sys.stderr)
        return 2
    if not (display or wayland):
        print("ERROR: no hay sesión gráfica (DISPLAY/WAYLAND_DISPLAY vacíos y no se detectó X/Wayland local).", file=sys.stderr)
        return 3
    if free_mb < args.min_free_mb:
        print(f"ERROR: poco espacio libre en / ({free_mb} MB libres; mínimo {args.min_free_mb} MB). Libera espacio y reintenta.", file=sys.stderr)
        return 4
    if not MAIN.is_file():
        print(f"ERROR: no existe {MAIN}", file=sys.stderr)
        return 5

    # A partir de aquí sí se escriben log/PID: crear directorios solo al iniciar de verdad.
    make_dirs(data_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)

    cmd = [py, str(MAIN)]
    if args.demo:
        cmd.append("--demo")
    if args.canal:
        cmd += ["--canal", args.canal]
    if args.data_dir:
        cmd += ["--data-dir", args.data_dir]

    with open(log_path, "ab", buffering=0) as logf:
        header = f"\n=== start {datetime.now().isoformat(timespec='seconds')} · {' '.join(cmd)} · DISPLAY={display} ===\n"
        logf.write(header.encode("utf-8"))
        try:
            proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
                                    stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
        except Exception as exc:
            print(f"ERROR al lanzar el proceso: {exc}", file=sys.stderr)
            return 6
    pid_file.write_text(f"{proc.pid} {datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")

    deadline = time.time() + max(3, args.wait)
    saw_window = False
    while time.time() < deadline:
        code = proc.poll()
        if code is not None:
            try:
                pid_file.unlink(missing_ok=True)
            except Exception:
                pass
            print(f"ERROR: System terminó al arrancar (código {code}). Últimas líneas del log:", file=sys.stderr)
            print(tail_log(log_path), file=sys.stderr)
            return 7
        if not saw_window and window_count(env) > 0:
            saw_window = True
            if time.time() > deadline - max(3, args.wait) + 1.0:
                break
        time.sleep(0.25)

    code = proc.poll()
    if code is not None:
        print(f"ERROR: System terminó durante la verificación (código {code}). Log:\n{tail_log(log_path)}", file=sys.stderr)
        return 7
    print(f"STARTED pid={proc.pid} modo={'demo' if is_demo else 'canal real'} ventana={'si' if saw_window else 'no detectada'} "
          f"canal={channel_root} datos={data_dir} log={log_path}")
    if not saw_window:
        print("NOTA: el proceso está vivo pero wmctrl no detectó la ventana todavía (puede tardar unos segundos más). "
              "Revisa el log si no aparece.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())