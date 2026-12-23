"""Binding de C (ctypes) y respaldo en Python puro para cálculo de formas de onda.

La extensión `_native.c` se compila a `system_app/_native.so` con gcc (ver
`scripts/build_native.py`). Si no hay compilador o la carga falla, se usa una
implementación equivalente en Python para no romper la aplicación.

Benchmark reproducible: `python3 scripts/benchmark_system.py`.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import Iterable

PKG_DIR = Path(__file__).resolve().parent
C_SOURCE = PKG_DIR / "_native.c"
SO_PATH = PKG_DIR / "_native.so"

_BUILD_LOCK = threading.Lock()
_LOAD_ERROR = ""


def _compiler() -> str | None:
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return shutil.which(cand)
    return None


def build_native(force: bool = False, quiet: bool = True) -> dict:
    """Compila `_native.c` → `_native.so` si es necesario. Devuelve un dict de estado."""
    global _LOAD_ERROR
    with _BUILD_LOCK:
        need = force or not SO_PATH.is_file()
        if not need and C_SOURCE.is_file():
            need = C_SOURCE.stat().st_mtime > SO_PATH.stat().st_mtime
        if not need:
            return {"ok": True, "path": str(SO_PATH), "compiled": False, "compiler": None, "flags": ""}
        if not C_SOURCE.is_file():
            _LOAD_ERROR = f"no existe {C_SOURCE}"
            return {"ok": False, "error": _LOAD_ERROR}
        cc = _compiler()
        if not cc:
            _LOAD_ERROR = "no hay compilador C (gcc/cc/clang) en PATH"
            return {"ok": False, "error": _LOAD_ERROR}
        tmp = SO_PATH.with_suffix(".so.tmp")
        last_err = ""
        for flags in (["-O3", "-march=native", "-fPIC", "-shared"], ["-O3", "-fPIC", "-shared"]):
            cmd = [cc, *flags, "-o", str(tmp), str(C_SOURCE)]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
            if proc.returncode == 0 and tmp.is_file():
                os.replace(tmp, SO_PATH)
                _LOAD_ERROR = ""
                return {"ok": True, "path": str(SO_PATH), "compiled": True, "compiler": cc, "flags": " ".join(flags)}
            last_err = proc.stderr.strip()
            tmp.unlink(missing_ok=True)
        _LOAD_ERROR = last_err or "error desconocido de compilación"
        return {"ok": False, "error": _LOAD_ERROR}


@lru_cache(maxsize=1)
def _library():
    global _LOAD_ERROR
    if not SO_PATH.is_file() or (C_SOURCE.is_file() and C_SOURCE.stat().st_mtime > SO_PATH.stat().st_mtime):
        info = build_native(quiet=True)
        if not info.get("ok"):
            return None
    try:
        lib = ctypes.CDLL(str(SO_PATH))
        lib.meridiano_waveform_peaks_s16.argtypes = [
            ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t, ctypes.c_size_t,
            ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
        ]
        lib.meridiano_waveform_peaks_s16.restype = ctypes.c_int
        lib.meridiano_rms_s16.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t]
        lib.meridiano_rms_s16.restype = ctypes.c_double
        return lib
    except Exception as exc:  # pragma: no cover - depende del entorno
        _LOAD_ERROR = f"no se pudo cargar {SO_PATH.name}: {exc}"
        return None


def native_available() -> bool:
    """True si la extensión C compilada está cargada y usable."""
    return _library() is not None


def native_info() -> dict:
    lib = _library()
    return {
        "available": lib is not None,
        "library": str(SO_PATH) if lib is not None else None,
        "source": str(C_SOURCE),
        "error": _LOAD_ERROR or None,
        "compiler": _compiler(),
    }


def _as_int16_buffer(pcm: bytes | bytearray | memoryview):
    """Devuelve (buffer c_int16, nº de valores) sin alinear de más."""
    if isinstance(pcm, memoryview):
        pcm = pcm.tobytes()
    if not isinstance(pcm, (bytes, bytearray)):
        pcm = bytes(pcm)
    n = len(pcm) // 2
    if n == 0:
        return None, 0
    buf = (ctypes.c_int16 * n).from_buffer_copy(pcm[: n * 2])
    return buf, n


def waveform_peaks_python(pcm: bytes | bytearray | memoryview, buckets: int = 150,
                          channels: int = 1) -> list[float]:
    """Referencia en Python puro (misma semántica que la extensión C)."""
    if buckets <= 0:
        raise ValueError("buckets debe ser > 0")
    if isinstance(pcm, memoryview):
        raw = pcm.cast("h") if pcm.format == "h" else memoryview(pcm.tobytes()).cast("h")
    else:
        raw = memoryview(bytes(pcm)).cast("h")
    n = len(raw)
    if n == 0:
        return [0.0] * buckets
    peaks = [0.0] * buckets
    top = 0
    for b in range(buckets):
        start = (b * n) // buckets
        end = ((b + 1) * n) // buckets
        if end <= start:
            end = min(n, start + 1)
        m = 0
        for i in range(start, end):
            v = raw[i]
            if v < 0:
                v = -v
            if v > m:
                m = v
        peaks[b] = m
        if m > top:
            top = m
    if top > 0:
        inv = 1.0 / top
        peaks = [p * inv for p in peaks]
    return peaks


def waveform_peaks_s16(pcm: bytes | bytearray | memoryview, buckets: int = 150,
                       channels: int = 1, prefer_native: bool = True) -> list[float]:
    """Calcula la envolvente normalizada (0..1) de PCM s16le usando C si está disponible."""
    if buckets <= 0:
        raise ValueError("buckets debe ser > 0")
    if isinstance(pcm, memoryview):
        pcm = pcm.tobytes()
    elif not isinstance(pcm, (bytes, bytearray)):
        pcm = bytes(pcm)
    n = len(pcm) // 2
    if n == 0:
        return [0.0] * buckets
    lib = _library() if prefer_native else None
    if lib is None:
        return waveform_peaks_python(pcm, buckets, channels)
    buf = (ctypes.c_int16 * n).from_buffer_copy(pcm[: n * 2])
    out = (ctypes.c_double * buckets)()
    top = ctypes.c_double(0.0)
    rc = lib.meridiano_waveform_peaks_s16(buf, n, max(1, int(channels)), int(buckets), out, ctypes.byref(top))
    if rc != 0:
        return waveform_peaks_python(pcm, buckets, channels)
    return [float(out[i]) for i in range(buckets)]


def rms_s16(pcm: bytes | bytearray | memoryview) -> float:
    """RMS normalizado (0..1) de PCM s16; usa C si está disponible."""
    if isinstance(pcm, memoryview):
        pcm = pcm.tobytes()
    elif not isinstance(pcm, (bytes, bytearray)):
        pcm = bytes(pcm)
    n = len(pcm) // 2
    if n == 0:
        return 0.0
    lib = _library()
    if lib is not None:
        buf = (ctypes.c_int16 * n).from_buffer_copy(pcm[: n * 2])
        return float(lib.meridiano_rms_s16(buf, n))
    vals = memoryview(pcm[: n * 2]).cast("h")
    acc = 0.0
    for v in vals:
        acc += float(v) * float(v)
    return (acc / n) ** 0.5 / 32768.0