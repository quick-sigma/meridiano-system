"""Indexación de los activos reales del canal hacia SQLite.

El canal en disco sigue siendo la fuente de verdad de los archivos. Este módulo
lee `Documentales/`, `Videos/`, `Imagenes/`, `Musica/`, `Brand/` y `memory/`,
extrae metadatos (ffprobe, sidecars TASL, manifiestos TTS, FUENTES.md) y los
sincroniza con SQLite conservando los overrides manuales del usuario.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .db import Store

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus"}

STATUS_PUBLISHED = "Publicado"
STATUS_SCHEDULED = "Programado"
STATUS_READY = "Listo para publicar"
STATUS_EXPORTED = "Exportado"
STATUS_PRODUCTION = "En producción"


# --------------------------------------------------------------------------- utils
def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", strip_accents(text).lower()).strip()


def clean_md(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "").replace("__", "").replace("`", "").replace("*", "")
    return re.sub(r"\s+", " ", text).strip()


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = max(0, int(round(float(seconds))))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def human_size(size: int | float | None) -> str:
    if not size:
        return "—"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def iso_from_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def date_from_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def extract_urls(text: str) -> list[str]:
    urls = re.findall(r"https?://[^\s|<>\"'\]]+", text or "")
    cleaned = []
    for u in urls:
        u = u.rstrip(".,;:)")
        # conservar paréntesis balanceados en URLs de Wikipedia
        while u.endswith(")") and u.count("(") < u.count(")"):
            u = u[:-1]
        if u not in cleaned:
            cleaned.append(u)
    return cleaned


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def read_json(path: Path, default=None):
    try:
        return json.loads(read_text(path))
    except Exception:
        return default


# ------------------------------------------------------------------- info sidecar
_INFO_KEYS = {
    "titulo": "title", "autor": "creator", "fuente": "source", "licencia": "license",
    "fecha de consulta": "date", "tipo": "type", "episodio": "episode", "cambios": "changes",
    "comprobante": "receipt", "cita sugerida": "attribution_text", "credito en pantalla": "credit_line",
    "descripcion": "description",
}


def parse_info_txt(path: Path) -> dict:
    out: dict[str, str] = {}
    for raw in read_text(path).splitlines():
        line = raw.strip()
        if not line or line.startswith("===") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        mapped = _INFO_KEYS.get(norm_key(key))
        if mapped and value.strip():
            out[mapped] = value.strip()
    return out


# ------------------------------------------------------------------------- ffprobe
def _parse_fps(raw: str | None) -> float | None:
    if not raw or raw in ("0/0", "N/A"):
        return None
    try:
        if "/" in raw:
            a, b = raw.split("/", 1)
            return round(float(a) / float(b), 3) if float(b) else None
        return round(float(raw), 3)
    except (ValueError, ZeroDivisionError):
        return None


def ffprobe_media(path: Path) -> dict:
    media: dict[str, Any] = {
        "duration_s": None, "width": None, "height": None, "fps": None,
        "video_codec": None, "audio_codec": None, "sample_rate": None, "channels": None,
        "bitrate_kbps": None, "size_bytes": None, "container": path.suffix.lstrip(".").upper(),
        "pix_fmt": None, "created_at": None,
    }
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25,
        )
        if proc.returncode != 0:
            return media
        info = json.loads(proc.stdout.decode("utf-8", "replace") or "{}")
    except Exception:
        return media
    fmt = info.get("format") or {}
    streams = info.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    try:
        media["duration_s"] = round(float(fmt.get("duration")), 3) if fmt.get("duration") else None
    except (TypeError, ValueError):
        pass
    if fmt.get("size"):
        try:
            media["size_bytes"] = int(fmt["size"])
        except (TypeError, ValueError):
            pass
    if fmt.get("bit_rate"):
        try:
            media["bitrate_kbps"] = round(int(fmt["bit_rate"]) / 1000)
        except (TypeError, ValueError):
            pass
    if fmt.get("format_name"):
        media["container"] = fmt["format_name"].split(",")[0].upper()
    tags = fmt.get("tags") or {}
    if tags.get("creation_time"):
        media["created_at"] = str(tags["creation_time"])
    if v:
        media["width"] = v.get("width")
        media["height"] = v.get("height")
        media["fps"] = _parse_fps(v.get("avg_frame_rate") or v.get("r_frame_rate"))
        media["video_codec"] = v.get("codec_name")
        media["pix_fmt"] = v.get("pix_fmt")
    if a:
        media["audio_codec"] = a.get("codec_name")
        try:
            media["sample_rate"] = int(a["sample_rate"]) if a.get("sample_rate") else None
        except (TypeError, ValueError):
            pass
        media["channels"] = a.get("channels")
    return media


def _probe_cached(path: Path, rel: str, cache: dict, dirty: list[str]) -> dict:
    try:
        st = path.stat()
    except OSError:
        return {}
    entry = cache.get(rel)
    if entry and entry.get("mtime_ns") == st.st_mtime_ns and entry.get("size") == st.st_size:
        return entry.get("probe", {})
    probe = ffprobe_media(path)
    cache[rel] = {"mtime_ns": st.st_mtime_ns, "size": st.st_size, "probe": probe}
    dirty.append(rel)
    return probe


def load_probe_cache(data_dir: Path) -> dict:
    return read_json(data_dir / "cache" / "media_probe.json", {}) or {}


def save_probe_cache(data_dir: Path, cache: dict) -> None:
    p = data_dir / "cache" / "media_probe.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


# ----------------------------------------------------------------------- projects
def _extrair_proyecto(ep_dir: Path) -> dict:
    ep_json = read_json(ep_dir / "proyecto.json", {}) or {}
    beats = read_json(ep_dir / "beats_es.json", {}) or {}
    m = re.match(r"(\d+)", ep_dir.name)
    raw_ep = str(ep_json.get("episode") or beats.get("episode") or (m.group(1) if m else ""))
    digits = re.sub(r"\D", "", raw_ep) or (m.group(1) if m else "0")
    ep_num = digits.zfill(2)
    pid = f"ep{ep_num}"
    title = ep_json.get("title") or beats.get("title") or ""
    if not title:
        m2 = re.match(r"\d+[_-](.+)", ep_dir.name)
        title = (m2.group(1) if m2 else ep_dir.name).replace("_", " ").strip().title()
    subtitle = ep_json.get("subtitle") or beats.get("subtitle") or ""
    guion_es = read_text(ep_dir / "GUION_ES.md")
    qmatch = re.search(r"Pregunta espec[ií]fica:?\**\s*([^\n]+)", guion_es)
    question = ep_json.get("question") or (qmatch.group(1).strip().strip("*") if qmatch else "")
    chapters = []
    for ch in beats.get("chapters", []) or []:
        chapters.append({
            "id": ch.get("id"), "title": ch.get("title"), "subtitle": ch.get("subtitle", ""),
            "question": ch.get("question", ""), "mood": ch.get("mood", ""),
            "start": ch.get("start", ""), "end": ch.get("end", ""),
            "start_s": ch.get("start_s"), "end_s": ch.get("end_s"),
            "words": ch.get("words"), "n_beats": len(ch.get("beats") or []),
        })
    if (not question or "[COMPLETAR]" in question.upper()) and chapters:
        question = chapters[0].get("question", "") or question

    readme_path = ep_dir / "README.md"
    readme = read_text(readme_path)
    # Descripción breve y estable: metadato explícito, párrafo narrativo del README
    # (evitando listas/estado) o síntesis de capítulos.
    desc = ep_json.get("description", "")
    if not desc:
        for block in re.split(r"\n\s*\n", readme):
            b = block.strip()
            if not b or b.startswith(("#", "**", "-", "|", ">", "1.", "2.")):
                continue
            candidate = clean_md(" ".join(b.split()))
            if 50 <= len(candidate) <= 600:
                desc = candidate
                break
    if not desc:
        if chapters:
            desc = "Documental en {} capítulos: {}. {}".format(
                len(chapters), " · ".join(c.get("title", "") for c in chapters if c.get("title")),
                subtitle or "",
            ).strip()
        else:
            desc = subtitle or question
    desc = re.sub(r"\s+", " ", desc)[:420]

    # Estado editorial inferido de los artefactos reales del episodio.
    upload_pending = (ep_dir / "UPLOAD_PENDING.md").exists()
    exports_dir = ep_dir / "export"
    export_videos = []
    if exports_dir.is_dir():
        for f in sorted(exports_dir.iterdir()):
            if f.suffix.lower() in VIDEO_EXT:
                export_videos.append(f)
    valid_exports = [f for f in export_videos if f.exists()]
    low_readme = readme.lower()
    status = ep_json.get("status")
    if not status:
        if valid_exports:
            if upload_pending:
                status = STATUS_READY
            elif "programad" in low_readme:
                status = STATUS_SCHEDULED
            elif "publicad" in low_readme:
                status = STATUS_PUBLISHED
            else:
                status = STATUS_EXPORTED
        else:
            status = STATUS_PRODUCTION

    urls = ep_json.get("youtube_urls") or []
    if not urls:
        for src in (readme, read_text(exports_dir / "YOUTUBE_DESCRIPCION.md")):
            for u in re.findall(r"https?://(?:youtu\.be/|(?:www\.)?youtube\.com/)[^\s)<>|]+", src):
                u = u.rstrip(".,;")
                if u not in urls:
                    urls.append(u)
    youtube_url = ep_json.get("youtube_url") or (urls[0] if urls else "")

    thumb = ""
    thumb_candidates = [
        ep_json.get("thumbnail", ""),
        "export/miniatura_1280x720.png", "miniatura_1280x720.png",
        "miniatura_v2_A_1280x720.png", "miniatura_v2_B_1280x720.png",
        "assets/portada.png", "miniatura_v1_1280x720.png",
    ]
    for cand in thumb_candidates:
        if not cand:
            continue
        p = ep_dir / cand
        if p.is_file():
            thumb = p.relative_to(ep_dir.parent.parent).as_posix()
            break
    if not thumb:
        pngs = sorted(list((ep_dir / "assets").glob("*.png")) + list(ep_dir.glob("*.png")))
        for p in pngs:
            if not p.name.startswith("_mini"):
                thumb = p.relative_to(ep_dir.parent.parent).as_posix()
                break

    scripts = []
    for key, label in [
        ("GUION_LITERARIO_ES.md", "Guión literario · ES"),
        ("GUION_ES.md", "Esquema · ES"),
        ("GUION_EN.md", "Guión · EN"),
        ("GUION_LITERARIO_EN.md", "Guión literario · EN"),
        ("GUION_EN_LITERARIO.md", "Guión literario · EN"),
    ]:
        p = ep_dir / key
        if p.is_file():
            scripts.append({"key": key, "label": label, "rel_path": p.relative_to(ep_dir.parent.parent).as_posix(),
                            "filename": key, "words": len(read_text(p).split())})
    if not scripts:
        for p in sorted(ep_dir.glob("GUION*.md")):
            scripts.append({"key": p.name, "label": p.stem.replace("_", " ").title(),
                            "rel_path": p.relative_to(ep_dir.parent.parent).as_posix(),
                            "filename": p.name, "words": len(read_text(p).split())})

    video_candidates = []
    for f in export_videos:
        short_label = "Video completo" if ("YouTube" in f.name or "final" in f.name) else f.stem
        video_candidates.append({"label": short_label,
                                 "rel_path": f.relative_to(ep_dir.parent.parent).as_posix(),
                                 "exists": f.exists(), "group": "export", "filename": f.name})
    shorts_dir = ep_dir / "shorts"
    if shorts_dir.is_dir():
        for i, f in enumerate(sorted(shorts_dir.glob("*.mp4"))):
            if f.is_file():
                pretty = re.sub(r"^ep\d+_short_\d+_", "", f.stem, flags=re.IGNORECASE).replace("_", " ")
                label = f"Short {i + 1:02d} · {pretty}"
                video_candidates.append({"label": label, "rel_path": f.relative_to(ep_dir.parent.parent).as_posix(),
                                         "exists": True, "group": "short", "filename": f.name})

    export_video_rel = ""
    for cand in video_candidates:
        if cand["group"] == "export" and cand["exists"]:
            export_video_rel = cand["rel_path"]
            break

    return {
        "id": pid, "episode": ep_num, "slug": ep_dir.name, "dir_rel": ep_dir.relative_to(ep_dir.parent.parent).as_posix(),
        "title": title, "subtitle": subtitle, "question": question or "Pregunta por definir",
        "description": desc, "status": status, "youtube_url": youtube_url, "youtube_urls": urls[:5],
        "thumbnail": thumb, "export_video": export_video_rel, "video_candidates": video_candidates,
        "scripts": scripts, "chapters": chapters,
        "language": beats.get("language", "es"), "voice": beats.get("voice", "El Cronista"),
        "version": beats.get("version", ""), "total_words": beats.get("total_words"),
        "estimated_duration_s": beats.get("estimated_duration_s"),
        "estimated_duration": beats.get("estimated_duration", ""),
        "n_chapters": len(chapters), "mood": (chapters[0].get("mood") if chapters else ""),
        "readme_rel": readme_path.relative_to(ep_dir.parent.parent).as_posix() if readme_path.exists() else "",
    }


def list_episode_dirs(root: Path) -> list[Path]:
    docs = root / "Documentales"
    if not docs.is_dir():
        return []
    out = []
    for d in sorted(docs.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        if (d / "beats_es.json").exists() or (d / "GUION_ES.md").exists() or (d / "proyecto.json").exists() or list(d.glob("GUION*.md")):
            out.append(d)
    return out


# --------------------------------------------------------------------------- clips
def _own_description(stem: str) -> str:
    s = re.sub(r"^ep\d+_(anim_)?(gfx_)?", "", stem)
    parts = s.split("_")
    chapter = ""
    for p in parts:
        if re.match(r"^c\d+$", p):
            chapter = f" · Capítulo {p[1:]}"
    tipo = "Animación gráfica propia" if "gfx" in stem or "anim" in stem else "Clip de creación propia"
    return f"{tipo}{chapter}. Generado para el documental; sin material externo."


def scan_clips(root: Path, ep_dir: Path, project: dict, cache: dict, data_dir: Path,
               progress: Callable[[str], None] | None = None) -> list[dict]:
    pid = project["id"]
    ep_name = ep_dir.name
    dirs = [root / "Videos" / ep_name, root / "Imagenes" / ep_name]
    files: list[Path] = []
    for base in dirs:
        if base.is_dir():
            for f in sorted(base.rglob("*")):
                if f.suffix.lower() in VIDEO_EXT and f.is_file() and f.stat().st_size > 0:
                    files.append(f)
    # probe en paralelo solo para los que no están en caché
    dirty: list[str] = []
    rel_map = {f: f.relative_to(root).as_posix() for f in files}
    pending = []
    for f in files:
        rel = rel_map[f]
        st = f.stat()
        entry = cache.get(rel)
        if not (entry and entry.get("mtime_ns") == st.st_mtime_ns and entry.get("size") == st.st_size):
            pending.append((f, rel))
    if pending:
        if progress:
            progress(f"Analizando {len(pending)} clips de video…")
        def work(item):
            f, rel = item
            st = f.stat()
            return rel, st.st_mtime_ns, st.st_size, ffprobe_media(f)
        with ThreadPoolExecutor(max_workers=min(8, (os.cpu_count() or 4))) as pool:
            for rel, mtime_ns, size, probe in pool.map(work, pending):
                cache[rel] = {"mtime_ns": mtime_ns, "size": size, "probe": probe}
                dirty.append(rel)

    assets = []
    for f in files:
        rel = rel_map[f]
        probe = (cache.get(rel) or {}).get("probe", {})
        st = f.stat()
        sidecar = f.with_name(f.name + ".info.txt")
        info = parse_info_txt(sidecar) if sidecar.exists() else {}
        in_images = rel.startswith("Imagenes/")
        is_own = (not info) or ("meridiano" in norm_key(info.get("creator", "")))
        stem = f.stem
        if is_own:
            origin = "own"
            origin_label = "Creación propia"
            chapter = ""
            m = re.search(r"_c(\d+)_", stem)
            if m:
                chapter = f"Capítulo {m.group(1)}"
            title = _own_description(stem)
            creator = "MERIDIANO"
            source = "Producción propia"
            license_ = "© MERIDIANO · uso propio"
            date = date_from_ts(st.st_mtime)
            description = _own_description(stem) + (f" ({chapter})" if chapter and chapter not in _own_description(stem) else "")
            attribution = "Creación propia de MERIDIANO"
            credit_line = "MERIDIANO"
            changes = ""
            receipt = ""
        else:
            origin = "archive" if in_images else "external"
            origin_label = "Archivo · imagen animada" if in_images else "Material externo"
            title = info.get("title") or stem.replace("_", " ")
            creator = info.get("creator", "—")
            source = info.get("source", "")
            license_ = info.get("license", "—")
            date = info.get("date") or date_from_ts(st.st_mtime)
            description = info.get("description") or ""
            attribution = info.get("attribution_text", "")
            credit_line = info.get("credit_line", "")
            changes = info.get("changes", "")
            receipt = info.get("receipt", "")
        duration = probe.get("duration_s")
        width, height = probe.get("width"), probe.get("height")
        fps = probe.get("fps")
        vcodec = probe.get("video_codec") or "—"
        acodec = probe.get("audio_codec") or "sin audio"
        parts = [f.suffix.lstrip(".").upper()]
        if width and height:
            parts.append(f"{width}×{height}")
        if fps:
            parts.append(f"{fps:g} fps")
        parts.append(vcodec.upper())
        if probe.get("audio_codec"):
            parts.append("+" + probe["audio_codec"].upper())
        format_summary = " · ".join(parts)
        media = dict(probe)
        media["size_bytes"] = media.get("size_bytes") or st.st_size
        media["size_human"] = human_size(media["size_bytes"])
        media["duration"] = fmt_duration(duration)
        media["created_at"] = media.get("created_at") or iso_from_ts(st.st_mtime)
        assets.append({
            "id": f"{pid}:clip:{rel}", "project_id": pid, "kind": "clip", "rel_path": rel,
            "abs_path": str(f), "title": title, "subtitle": credit_line or origin_label,
            "creator": creator, "source": source, "license": license_, "date": date,
            "description": description, "notes": "", "attribution_text": attribution,
            "credit_line": credit_line, "changes": changes, "receipt": receipt,
            "origin": origin, "origin_label": origin_label, "chapter_hint": chapter if is_own else "",
            "media": media, "format_summary": format_summary, "extension": f.suffix.lstrip(".").lower(),
            "sidecar": sidecar.relative_to(root).as_posix() if sidecar.exists() else "",
            "is_own": is_own, "source_name": "Imagen" if in_images else "Video",
        })
    return assets


# --------------------------------------------------------------------------- voice
def scan_voice(root: Path, ep_dir: Path, project: dict, beats_data: dict) -> list[dict]:
    pid = project["id"]
    voz_dir = ep_dir / "audio" / "voz"
    if not voz_dir.is_dir():
        return []
    chapter_titles = {c.get("id"): c.get("title", "") for c in (beats_data.get("chapters") or [])}
    manifest = read_json(voz_dir / f"voz_{pid.replace('ep', 'ep')}_manifest.json", {}) or {}
    # el nombre real puede ser voz_ep01_manifest.json / voz_ep02_manifest.json...
    manifests = sorted(voz_dir.glob("*manifest*.json"))
    manifest_beats = {}
    for mf in manifests:
        data = read_json(mf, {}) or {}
        for b in data.get("beats", []) or []:
            if b.get("id"):
                manifest_beats[b["id"]] = b
    assets = []
    for wav in sorted(voz_dir.rglob("*.wav")):
        if not wav.is_file() or wav.stat().st_size == 0:
            continue
        side = wav.with_suffix(".json")
        meta = read_json(side, {}) or {}
        beat_id = meta.get("id") or wav.stem
        mb = manifest_beats.get(beat_id, {})
        dur = meta.get("dur") or mb.get("dur")
        sr = meta.get("sr") or mb.get("sr")
        channels = 1
        sampwidth = 2
        size_bytes = wav.stat().st_size
        try:
            with wave.open(str(wav), "rb") as wf:
                channels = wf.getnchannels()
                sr = sr or wf.getframerate()
                sampwidth = wf.getsampwidth()
                if not dur and wf.getframerate():
                    dur = round(wf.getnframes() / wf.getframerate(), 3)
        except Exception:
            pass
        chapter = meta.get("chapter") or mb.get("chapter") or ""
        chap_title = meta.get("chapter_title") or chapter_titles.get(chapter, "")
        words = meta.get("words") or mb.get("words")
        wps = meta.get("wps") or mb.get("wps")
        text = meta.get("text", "")
        rel = wav.relative_to(root).as_posix()
        media = {
            "duration_s": dur, "duration": fmt_duration(dur), "sample_rate": sr, "channels": channels,
            "sample_width": sampwidth, "bitrate_kbps": round((sr or 0) * channels * sampwidth * 8 / 1000) if sr else None,
            "size_bytes": size_bytes, "size_human": human_size(size_bytes),
            "audio_codec": "pcm_s16le" if sampwidth == 2 else f"pcm_{sampwidth * 8}", "container": "WAV",
            "created_at": iso_from_ts(wav.stat().st_mtime),
        }
        assets.append({
            "id": f"{pid}:voice:{rel}", "project_id": pid, "kind": "voice", "rel_path": rel,
            "abs_path": str(wav), "title": f"{beat_id} · {chap_title}" if chap_title else beat_id,
            "beat_id": beat_id, "chapter": chapter, "chapter_title": chap_title,
            "text": text, "tts_text": meta.get("tts_text") or text,
            "n_chunks": meta.get("n_chunks") or mb.get("n_chunks") or (len(meta.get("chunks") or []) or None),
            "words": words, "wps": wps, "word_rate": f"{wps:.2f} palabras/s" if isinstance(wps, (int, float)) else "—",
            "creator": "El Cronista · voz sintética Qwen3-TTS", "tts_voice": meta.get("voice") or mb.get("voice") or "canal-v1",
            "engine": meta.get("engine") or "Qwen3-TTS", "temp": meta.get("temp") or mb.get("temp"),
            "gen_s": meta.get("gen_s"), "source": "Qwen3-TTS (faster-qwen3-tts)",
            "license": "Voz sintética original · modelo Apache-2.0",
            "date": date_from_ts(wav.stat().st_mtime), "description": text[:260],
            "notes": "", "media": media, "language": "es" if not any(k in meta.get("voice", "").lower() for k in ("en",)) else "es",
            "has_sidecar": side.exists(),
        })
    assets.sort(key=lambda a: (a.get("chapter") or "", a.get("beat_id") or ""))
    return assets


# --------------------------------------------------------------------------- music
def _parse_licencias(root: Path) -> dict[str, dict]:
    path = root / "Musica" / "LICENCIAS.md"
    out: dict[str, dict] = {}
    if not path.is_file():
        return out
    lines = read_text(path).splitlines()
    for i, line in enumerate(lines):
        if not line.strip().startswith("|") or i + 1 >= len(lines) or not re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            continue
        headers = [norm_key(c) for c in line.strip().strip("|").split("|")]
        for row in lines[i + 2:]:
            if not row.strip().startswith("|"):
                break
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(cells) < len(headers):
                cells += [""] * (len(headers) - len(cells))
            rec = dict(zip(headers, cells))
            archivo = rec.get("archivo", "")
            if not archivo:
                continue
            out[archivo] = {"mood": rec.get("mood", ""), "episodes": rec.get("episodios", ""),
                            "license": rec.get("licencia", ""), "title": rec.get("titulo", ""),
                            "author": rec.get("autor", ""), "url": rec.get("fuente url", "") or rec.get("fuente url".replace(" ", " / "), "")}
        break_after = False
        _ = break_after
    return out


def _parse_timecode(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return 0.0
    try:
        parts = [float(p) for p in text.split(":")]
    except ValueError:
        return 0.0
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def _cargar_cues(ep_dir: Path) -> list[dict]:
    """Carga y normaliza cues de música de cualquiera de los formatos del canal.

    Salida: [{track, file, start_s, dur_s, src_s, start, dur}]
    """
    raw: list = []
    for rel in ("filmcraft/music_cues_resolved.json", "music_cues.json", "filmcraft/music_cues.json"):
        p = ep_dir / rel
        if not p.is_file():
            continue
        data = read_json(p, [])
        if isinstance(data, dict):
            versions = data.get("versions")
            if isinstance(versions, dict):
                es = versions.get("es") or next(iter(versions.values()), {})
                data = (es.get("cues") if isinstance(es, dict) else None) or []
            else:
                data = data.get("cues") or data.get("tracks") or []
        if isinstance(data, list) and data:
            raw = data
            break
    out = []
    for c in raw:
        if not isinstance(c, dict):
            continue
        file_rel = c.get("file") or c.get("path") or ""
        track = c.get("track") or ""
        if not track and file_rel:
            parts = Path(file_rel).parts
            track = parts[1] if len(parts) > 1 and parts[0].lower() == "musica" else Path(file_rel).stem
        if "start_s" in c:
            start_s = float(c.get("start_s") or 0)
        elif "start" in c:
            start_s = _parse_timecode(c.get("start"))
        else:
            start_s = 0.0
        if "dur_s" in c:
            dur_s = float(c.get("dur_s") or 0)
        elif "dur" in c:
            dur_s = _parse_timecode(c.get("dur"))
        elif "end" in c:
            dur_s = max(0.0, _parse_timecode(c.get("end")) - start_s)
        else:
            dur_s = 0.0
        out.append({
            "track": str(track), "file": str(file_rel), "start_s": start_s, "dur_s": dur_s,
            "src_s": float(c.get("src") or c.get("src_s") or 0),
            "start": fmt_duration(start_s), "dur": fmt_duration(dur_s),
        })
    return out


def scan_music(root: Path, ep_dir: Path, project: dict, cache: dict) -> list[dict]:
    pid = project["id"]
    mus_dir = root / "Musica"
    if not mus_dir.is_dir():
        return []
    lic = _parse_licencias(root)
    cues = _cargar_cues(ep_dir)
    cues_by_track: dict[str, list[dict]] = {}
    for c in cues:
        key = norm_key(str(c.get("track", "")))
        cues_by_track.setdefault(key, []).append(c)
    assets = []
    for f in sorted(mus_dir.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in AUDIO_EXT:
            continue
        rel = f.relative_to(root).as_posix()
        side = f.with_name(f.name + ".info.txt")
        info = parse_info_txt(side) if side.exists() else {}
        lrow = lic.get(rel, {})
        mood = lrow.get("mood") or f.parent.name
        title = lrow.get("title") or info.get("title") or f.stem.replace("_", " ")
        creator = lrow.get("author") or info.get("creator") or "—"
        # probe con caché
        dirty: list[str] = []
        probe = _probe_cached(f, rel, cache, dirty)
        media = dict(probe or {})
        st = f.stat()
        media["size_bytes"] = media.get("size_bytes") or st.st_size
        media["size_human"] = human_size(media["size_bytes"])
        media["duration"] = fmt_duration(media.get("duration_s"))
        media["created_at"] = media.get("created_at") or iso_from_ts(st.st_mtime)
        # cues del episodio asociados al mood / track / archivo
        candidate_keys = {norm_key(mood), norm_key(title), norm_key(f.stem)}
        used_cues = []
        for c in cues:
            ck = norm_key(c.get("track", ""))
            cfile = str(c.get("file", ""))
            if (ck and any(ck == cand or (len(ck) > 4 and (ck in cand or cand in ck)) for cand in candidate_keys if cand)
                    or (cfile and (cfile == rel or Path(cfile).name == f.name))):
                used_cues.append(c)
        breakdown = []
        total_cue_s = 0.0
        for c in sorted(used_cues, key=lambda x: float(x.get("start_s", 0))):
            dur = float(c.get("dur_s", 0) or 0)
            total_cue_s += dur
            breakdown.append({"start_s": float(c.get("start_s", 0) or 0), "start": fmt_duration(c.get("start_s", 0)),
                              "dur_s": dur, "dur": fmt_duration(dur), "src_s": float(c.get("src_s", 0) or 0)})
        license_ = lrow.get("license") or info.get("license") or "—"
        ep_usage = lrow.get("episodes", "")
        description = f"Música para el mood «{mood}». {ep_usage + ' · ' if ep_usage else ''}{'Usada en este episodio.' if used_cues else 'Disponible en la biblioteca del canal.'}"
        assets.append({
            "id": f"{pid}:music:{rel}", "project_id": pid, "kind": "music", "rel_path": rel,
            "abs_path": str(f), "title": title, "creator": creator, "source": info.get("source") or lrow.get("url", ""),
            "license": license_, "date": info.get("date") or date_from_ts(st.st_mtime), "mood": mood,
            "episodes": ep_usage, "description": description, "notes": "",
            "attribution_text": info.get("attribution_text") or f"«{title}» por {creator} — {license_}",
            "credit_line": info.get("credit_line") or f"{creator} — {title}",
            "changes": info.get("changes", ""), "receipt": info.get("receipt", ""),
            "media": media, "format_summary": f"{f.suffix.lstrip('.').upper()} · {media.get('duration', '—')} · {media.get('sample_rate') or '—'} Hz",
            "used_in_project": bool(used_cues), "n_cues": len(used_cues), "cue_total_s": round(total_cue_s, 1),
            "cues": breakdown, "is_audio": True,
        })
    assets.sort(key=lambda a: (not a["used_in_project"], a.get("mood", ""), a["title"].lower()))
    return assets


# -------------------------------------------------------------------------- papers
def _split_md_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    # respetar | escapados
    parts = re.split(r"(?<!\\)\|", s)
    return [p.strip().replace("\\|", "|") for p in parts]


def _norm_level(raw: str) -> str:
    r = norm_key(raw)
    if not r:
        return "—"
    if r in ("a", "alto", "alta", "primaria", "oficial", "fuente primaria") or r.startswith("alto") or r.startswith("alta"):
        return "A"
    if r in ("b", "medio", "media", "academica", "revision academica") or r.startswith("media") or r.startswith("medio") or r.startswith("academic"):
        return "B"
    if r in ("c", "bajo", "baja", "prensa", "contexto") or r.startswith("baja") or r.startswith("bajo") or r.startswith("prensa"):
        return "C"
    return raw.strip()[:12]


def _match_pdfs(ep_dir: Path, root: Path) -> list[str]:
    pdfs = []
    for p in ep_dir.rglob("*.pdf"):
        if p.is_file():
            try:
                pdfs.append(p.relative_to(root).as_posix())
            except ValueError:
                pass
    return pdfs


def _best_pdf(title: str, annotation: str, pdfs: list[str]) -> str:
    if not pdfs:
        return ""
    words = {w for w in re.findall(r"[a-z0-9]{4,}", norm_key(title + " " + annotation))}
    best, score = "", 0
    for rel in pdfs:
        stem_words = set(re.findall(r"[a-z0-9]{4,}", norm_key(Path(rel).stem)))
        overlap = len(words & stem_words)
        if overlap > score:
            best, score = rel, overlap
    return best if score >= 1 else ""


def parse_fuentes(path: Path) -> list[dict]:
    """Parsea todas las tablas markdown de FUENTES.md con columnas heterogéneas."""
    lines = read_text(path).splitlines()
    section = ""
    entries: list[dict] = []
    i = 0
    idx = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#"):
            section = re.sub(r"^#+\s*", "", line).strip()
        is_header = (line.strip().startswith("|") and i + 1 < len(lines)
                     and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]))
        if not is_header:
            i += 1
            continue
        headers = _split_md_row(line)
        hn = [norm_key(h) for h in headers]
        i += 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = _split_md_row(lines[i])
            if len(cells) < len(headers):
                cells += [""] * (len(headers) - len(cells))
            rec = {}
            for h, c in zip(hn, cells):
                rec[h] = c
            if not any(cells):
                i += 1
                continue
            def col(*names: str) -> str:
                for n in names:
                    if n in rec and rec[n].strip():
                        return rec[n].strip()
                for h, c in rec.items():
                    if any(n in h for n in names) and c.strip():
                        return c.strip()
                return ""
            code = ""
            for hk, hv in rec.items():
                if hk in ("#", "n", "nº", "no", "codigo", "code", "id", "ref", "código") and hv.strip():
                    code = hv.strip()
                    break
            # título / fuente
            title_col = col("fuente", "obra", "paper", "referencia", "documento", "titulo")
            claim_col = col("datos que sostiene", "dato afirmacion", "dato narrado", "dato", "afirmacion", "uso")
            value_col = col("valor narrado", "valor", "cita")
            url_col = col("url", "enlace", "link")
            cons_col = col("consulta", "fecha")
            level_col = col("nivel", "confianza")
            extra = {}
            known = set()
            for h, c in rec.items():
                if h in (title_col, claim_col, value_col, url_col, level_col, cons_col) or (code and c == code):
                    continue
                if any(k in h for k in ("dato", "fuente", "url", "nivel", "confianza", "valor", "consulta", "codigo", "uso")):
                    continue
                if c.strip():
                    extra[h] = clean_md(c)
            all_text = " · ".join(cells)
            urls = extract_urls(url_col if url_col else all_text)
            # si hay columna URL, extraer solo de ella primero; si viene vacía, de todas.
            if not urls:
                urls = extract_urls(all_text)
            if title_col and norm_key(title_col) in ("fuente",) and claim_col:
                title_raw = title_col
                annotation = claim_col
            elif title_col:
                title_raw = title_col
                annotation = claim_col
            else:
                title_raw = claim_col or "Fuente sin título"
                annotation = ""
            if claim_col and title_raw == claim_col:
                annotation = ""
            # quitar URLs embebidas del título si son ruido
            title = clean_md(title_raw)
            if urls:
                for u in urls:
                    if len(u) > 24 and u in title:
                        title = title.replace(u, "").strip(" —-·,;")
            ann_parts = []
            if annotation:
                ann_parts.append(clean_md(annotation))
            if value_col and norm_key(value_col) != norm_key(annotation) and value_col != claim_col:
                # en EP02, value_col es la columna "Valor narrado" (la fila claim_col trae el dato)
                v = clean_md(value_col)
                if v and v not in " ".join(ann_parts):
                    ann_parts.append(f"Valor narrado: {v}")
            annotation_text = " · ".join(p for p in ann_parts if p)
            idx += 1
            entries.append({
                "code": code or f"F{idx:02d}", "seq": idx, "title": title or f"Fuente {idx}",
                "annotation": annotation_text, "value_note": clean_md(value_col) if value_col and value_col != claim_col else "",
                "url": urls[0] if urls else "", "urls": urls, "level": _norm_level(level_col) if level_col else "—",
                "section": section, "date": clean_md(cons_col) if cons_col else "",
                "extra": extra, "raw": " | ".join(clean_md(c) for c in cells if c.strip()),
            })
            i += 1
        # fin tabla
    return entries


def scan_papers(root: Path, ep_dir: Path, project: dict) -> list[dict]:
    pid = project["id"]
    path = ep_dir / "FUENTES.md"
    if not path.is_file():
        return []
    pdfs = _match_pdfs(ep_dir, root)
    assets = []
    for e in parse_fuentes(path):
        pdf = _best_pdf(e["title"], e["annotation"], pdfs)
        rel = pdf or f"{project['dir_rel']}/FUENTES.md"
        aid = f"{pid}:paper:{e['code']}:{e['seq']}"
        assets.append({
            "id": aid, "project_id": pid, "kind": "paper", "rel_path": rel,
            "abs_path": str(root / pdf) if pdf else "",
            "title": e["title"], "creator": "", "source": e["url"], "license": "", "date": e["date"],
            "code": e["code"], "annotation": e["annotation"], "value_note": e["value_note"],
            "url": e["url"], "urls": e["urls"], "level": e["level"], "group": e["section"],
            "notes": "", "description": e["annotation"], "extra": e["extra"], "raw": e["raw"],
            "pdf_rel": pdf, "has_pdf": bool(pdf), "section": "papers",
            "attribution_text": "", "media": {}, "origins": "Fuente",
        })
    return assets


# ----------------------------------------------------------------------- sync all
def _prewarm_probe_cache(root: Path, episodes: list[Path], cache: dict,
                         progress: Callable[[str], None] | None = None) -> int:
    """Analiza en paralelo todos los medios nuevos o modificados (videos + música).

    Antes cada proyecto lanzaba su propio pool de ffprobe de forma secuencial; ahora
    se recolectan todos los archivos del canal y se sondean una sola vez con un pool
    compartido, dejando la caché lista para `scan_clips` y `scan_music`.
    """
    candidates: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for ep_dir in episodes:
        for base_name in ("Videos", "Imagenes"):
            base = root / base_name / ep_dir.name
            if not base.is_dir():
                continue
            for f in sorted(base.rglob("*")):
                if f.suffix.lower() in VIDEO_EXT and f.is_file():
                    try:
                        if f.stat().st_size <= 0:
                            continue
                        rel = f.relative_to(root).as_posix()
                    except OSError:
                        continue
                    if rel not in seen:
                        seen.add(rel)
                        candidates.append((f, rel))
    mus_dir = root / "Musica"
    if mus_dir.is_dir():
        for f in sorted(mus_dir.rglob("*")):
            if f.is_file() and f.suffix.lower() in AUDIO_EXT:
                try:
                    rel = f.relative_to(root).as_posix()
                except ValueError:
                    continue
                if rel not in seen:
                    seen.add(rel)
                    candidates.append((f, rel))

    pending: list[tuple[Path, str, int, int]] = []
    for f, rel in candidates:
        try:
            st = f.stat()
        except OSError:
            continue
        entry = cache.get(rel)
        if not (entry and entry.get("mtime_ns") == st.st_mtime_ns and entry.get("size") == st.st_size):
            pending.append((f, rel, st.st_mtime_ns, st.st_size))
    if not pending:
        return 0
    if progress:
        progress(f"Analizando {len(pending)} medios nuevos en paralelo…")

    def work(item: tuple[Path, str, int, int]):
        f, rel, mtime_ns, size = item
        return rel, mtime_ns, size, ffprobe_media(f)

    workers = min(8, max(2, os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, item) for item in pending]
        for fut in as_completed(futures):
            try:
                rel, mtime_ns, size, probe = fut.result()
            except Exception:
                continue
            cache[rel] = {"mtime_ns": mtime_ns, "size": size, "probe": probe}
    return len(pending)


def sync_channel(store: Store, root: Path, data_dir: Path,
                 progress: Callable[[str], None] | None = None) -> dict:
    """Escanea el canal y sincroniza proyectos y assets con SQLite.

    Optimizaciones:
    - sondeo ffprobe en paralelo y compartido para todos los episodios (caché por mtime/size);
    - una única transacción SQLite (`Store.apply_sync`) en lugar de una conexión/commit por
      proyecto y categoría (crítico en NTFS, donde cada commit es muy lento).
    """
    root = Path(root)
    cache = load_probe_cache(data_dir)
    episodes = list_episode_dirs(root)
    if progress:
        progress("Revisando archivos del canal…")
    prepared = [(ep_dir, _extrair_proyecto(ep_dir)) for ep_dir in episodes]
    _prewarm_probe_cache(root, episodes, cache, progress)

    projects: list[dict] = []
    assets_by_kind: dict[tuple[str, str], list[dict]] = {}
    seen_projects: set[str] = set()
    counts = {"projects": 0, "clip": 0, "voice": 0, "music": 0, "paper": 0}
    for ep_dir, project in prepared:
        pid = project["id"]
        seen_projects.add(pid)
        projects.append(project)
        if progress:
            progress(f"Indexando {pid} · {project['title']}…")
        beats = read_json(ep_dir / "beats_es.json", {}) or {}
        # La caché ya está precalentada: scan_clips no lanza ffprobe salvo caso raro.
        clips = scan_clips(root, ep_dir, project, cache, data_dir, None)
        voices = scan_voice(root, ep_dir, project, beats)
        music = scan_music(root, ep_dir, project, cache)
        papers = scan_papers(root, ep_dir, project)
        assets_by_kind[(pid, "clip")] = clips
        assets_by_kind[(pid, "voice")] = voices
        assets_by_kind[(pid, "music")] = music
        assets_by_kind[(pid, "paper")] = papers
        counts["clip"] += len(clips)
        counts["voice"] += len(voices)
        counts["music"] += len(music)
        counts["paper"] += len(papers)
        counts["projects"] += 1
        if progress:
            progress(f"{pid}: {len(clips)} clips · {len(voices)} voces · {len(music)} pistas · {len(papers)} fuentes")

    store.apply_sync(projects, assets_by_kind, seen_projects)
    save_probe_cache(data_dir, cache)
    if progress:
        progress("Sincronización completa")
    return counts


def sync_one_asset(store: Store, root: Path, data_dir: Path, project_id: str, kind: str) -> int:
    """Reindexa una sola categoría de un proyecto (p. ej. tras editar un asset)."""
    root = Path(root)
    cache = load_probe_cache(data_dir)
    for ep_dir in list_episode_dirs(root):
        project = _extrair_proyecto(ep_dir)
        if project["id"] != project_id:
            continue
        beats = read_json(ep_dir / "beats_es.json", {}) or {}
        if kind == "clip":
            data = scan_clips(root, ep_dir, project, cache, data_dir)
        elif kind == "voice":
            data = scan_voice(root, ep_dir, project, beats)
        elif kind == "music":
            data = scan_music(root, ep_dir, project, cache)
        elif kind == "paper":
            data = scan_papers(root, ep_dir, project)
        else:
            return 0
        store.replace_assets(project_id, kind, data)
        save_probe_cache(data_dir, cache)
        return len(data)
    return 0
