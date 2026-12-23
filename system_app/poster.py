"""Extracción de pósters de video con caché local (ffmpeg)."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def clip_poster(service, rel_path: str, abs_path: str, duration_s: float | None = None,
                width: int = 960) -> Path | None:
    p = Path(abs_path)
    if not p.is_file():
        return None
    thumbs = service.data_dir / "thumbs"
    thumbs.mkdir(parents=True, exist_ok=True)
    try:
        st = p.stat()
        raw = f"{rel_path}|{st.st_mtime_ns}|{st.st_size}|{width}"
        key = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]
        out = thumbs / f"{key}.jpg"
        if out.is_file() and out.stat().st_size > 0:
            return out
        ts = 0.8
        if duration_s and duration_s > 4:
            ts = min(2.0, duration_s * 0.2)
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(p), "-frames:v", "1",
             "-vf", f"scale={width}:-2", "-q:v", "4", "-y", str(out)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
        )
        if proc.returncode == 0 and out.is_file() and out.stat().st_size > 0:
            return out
    except Exception:
        return None
    return None
