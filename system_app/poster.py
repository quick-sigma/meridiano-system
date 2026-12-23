"""Extracción de pósters de video con caché local (ffmpeg)."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def clip_poster_target(service, rel_path: str, abs_path: str, width: int = 960) -> Path | None:
    """Ruta determinista del póster en caché (sin ejecutar ffmpeg)."""
    p = Path(abs_path)
    if not p.is_file():
        return None
    try:
        thumbs = service.data_dir / "thumbs"
        st = p.stat()
        raw = f"{rel_path}|{st.st_mtime_ns}|{st.st_size}|{width}"
        key = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]
        return thumbs / f"{key}.jpg"
    except OSError:
        return None


def clip_poster_path(service, rel_path: str, abs_path: str, width: int = 960) -> Path | None:
    """Devuelve el póster ya cacheado o None si todavía hay que extraerlo."""
    out = clip_poster_target(service, rel_path, abs_path, width)
    if out is not None and out.is_file() and out.stat().st_size > 0:
        return out
    return None


def clip_poster(service, rel_path: str, abs_path: str, duration_s: float | None = None,
                width: int = 960) -> Path | None:
    """Obtiene (o extrae con ffmpeg) el póster del video. Seguro para ejecutar en un hilo."""
    out = clip_poster_target(service, rel_path, abs_path, width)
    if out is None:
        return None
    if out.is_file() and out.stat().st_size > 0:
        return out
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        ts = 0.8
        if duration_s and duration_s > 4:
            ts = min(2.0, duration_s * 0.2)
        tmp = out.with_name(out.stem + f".{id(out)}.tmp.jpg")
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(abs_path), "-frames:v", "1",
             "-vf", f"scale={width}:-2", "-q:v", "4", "-y", str(tmp)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
        )
        if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(out)
            return out
        tmp.unlink(missing_ok=True)
    except Exception:
        return None
    return None
