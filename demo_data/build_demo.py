#!/usr/bin/env python3
"""Genera el canal de demostración de MERIDIANO System.

Todo el contenido de demo_data/Canal es sintético y original (gradientes, tonos,
textos y PDFs creados por este script). Sirve para que el repositorio público sea
autosuficiente y para probar la interfaz sin los assets privados del canal real.

Uso: python3 demo_data/build_demo.py
"""
from __future__ import annotations

import array
import json
import math
import random
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
CANAL = HERE / "Canal"
SYSTEM = HERE.parent
FONTS = SYSTEM / "assets" / "fonts"
FRAUNCES = str(FONTS / "Fraunces.ttf")
FRAUNCES_IT = str(FONTS / "Fraunces-Italic.ttf")
INTER = str(FONTS / "Inter.ttf")

BG = "#0B0F14"
AMBER = "#F4A63A"
BONE = "#F2EADF"
MIST = "#9AA3AD"
random.seed(7)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def gradient(w: int, h: int, stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                u = (t - t0) / max(1e-6, t1 - t0)
                col = tuple(int(c0[k] + (c1[k] - c0[k]) * u) for k in range(3))
                break
        else:
            col = stops[-1][1]
        for x in range(w):
            px[x, y] = col
    return img


def fit_text(draw: ImageDraw.ImageDraw, text: str, fpath: str, max_width: int, start: int, min_size: int = 24):
    size = start
    while size > min_size:
        f = font(fpath, size)
        w = draw.textlength(text, font=f)
        if w <= max_width:
            return f
        size -= 2
    return font(fpath, min_size)


def draw_centered(draw, box, text, fpath, size, fill, max_width=None):
    x0, y0, x1, y1 = box
    f = fit_text(draw, text, fpath, max_width or (x1 - x0), size) if max_width else font(fpath, size)
    bbox = draw.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((x0 + (x1 - x0 - tw) / 2 - bbox[0], y0 + (y1 - y0 - th) / 2 - bbox[1]), text, font=f, fill=fill)


def make_cover(ep: int, out: Path) -> Image.Image:
    w, h = 1280, 720
    if ep == 1:
        base = gradient(w, h, [(0.0, (10, 16, 38)), (0.35, (38, 44, 92)), (0.58, (196, 92, 64)), (0.72, (244, 166, 58)), (0.8, (255, 190, 96)), (1.0, (12, 16, 22))])
        d = ImageDraw.Draw(base, "RGBA")
        # sol
        for r, alpha in ((180, 22), (140, 36), (100, 70), (72, 235)):
            d.ellipse((860 - r, 430 - r, 860 + r, 430 + r), fill=(255, 214, 140, alpha))
        # montañas
        d.polygon([(0, 620), (160, 520), (320, 590), (520, 500), (700, 610), (860, 560), (1050, 630), (1280, 560), (1280, 720), (0, 720)], fill=(9, 13, 20, 245))
        d.polygon([(0, 660), (220, 600), (430, 650), (650, 600), (840, 670), (1100, 610), (1280, 660), (1280, 720), (0, 720)], fill=(6, 9, 14, 250))
        for _ in range(80):
            x, y = random.randint(0, 760), random.randint(0, 280)
            rr = random.choice([1, 1, 2])
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 245, 225, random.randint(70, 180)))
        title_lines = ["EL COLOR", "DEL CIELO"]
        tag = "¿POR QUÉ EL CIELO CAMBIA CUANDO CAE EL SOL?"
        sub = "DOCUMENTAL · 24 MIN"
    elif ep == 2:
        base = gradient(w, h, [(0.0, (8, 26, 31)), (0.5, (16, 62, 68)), (1.0, (7, 16, 21))])
        d = ImageDraw.Draw(base, "RGBA")
        for k in range(20):
            pts = []
            phase = k * 0.55
            amp = 90 + k * 5
            for x in range(0, 1280, 12):
                y = 300 + math.sin(x / 170 + phase) * amp * math.sin(x / 520 + phase * 0.3) + math.sin(x / 65 + k) * 10
                pts.append((x, y))
            col = (154, 227, 210, 24 + (k % 5) * 15) if k % 2 else (244, 166, 58, 28 + (k % 4) * 12)
            d.line(pts, fill=col, width=2)
        for _ in range(40):
            x, y = random.randint(60, 1200), random.randint(60, 660)
            d.ellipse((x, y, x + 4, y + 4), fill=(220, 245, 235, 120))
        title_lines = ["LA FORMA", "DEL VIENTO"]
        tag = "¿CÓMO SE DIBUJA EL VIENTO SI NADIE LO VE?"
        sub = "DOCUMENTAL · 31 MIN"
    else:
        base = gradient(w, h, [(0.0, (10, 12, 28)), (0.55, (27, 30, 66)), (1.0, (9, 11, 18))])
        d = ImageDraw.Draw(base, "RGBA")
        cx, cy = 900, 300
        for r, col in ((250, (244, 166, 58, 150)), (190, (244, 166, 58, 90)), (120, (255, 200, 120, 150)), (60, (255, 220, 160, 230))):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=3 if r > 60 else 0, fill=(255, 220, 160, 60) if r == 60 else None)
        for ang in range(0, 360, 15):
            rad = math.radians(ang)
            d.line([(cx + math.cos(rad) * 70, cy + math.sin(rad) * 70), (cx + math.cos(rad) * 300, cy + math.sin(rad) * 150)], fill=(242, 234, 223, 34), width=2)
        d.line([(cx, cy - 280), (cx, cy + 300)], fill=(244, 166, 58, 170), width=3)
        for _ in range(55):
            x, y = random.randint(30, 730), random.randint(40, 420)
            d.ellipse((x, y, x + 2, y + 2), fill=(242, 234, 223, random.randint(80, 210)))
        title_lines = ["EL MAPA", "DEL TIEMPO"]
        tag = "¿CÓMO MEDIMOS EL TIEMPO ANTES DE LOS RELOJES?"
        sub = "DOCUMENTAL · 18 MIN EN PRODUCCIÓN"

    # capa izquierda para texto
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(0, 700):
        a = int(215 * (1 - x / 700) ** 1.3)
        od.line([(x, 0), (x, h)], fill=(7, 10, 15, a))
    base = Image.alpha_composite(base.convert("RGBA"), overlay)
    d = ImageDraw.Draw(base, "RGBA")
    d.text((64, 86), f"EP 0{ep}", font=font(INTER, 22), fill=AMBER)
    d.text((64, 118), sub, font=font(INTER, 18), fill=(242, 234, 223, 190))
    y = 200
    for line in title_lines:
        f = fit_text(d, line, FRAUNCES, 590, 112)
        d.text((60, y), line, font=f, fill=BONE)
        y += int(f.size * 0.98)
    d.line([(64, y + 14), (150, y + 14)], fill=AMBER, width=4)
    d.text((64, y + 34), tag, font=fit_text(d, tag, INTER, 590, 26, 18), fill=(242, 234, 223, 225))
    d.text((64, 650), "MERIDIANO", font=font(FRAUNCES, 26), fill=AMBER)
    d.text((228, 654), "Preguntas específicas. Historias inmensas.", font=font(INTER, 16), fill=(154, 163, 173, 235))
    d.text((1040, 654), "SISTEMA · DEMO", font=font(INTER, 16), fill=(154, 163, 173, 200))
    result = base.convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    result.save(out, quality=92)
    return result


def make_mp4_from_image(image_path: Path, out: Path, seconds: float = 8.0, size: str = "960x540", zoom: bool = True, seed: int = 0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    duration_frames = int(seconds * 24)
    if zoom:
        vf = (f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
              f"zoompan=z='min(zoom+0.0007,1.08)':x='iw/2-(iw/zoom/2)+{seed*6}':y='ih/2-(ih/zoom/2)':d={duration_frames}:s={size}:fps=24,format=yuv420p")
    else:
        vf = f"scale={size},format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(image_path), "-t", f"{seconds:.2f}", "-vf", vf,
           "-r", "24", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-an", str(out)]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def color_frame(out: Path, c1: tuple, c2: tuple, label: str, seconds: float = 4.0) -> None:
    """Clip sintético de animación propia (gradiente + rótulo)."""
    w, h = 960, 540
    img = gradient(w, h, [(0.0, c1), (1.0, c2)])
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(9):
        x = 90 + i * 95
        d.arc((x, 300, x + 180, 480), 200, 340, fill=(244, 166, 58, 150), width=3)
    d.rectangle((0, 0, w, h), outline=(255, 255, 255, 15), width=2)
    d.text((44, 40), "MERIDIANO · ANIMACIÓN PROPIA", font=font(INTER, 15), fill=(242, 234, 223, 190))
    d.text((44, 400), label, font=font(FRAUNCES, 38), fill=BONE)
    d.text((44, 462), "Gráfico generado para la demo · sin material externo", font=font(INTER, 15), fill=(242, 234, 223, 170))
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp = Path(tf.name)
    img.save(tmp)
    try:
        make_mp4_from_image(tmp, out, seconds=seconds, zoom=False)
    finally:
        tmp.unlink(missing_ok=True)


def make_wav(path: Path, seconds: float, seed: int, sr: int = 24000) -> float:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(seconds * sr)
    samples = array.array("h")
    rnd = random.Random(seed)
    f0 = 150 + (seed % 5) * 18
    for i in range(n):
        t = i / sr
        # envolvente en “frases” con pausas
        phrase_pos = (t * 1.3 + 0.2) % 1.0
        env = 0.0 if phrase_pos > 0.82 else (0.55 + 0.45 * math.sin(phrase_pos / 0.82 * math.pi))
        env *= min(1.0, t / 0.08) * min(1.0, (seconds - t) / 0.12)
        f = f0 * (1 + 0.06 * math.sin(2 * math.pi * 0.7 * t + rnd.random()))
        val = math.sin(2 * math.pi * f * t) * 0.55 + math.sin(2 * math.pi * f * 2.01 * t) * 0.18 + math.sin(2 * math.pi * f * 0.5 * t) * 0.12
        val *= env * 0.42
        samples.append(int(max(-1, min(1, val)) * 32767))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return seconds


def make_ambient_mp3(path: Path, seconds: float, base_hz: float, name: str, seed: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 32000
    n = int(seconds * sr)
    samples = array.array("h")
    rnd = random.Random(seed)
    notes = [base_hz, base_hz * 1.25, base_hz * 1.5, base_hz * 2.0]
    for i in range(n):
        t = i / sr
        env = min(1.0, t / 1.2) * min(1.0, (seconds - t) / 1.5)
        val = 0.0
        for k, hz in enumerate(notes):
            val += math.sin(2 * math.pi * hz * t + 0.3 * k) * (0.16 / (k + 1)) * (0.7 + 0.3 * math.sin(2 * math.pi * (0.08 + k * 0.03) * t))
        val += (rnd.random() - 0.5) * 0.01
        samples.append(int(max(-1, min(1, val * env)) * 32767))
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        wav_path = Path(tf.name)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav_path), "-codec:a", "libmp3lame", "-q:a", "6",
                        "-metadata", f"title={name}", "-metadata", "artist=Estudio MERIDIANO (demo)", str(path)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    finally:
        wav_path.unlink(missing_ok=True)


def make_pdf(path: Path, title: str, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1240, 1754), (250, 247, 240))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1240, 34), fill=(11, 15, 20))
    d.text((90, 110), "MERIDIANO · Documento de demostración", font=font(INTER, 22), fill=(120, 104, 82))
    d.text((90, 170), title, font=fit_text(d, title, FRAUNCES, 1060, 54), fill=(20, 24, 30))
    d.line([(90, 270), (430, 270)], fill=(198, 123, 46), width=5)
    y = 330
    for para in lines:
        words = para.split()
        line = ""
        for wd in words:
            if d.textlength(line + " " + wd, font=font(INTER, 25)) > 1050:
                d.text((90, y), line, font=font(INTER, 25), fill=(42, 46, 52)); y += 38; line = wd
            else:
                line = (line + " " + wd).strip()
        if line:
            d.text((90, y), line, font=font(INTER, 25), fill=(42, 46, 52)); y += 52
    img.save(path, "PDF", resolution=150.0)


def make_marketing(root: Path) -> None:
    write(root / "Marketing/ESTRATEGIA_MARKETING_COSTO_0.md", """# Estrategia de marketing digital costo 0 — MERIDIANO (demo)

**Fecha:** 23-dic-2026 · **Presupuesto:** 0 USD · **Responsable:** Unidad de marketing del canal

## 1. Resumen ejecutivo

MERIDIANO es un canal de documentales generales. El cuello de botella no es el contenido: es la **distribución**. La estrategia es un embudo de tres capas:

1. **Descubrimiento con Shorts** (YouTube Shorts y TikTok): cortes verticales con gancho, subtítulos y una llamada a ver el documental completo.
2. **Conversión al documental largo** (YouTube): miniatura legible en móvil, título con la pregunta específica, capítulos, playlist y pantalla final.
3. **Medición y palanca**: revisar cada 24 h / 72 h / 7 días (retención, CTR, fuentes de tráfico, suscriptores) para duplicar lo que funciona.

## 2. Reglas de la campaña

- Presupuesto cero: no se compran vistas ni suscriptores.
- Tono sereno, sin clickbait; cada pieza se promociona con la pregunta concreta del episodio.
- Una pestaña de navegador a la vez; cerrar al terminar.
- Medir antes de cambiar una miniatura o un gancho.

## 3. Embudo

| Etapa | Activo | Plataforma | CTA |
|---|---|---|---|
| Atracción | Shorts de 45–60 s con gancho visual | YouTube Shorts, TikTok | «Ve el documental completo en MERIDIANO» |
| Conversión | Documental largo con capítulos | YouTube | Suscribirse + playlist |
| Comunidad | Posts y respuestas a comentarios | YouTube, TikTok | Pregunta abierta para el siguiente episodio |

## 4. Medición

| Checkpoint | Qué se mide | Decisión |
|---|---|---|
| 24 h | Vistas, CTR, retención, suscriptores | Si el CTR < 2 %, probar otra miniatura |
| 72 h | Tráfico externo y Shorts | Reforzar la vía que trae vistas con retención |
| 7 días | Crecimiento neto | Documentar aprendizajes para el siguiente lanzamiento |
""")
    write(root / "Marketing/VIAS_DIFUSION_ACEPTADAS.md", """# Vías de difusión aceptadas — MERIDIANO (demo)

| Comunidad | Regla | ¿Acepta? | Enfoque |
|---|---|---|---|
| r/IngenieriaElectronica | Sin reglas publicadas; se aceptan videos propios con contexto | Sí | Post de texto con resumen y enlace |
| r/tecnologia | Permite enlaces con contexto | Sí, con cautela | Una sola publicación, participar antes |
| r/ciencia | Pide explicar la ciencia y el proceso | Condicional | Pedir permiso por modmail |
| r/Documentaries | Prohíbe autopromoción | No | Descartado |

**Regla de oro:** aportar valor antes de enlazar; pedir permiso cuando la comunidad lo exija.
""")
    camp = root / "Marketing/CAMPANA_EP01_EL_COLOR_DEL_CIELO"
    write(camp / "CAMPANA.md", """# Campaña EP01 — «El color del cielo» (demo)

**Estado:** ACTIVA · **Inicio:** 23-dic-2026 10:00 (America/Santiago) · **Presupuesto:** 0 USD

## Objetivo (7 días)
Llevar EP01 de **18 vistas** a **≥150 vistas en 7 días**, CTR **≥3.5 %** (base 2.5 %), retención **≥15 %** (base 21 %), **+17 suscriptores** al canal (42→59), **≥1,500 vistas acumuladas en Shorts YouTube EP01** (base 640), **+30 seguidores nuevos en TikTok** (base 210) y **≥8 % de tráfico externo** en EP01, con **0 USD**.

## Enlaces
- **Documental completo:** https://example.org/meridiano-demo/ep01
- **Short 1:** https://example.org/meridiano-demo/short-01
- **Short 2:** https://example.org/meridiano-demo/short-02
- **Short 3:** https://example.org/meridiano-demo/short-03
- **TikTok:** https://example.org/meridiano-demo/tiktok

## Bitácora
- [x] Publicar el documental y los 3 Shorts (demo).
- [x] Fijar comentario con la pregunta del episodio.
- [x] Medición 24 h y 72 h: checkpoints guardados en `resultados/`.
- [ ] Medición 7 días: cierre de campaña.

## Resultados de medición
| Checkpoint | Fecha/hora | Suscriptores | Vistas EP01 | Impresiones / CTR | Retención media | Shorts YT (acum.) | TikTok |
|---|---|---|---|---|---|---|---|
| Base | 23-dic 10:00 | 42 | 18 | 320 / 2.5 % | 12:05 (21 %) | 640 (260/140/240) | 210 seg. · 480 vistas |
| 24h | 24-dic 10:00 | 47 | 34 | 620 / 3.2 % | 11:20 (24 %) | 450 (190/85/175) · 18 likes | 228 seg. · 820 vistas |
| 72h | 26-dic 10:00 | 54 | 84 | 1.050 / 3.8 % | 12:45 (27 %) | 880 (360/170/350) · 34 likes | 238 seg. · 1.500 vistas |
""")
    write(camp / "baseline_2026-12-23.json", json.dumps({
        "capturado_en": "2026-12-23T10:00:00-03:00",
        "nota": "Datos sintéticos de demostración.",
        "youtube_canal": {"suscriptores": 42},
        "youtube_ep01": {"id": "demo-ep01", "vistas": 18, "horas_vistas": 2.1, "impresiones": 320,
                         "ctr_pct": 2.5, "duracion_media": "12:05 (21%)", "retencion_pct": 21.0,
                         "external_pct": 1.0,
                         "fuentes_pct": {"videos_sugeridos": 44, "exploracion": 30, "busqueda_youtube": 16, "otros": 10}},
        "youtube_shorts": {
            "demoS1aaaaa": {"titulo": "¿Por qué el cielo es azul? | MERIDIANO EP01 #Shorts", "vistas": 260, "likes": 9, "se_quedaron_pct": 68.0, "suscriptores": 0},
            "demoS2aaaaa": {"titulo": "El azul que se escapa al atardecer | MERIDIANO EP01 #Shorts", "vistas": 140, "likes": 4, "se_quedaron_pct": 52.0, "suscriptores": 0},
            "demoS3aaaaa": {"titulo": "¿De qué está hecha la luz del sol? | MERIDIANO EP01 #Shorts", "vistas": 240, "likes": 8, "se_quedaron_pct": 71.0, "suscriptores": 0},
            "total_vistas": 640, "total_likes": 21,
        },
        "tiktok": {"seguidores": 210, "total_vistas": 480, "total_likes": 64, "videos": [
            {"id": "demo-tk-1", "titulo": "¿Por qué el cielo es azul?", "vistas": 220, "likes": 31},
            {"id": "demo-tk-2", "titulo": "El azul que se escapa al atardecer", "vistas": 120, "likes": 14},
            {"id": "demo-tk-3", "titulo": "¿De qué está hecha la luz del sol?", "vistas": 140, "likes": 19},
        ]},
        "observaciones": "Línea base de ejemplo para la campaña de demostración."
    }, ensure_ascii=False, indent=2))
    res = camp / "resultados"
    write(res / "checkpoint_24h.json", json.dumps({
        "checkpoint": "24h", "capturado_en": "2026-12-24T10:00:00-03:00",
        "youtube_canal": {"suscriptores": 47},
        "youtube_ep01": {"id": "demo-ep01", "vistas": 34, "horas_vistas": 6.1, "impresiones": 620, "ctr_pct": 3.2,
                         "duracion_media": "11:20 (24%)", "retencion_pct": 24.0, "external_pct": 4.2,
                         "fuentes_pct": {"videos_sugeridos": 42, "exploracion": 36, "busqueda_youtube": 14, "sitios_externos_apps": 4.2, "otros": 4}},
        "youtube_shorts": {
            "demoS1aaaaa": {"titulo": "¿Por qué el cielo es azul? | MERIDIANO EP01 #Shorts", "vistas": 190, "likes": 12, "se_quedaron_pct": 72.0, "suscriptores": 1},
            "demoS2aaaaa": {"titulo": "El azul que se escapa al atardecer | MERIDIANO EP01 #Shorts", "vistas": 85, "likes": 1, "se_quedaron_pct": 48.0, "suscriptores": 0},
            "demoS3aaaaa": {"titulo": "¿De qué está hecha la luz del sol? | MERIDIANO EP01 #Shorts", "vistas": 175, "likes": 5, "se_quedaron_pct": 70.0, "suscriptores": 1},
            "total_vistas": 450, "total_likes": 18,
        },
        "tiktok": {"seguidores": 228, "total_vistas": 820, "total_likes": 29, "videos": [
            {"id": "demo-tk-1", "titulo": "¿Por qué el cielo es azul?", "vistas": 420, "likes": 18},
            {"id": "demo-tk-2", "titulo": "El azul que se escapa al atardecer", "vistas": 200, "likes": 6},
            {"id": "demo-tk-3", "titulo": "¿De qué está hecha la luz del sol?", "vistas": 200, "likes": 5},
        ]},
        "reddit": {"r_divulgacion": {"puntos": 3, "comentarios": 1}},
    }, ensure_ascii=False, indent=2))
    write(res / "checkpoint_72h.json", json.dumps({
        "checkpoint": "72h", "capturado_en": "2026-12-26T10:00:00-03:00",
        "youtube_canal": {"suscriptores": 54, "vistas_7d": 610, "horas_7d": 21.4},
        "youtube_ep01": {"id": "demo-ep01", "vistas": 84, "horas_vistas": 15.8, "impresiones": 1050, "ctr_pct": 3.8,
                         "duracion_media": "12:45 (27%)", "retencion_pct": 27.0, "external_pct": 7.0,
                         "fuentes_pct": {"videos_sugeridos": 45, "exploracion": 33, "busqueda_youtube": 12, "sitios_externos_apps": 7, "otros": 3}},
        "youtube_shorts_ep01": {
            "demoS1aaaaa": {"titulo": "¿Por qué el cielo es azul? | MERIDIANO EP01 #Shorts", "vistas": 360, "likes": 22, "se_quedaron_pct": 74.0, "suscriptores": 2},
            "demoS2aaaaa": {"titulo": "El azul que se escapa al atardecer | MERIDIANO EP01 #Shorts", "vistas": 170, "likes": 3, "se_quedaron_pct": 49.0, "suscriptores": 0},
            "demoS3aaaaa": {"titulo": "¿De qué está hecha la luz del sol? | MERIDIANO EP01 #Shorts", "vistas": 350, "likes": 9, "se_quedaron_pct": 71.0, "suscriptores": 1},
            "total_vistas": 880, "total_likes": 34,
        },
        "tiktok": {"seguidores": 238, "total_vistas": 1500, "total_likes": 57, "videos": [
            {"id": "demo-tk-1", "vistas": 720, "likes": 30},
            {"id": "demo-tk-2", "vistas": 310, "likes": 9},
            {"id": "demo-tk-3", "vistas": 470, "likes": 18},
        ]},
        "reddit": {"r_divulgacion": {"puntos": 8, "comentarios": 4}, "r_educacion": {"puntos": 2, "comentarios": 1}},
        "quora": {"respuestas": 2},
        "spotify": {"escuchas": 12, "seguidores": 3},
    }, ensure_ascii=False, indent=2))


def make_brand(root: Path) -> None:
    write(root / "Brand/README.md", """# Brand — identidad general de MERIDIANO (demo)

Paleta: Obsidiana `#0B0F14`, Pizarra `#1C2430`, Ámbar `#F4A63A`, Cobre `#C67B2E`, Hueso `#F2EADF`, Niebla `#9AA3AD`.
Tipografías: **Fraunces** (display) + **Inter** (texto). Lema: «Preguntas específicas. Historias inmensas.»
""")
    real = SYSTEM.parent
    # Copiar los documentos de marca/memoria del canal si el script se ejecuta
    # dentro del proyecto; si no, dejar textos breves de ejemplo.
    for rel in ("Brand/TRATADO_DEL_CANAL.md", "Brand/IDENTIDAD_MASCOTA.md", "memory/preferencias_contenido.md"):
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = real / rel
        if src.is_file() and src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        elif not dst.exists():
            dst.write_text("# Documento de demostración\n\nEste documento se genera con el canal de demostración. Edítalo desde la pestaña Memoria.\n", encoding="utf-8")
    brand = SYSTEM / "assets" / "brand"
    ensure(root / "Brand/avatar"); ensure(root / "Brand/mascota")
    if (brand / "avatar.png").exists():
        shutil.copy2(brand / "avatar.png", root / "Brand/avatar/meridiano_avatar_1024.png")
    if (brand / "pedernal.png").exists():
        shutil.copy2(brand / "pedernal.png", root / "Brand/mascota/pedernal_ref_1024.png")


def make_episode(root: Path, ep: int, meta: dict) -> None:
    ep_num = f"{ep:02d}"
    ep_dir = root / "Documentales" / meta["dir"]
    ensure(ep_dir)
    cover = make_cover(ep, ep_dir / "miniatura_1280x720.png")
    write(ep_dir / "proyecto.json", json.dumps(meta["project"], ensure_ascii=False, indent=2))
    # guiones
    write(ep_dir / "GUION_ES.md", meta["esquema"])
    write(ep_dir / "GUION_LITERARIO_ES.md", meta["guion"])
    write(ep_dir / "README.md", meta["readme"])
    # beats mínimo
    beats = {
        "episode": f"EP{ep_num}", "title": meta["project"]["title"], "subtitle": meta["project"].get("subtitle", ""),
        "channel": "MERIDIANO", "version": "demo-1.0", "created": "2026-12-23", "language": "es",
        "voice": "canal-v1", "total_words": sum(len(b["text"].split()) for c in meta["chapters"] for b in c["beats"]),
        "estimated_duration": meta["project"].get("estimated_duration", "00:00"),
        "chapters": [
            {"id": f"cap{i+1}", "title": c["title"], "question": c.get("question", ""), "mood": c.get("mood", "descubrimiento"),
             "start": c.get("start", "00:00"), "end": c.get("end", "00:00"), "words": sum(len(b["text"].split()) for b in c["beats"]),
             "beats": [{"id": b["id"], "idx": j + 1, "start": "00:00", "end": "00:00", "start_s": 0, "end_s": 3,
                        "words": len(b["text"].split()), "text": b["text"]} for j, b in enumerate(c["beats"])]}
            for i, c in enumerate(meta["chapters"])
        ],
    }
    write(ep_dir / "beats_es.json", json.dumps(beats, ensure_ascii=False, indent=2))
    # fuentes
    write(ep_dir / "FUENTES.md", meta["fuentes"])
    if meta.get("pdf"):
        make_pdf(ep_dir / "fuentes_pdf" / meta["pdf"]["filename"], meta["pdf"]["title"], meta["pdf"]["lines"])
    # voz
    for c_idx, ch in enumerate(meta["chapters"]):
        for b_idx, b in enumerate(ch["beats"]):
            rel = f"audio/voz/beats/{b['id']}"
            wav = ep_dir / (rel + ".wav")
            dur = round(make_wav(wav, 3.0 + 0.4 * b_idx + 0.2 * c_idx, seed=ep * 10 + c_idx * 3 + b_idx), 3)
            words = len(b["text"].split())
            write(ep_dir / (rel + ".json"), json.dumps({
                "id": b["id"], "chapter": f"cap{c_idx+1}", "chapter_title": ch["title"], "text": b["text"], "tts_text": b["text"],
                "chunks": [b["text"][: max(20, len(b["text"]) // 2)], b["text"][max(20, len(b["text"]) // 2):]],
                "n_chunks": 2, "dur": dur, "sr": 24000, "words": words, "wps": round(words / dur, 2),
                "gen_s": round(dur * 0.9, 1), "voice": "canal-v1", "temp": 0.68,
                "engine": "faster-qwen3-tts-0.5.4 / Qwen3-TTS-12Hz-0.6B-Base bf16 / xvec_only (demo)",
            }, ensure_ascii=False, indent=2))
    # export y miniatura
    if meta.get("export_video"):
        exp = ep_dir / "export"
        ensure(exp)
        cover.save(exp / "miniatura_1280x720.png")
        video = exp / meta["export_video"]
        make_mp4_from_image(ep_dir / "miniatura_1280x720.png", video, seconds=8.0, size="960x540", seed=ep)
        if meta.get("short"):
            make_mp4_from_image(ep_dir / "miniatura_1280x720.png", ep_dir / "shorts" / meta["short"], seconds=3.0, size="540x960", seed=ep + 2)
            write(ep_dir / "shorts" / "YOUTUBE_SHORTS.md", f"# Shorts — EP{ep_num} (demo)\n\n- {meta['short']}\n")
        write(exp / "YOUTUBE_DESCRIPCION.md", f"# {meta['project']['title']} (demo)\n\n{meta['project']['question']}\n")
    # clips
    vdir = root / "Videos" / meta["dir"]
    ensure(vdir)
    idx = 0
    for c_idx, ch in enumerate(meta["chapters"]):
        for k, clip in enumerate(meta.get("clips", {}).get(c_idx, [])):
            idx += 1
            fname = f"ep{ep_num}_anim_gfx_c{c_idx+1}_{k+1:02d}.mp4"
            color_frame(vdir / fname, clip["c1"], clip["c2"], clip["label"], seconds=4.0 + (k % 2))
    for ext in meta.get("external_clips", []):
        fname = ext["filename"]
        make_mp4_from_image(ep_dir / "miniatura_1280x720.png", vdir / fname, seconds=4.0, size="960x540", seed=ep + 5)
        write(vdir / (fname + ".info.txt"), ext["info"])
    # imágenes de archivo animadas (opcional)
    idir = root / "Imagenes" / meta["dir"]
    if meta.get("archive"):
        ensure(idir)
        arc = meta["archive"]
        make_mp4_from_image(ep_dir / "miniatura_1280x720.png", idir / arc["filename"], seconds=3.0, size="960x540", seed=ep + 9)
        write(idir / (arc["filename"] + ".info.txt"), arc["info"])
    # música: cues
    ensure(ep_dir / "filmcraft")
    write(ep_dir / "filmcraft" / "music_cues_resolved.json", json.dumps(meta.get("cues", []), ensure_ascii=False, indent=2))


def make_music(root: Path) -> None:
    tracks = [
        ("descubrimiento", "Primera luz", "Estudio MERIDIANO (demo)", 196.0, 1),
        ("asombro", "Cielo abierto", "Estudio MERIDIANO (demo)", 174.6, 2),
        ("cierre", "Última estrella", "Estudio MERIDIANO (demo)", 146.8, 3),
        ("tension", "Umbral", "Estudio MERIDIANO (demo)", 164.8, 4),
    ]
    lic_rows = []
    for mood, title, author, hz, seed in tracks:
        rel = f"Musica/{mood}/{mood}_{title.lower().replace(' ', '_')}_demo.mp3"
        path = root / rel
        make_ambient_mp3(path, 12.0, hz, title, seed)
        write(path.with_name(path.name + ".info.txt"), f"""=== CITA / ATRIBUCIÓN (formato TASL) ===
Título: {title}
Autor: {author}
Fuente: https://example.org/meridiano-demo/musica/{mood}
Licencia: CC0 1.0 (dominio público) — pista sintética de demostración
Fecha de consulta: 2026-12-23
Tipo: musica
Episodio: demo
Cambios: ninguno
Comprobante: Musica/comprobantes/demo_{mood}.txt
Cita sugerida: "{title}" por {author} — https://example.org/meridiano-demo/musica/{mood} — CC0 1.0.
Crédito en pantalla: {author} — {title}
""")
        lic_rows.append(f"| {seed} | {rel} | {title} | {author} | https://example.org/meridiano-demo/musica/{mood} | CC0 1.0 | 2026-12-23 | Musica/comprobantes/demo_{mood}.txt | {mood} | EP01, EP02 |")
        write(root / f"Musica/comprobantes/demo_{mood}.txt", f"Comprobante de licencia (demo) — {title} · CC0 1.0 · https://example.org/meridiano-demo/musica/{mood}\n")
    write(root / "Musica/LICENCIAS.md", "# LICENCIAS DE MÚSICA — MERIDIANO (demo)\n\n| # | Archivo | Título | Autor | Fuente / URL | Licencia | Fecha descarga | Comprobante | Mood | Episodios |\n|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(lic_rows) + "\n")


def main() -> None:
    if CANAL.exists():
        shutil.rmtree(CANAL)
    CANAL.mkdir(parents=True)
    make_brand(CANAL)
    make_marketing(CANAL)
    make_music(CANAL)

    write(CANAL / "README.md", """# CANAL — MERIDIANO (canal de demostración)

Este es el canal de ejemplo que acompaña al repositorio público de **MERIDIANO System**.
Todos los archivos son sintéticos y originales: portadas generadas con Pillow, videos cortos
creados con ffmpeg, voces de ejemplo (tonos, no TTS real), música ambiental y documentos de muestra.
""")

    ep1_meta = {
        "dir": "01_El_color_del_cielo",
        "project": {"episode": "EP01", "title": "El color del cielo",
                    "subtitle": "Cómo la luz del sol se convierte en atardecer",
                    "question": "¿Por qué el cielo cambia de color cuando cae el sol?",
                    "status": "Publicado", "description": "Un documental de demostración sobre la dispersión de Rayleigh, la luz y la mirada.",
                    "youtube_url": "https://example.org/meridiano-demo/ep01", "estimated_duration": "24:18"},
        "readme": "# EP01 — El color del cielo (demo)\n\n**Estado:** publicado (demo).\n",
        "esquema": """# EL COLOR DEL CIELO — Guion ES (demo)

**Pregunta específica:** ¿Por qué el cielo cambia de color cuando cae el sol?

## Mapa de capítulos

| # | Capítulo | Duración | Mood |
|---|---|---|---|
| 1 | La luz que llega | 11 min | descubrimiento |
| 2 | El azul que se escapa | 13 min | asombro |

## Capítulo 1 · La luz que llega
- **Pregunta:** ¿De qué está hecha la luz del sol?
- **Recorrido:** luz blanca → espectro → dispersión → Rayleigh.

## Capítulo 2 · El azul que se escapa
- **Pregunta:** ¿Por qué el horizonte se vuelve naranja?
- **Recorrido:** camino largo de la luz → azul dispersado → atardecer.
""",
        "guion": """# EL COLOR DEL CIELO — Guion literario ES (demo)

> Documento de demostración. Todo el texto es original y sintético.

## Capítulo 1 · La luz que llega

### cap1b01
**Voz.** Mira el cielo de mediodía. Parece un fondo uniforme, casi infinito. Sin embargo, ese azul no está pintado en ninguna parte: nace del encuentro entre la luz del sol y las moléculas del aire.

### cap1b02
**Voz.** La luz blanca viaja con muchas longitudes de onda. Cuando atraviesa la atmósfera, las moléculas dispersan mucho más el azul que el rojo. Ese fenómeno se llama dispersión de Rayleigh.

## Capítulo 2 · El azul que se escapa

### cap2b01
**Voz.** Al atardecer, la luz recorre un camino más largo. El azul se dispersa por el camino y lo que llega hasta tus ojos es sobre todo naranja y rojo.

### cap2b02
**Voz.** La próxima vez que mires un atardecer, recuerda: estás viendo lo que queda de la luz después de un viaje de cientos de kilómetros por el aire.

> **Cierre.** Pero esta es una historia en desarrollo. La próxima pregunta ya está sobre la mesa.
""",
        "chapters": [
            {"title": "La luz que llega", "mood": "descubrimiento", "start": "00:00", "end": "11:00", "question": "¿De qué está hecha la luz del sol?",
             "beats": [{"id": "cap1b01", "text": "Mira el cielo de mediodía. Ese azul no está pintado en ninguna parte: nace del encuentro entre la luz del sol y las moléculas del aire."},
                       {"id": "cap1b02", "text": "La luz blanca viaja con muchas longitudes de onda. Las moléculas del aire dispersan mucho más el azul que el rojo: es la dispersión de Rayleigh."}]},
            {"title": "El azul que se escapa", "mood": "asombro", "start": "11:00", "end": "24:18", "question": "¿Por qué el horizonte se vuelve naranja?",
             "beats": [{"id": "cap2b01", "text": "Al atardecer, la luz recorre un camino más largo. El azul se dispersa por el camino y lo que llega hasta tus ojos es sobre todo naranja y rojo."},
                       {"id": "cap2b02", "text": "La próxima vez que mires un atardecer, recuerda: estás viendo lo que queda de la luz después de un viaje de cientos de kilómetros por el aire."}]},
        ],
        "fuentes": """# FUENTES — El color del cielo (demo)

## 1. Luz y atmósfera

| # | Fuente | URL | Datos que sostiene | Nivel |
|---|---|---|---|---|
| F01 | Feynman, QED: The Strange Theory of Light and Matter (1985) | https://example.org/meridiano-demo/feynman-qed | Explicación divulgativa de la luz y su interacción con la materia | A |
| F02 | NASA, Why Is the Sky Blue? | https://example.org/meridiano-demo/nasa-sky-blue | Dispersión de Rayleigh en la atmósfera terrestre | A |
| F03 | Strutt (Lord Rayleigh), On the light from the sky (1871) | https://example.org/meridiano-demo/rayleigh-1871 | Dependencia de la dispersión con la inversa de la cuarta potencia de la longitud de onda | A |
| F04 | Bohren & Clothiaux, Fundamentals of Atmospheric Radiation (2006) | https://example.org/meridiano-demo/bohren | Tratado académico sobre dispersión atmosférica | B |
| F05 | Artículo divulgativo de ejemplo sobre atardeceres | https://example.org/meridiano-demo/atardeceres | Resumen de contexto para el capítulo 2 | C |
""",
        "pdf": {"filename": "feynman_qed_luz_materia_demo.pdf", "title": "Feynman · QED: luz y materia (extracto de demostración)",
                "lines": ["Este PDF de demostración acompaña a la fuente F01 del episodio «El color del cielo».", "La luz se comporta a la vez como onda y como partícula; su interacción con la materia explica por qué el cielo es azul y por qué los atardeceres son cálidos.", "Documento sintético generado para probar la función de adjuntar PDF y su versionado en Git local."]},
        "export_video": "EP01_El_color_del_cielo_1080p24_YouTube.mp4", "short": "EP01_short_01_por_que_el_cielo_es_azul.mp4",
        "clips": {0: [{"c1": (20, 40, 82), "c2": (244, 150, 72), "label": "Espectro visible"}, {"c1": (14, 28, 58), "c2": (84, 118, 190), "label": "Dispersión de Rayleigh"}],
                  1: [{"c1": (60, 24, 44), "c2": (244, 166, 58), "label": "Atardecer · camino de la luz"}]},
        "external_clips": [{"filename": "ep01_clip_atmosfera_tierra_demo.mp4",
                            "info": """=== CITA / ATRIBUCIÓN (formato TASL) ===
Título: Capas de la atmósfera terrestre (animación de demostración)
Autor: Observatorio Demo
Fuente: https://example.org/meridiano-demo/clip-atmosfera
Licencia: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
Fecha de consulta: 2026-12-23
Tipo: video
Episodio: EP01
Cambios: fragmento breve, sin audio original, con crédito en pantalla
Comprobante: Videos/01_El_color_del_cielo/ep01_clip_atmosfera_tierra_demo.mp4.info.txt
Cita sugerida: "Capas de la atmósfera terrestre (animación de demostración)" por Observatorio Demo — https://example.org/meridiano-demo/clip-atmosfera — CC BY 4.0.
Crédito en pantalla: Observatorio Demo — Capas de la atmósfera
"""}],
        "archive": {"filename": "ep01_img_prisma_newton_demo.mp4",
                    "info": """=== CITA / ATRIBUCIÓN (formato TASL) ===
Título: Prisma de Newton (ilustración de archivo de demostración)
Autor: Archivo Demo
Fuente: https://example.org/meridiano-demo/prisma-newton
Licencia: Dominio público (CC0 1.0)
Fecha de consulta: 2026-12-23
Tipo: imagen
Episodio: EP01
Cambios: animación Ken Burns de demostración
Comprobante: Imagenes/01_El_color_del_cielo/ep01_img_prisma_newton_demo.mp4.info.txt
Cita sugerida: "Prisma de Newton (ilustración de archivo de demostración)" por Archivo Demo — dominio público.
Crédito en pantalla: Archivo Demo
"""},
        "cues": [{"track": "descubrimiento", "start": 1.0, "dur": 6.0, "src": 0.0},
                 {"track": "asombro", "start": 7.0, "dur": 6.0, "src": 0.0},
                 {"track": "cierre", "start": 13.0, "dur": 5.0, "src": 0.0}],
    }
    ep2_meta = {
        "dir": "02_La_forma_del_viento",
        "project": {"episode": "EP02", "title": "La forma del viento",
                    "subtitle": "Cómo se dibuja lo invisible",
                    "question": "¿Cómo se dibuja el viento si nadie lo puede ver?",
                    "status": "Programado", "description": "Un documental de demostración sobre mapas de viento, presión y líneas de corriente.",
                    "youtube_url": "https://example.org/meridiano-demo/ep02", "estimated_duration": "31:05"},
        "readme": "# EP02 — La forma del viento (demo)\n\n**Estado:** programado (demo).\n",
        "esquema": """# LA FORMA DEL VIENTO — Guion ES (demo)

**Pregunta específica:** ¿Cómo se dibuja el viento si nadie lo puede ver?

## Capítulo 1 · Líneas de corriente
- **Pregunta:** ¿Cómo se representa algo invisible?
""",
        "guion": """# LA FORMA DEL VIENTO — Guion literario ES (demo)

## Capítulo 1 · Líneas de corriente

### cap1b01
**Voz.** El viento no se ve. Se ve lo que mueve: la hierba, las nubes, el polvo. Para estudiarlo, la meteorología inventó una forma de dibujarlo: líneas de corriente que conectan presiones y temperaturas.

### cap1b02
**Voz.** Un mapa del viento es una traducción. Cada flecha resume millones de moléculas de aire empujando en la misma dirección.
""",
        "chapters": [{"title": "Líneas de corriente", "mood": "descubrimiento", "start": "00:00", "end": "15:30", "question": "¿Cómo se representa algo invisible?",
                      "beats": [{"id": "cap1b01", "text": "El viento no se ve. Se ve lo que mueve: la hierba, las nubes, el polvo. Para estudiarlo, la meteorología inventó una forma de dibujarlo: líneas de corriente."},
                                {"id": "cap1b02", "text": "Un mapa del viento es una traducción. Cada flecha resume millones de moléculas de aire empujando en la misma dirección."}]},
                     {"title": "Presión y giro", "mood": "asombro", "start": "15:30", "end": "31:05", "question": "¿Por qué el viento gira alrededor de las borrascas?",
                      "beats": [{"id": "cap2b01", "text": "Las diferencias de presión ponen el aire en movimiento. Y la rotación de la Tierra lo desvía: por eso los ciclones giran."}]}],
        "fuentes": """# FUENTES — La forma del viento (demo)

## 1. Movimiento del aire

| # | Fuente | URL | Datos que sostiene | Nivel |
|---|---|---|---|---|
| F01 | NOAA, Global Wind Patterns | https://example.org/meridiano-demo/noaa-viento | Patrones globales de viento y células de circulación | A |
| F02 | Vallis, Atmospheric and Oceanic Fluid Dynamics (2017) | https://example.org/meridiano-demo/vallis | Ecuaciones del movimiento atmosférico | B |
| F03 | Reportaje de ejemplo sobre mapas eólicos | https://example.org/meridiano-demo/mapas-viento | Contexto sobre visualización del viento | C |
""",
        "export_video": "EP02_La_forma_del_viento_1080p24_YouTube.mp4", "short": "EP02_short_01_dibujar_el_viento.mp4",
        "clips": {0: [{"c1": (10, 46, 52), "c2": (94, 196, 176), "label": "Líneas de corriente"}, {"c1": (12, 32, 44), "c2": (244, 166, 58), "label": "Mapa de presión"}],
                  1: [{"c1": (18, 26, 52), "c2": (106, 148, 214), "label": "Giro ciclónico"}]},
        "external_clips": [], "archive": None,
        "cues": [{"track": "descubrimiento", "start": 0.5, "dur": 5.5, "src": 0.0},
                 {"track": "asombro", "start": 6.0, "dur": 6.0, "src": 0.0}],
    }
    ep3_meta = {
        "dir": "03_El_mapa_del_tiempo",
        "project": {"episode": "EP03", "title": "El mapa del tiempo",
                    "subtitle": "Medir el día antes de los relojes",
                    "question": "¿Cómo medimos el tiempo antes de los relojes?",
                    "status": "En producción", "description": "Un documental de demostración sobre sombras, estaciones y calendarios.",
                    "youtube_url": "", "estimated_duration": "18:40"},
        "readme": "# EP03 — El mapa del tiempo (demo)\n\n**Estado:** en producción (demo).\n",
        "esquema": """# EL MAPA DEL TIEMPO — Guion ES (demo)

**Pregunta específica:** ¿Cómo medimos el tiempo antes de los relojes?

## Capítulo 1 · La sombra que gira
- **Pregunta:** ¿Cómo se usa una sombra para saber la hora?
""",
        "guion": """# EL MAPA DEL TIEMPO — Guion literario ES (demo)

## Capítulo 1 · La sombra que gira

### cap1b01
**Voz.** Antes de los relojes, el tiempo se leía en el suelo. Una vara clavada en la tierra proyectaba una sombra que giraba con el sol y dividía el día en horas.

### cap1b02
**Voz.** Cada ciudad tenía su propio mediodía. Solo cuando los trenes empezaron a cruzar países hizo falta una hora común.
""",
        "chapters": [{"title": "La sombra que gira", "mood": "descubrimiento", "start": "00:00", "end": "18:40", "question": "¿Cómo se usa una sombra para saber la hora?",
                      "beats": [{"id": "cap1b01", "text": "Antes de los relojes, el tiempo se leía en el suelo. Una vara clavada en la tierra proyectaba una sombra que giraba con el sol y dividía el día en horas."},
                                {"id": "cap1b02", "text": "Cada ciudad tenía su propio mediodía. Solo cuando los trenes empezaron a cruzar países hizo falta una hora común."}]}],
        "fuentes": """# FUENTES — El mapa del tiempo (demo)

## 1. Calendarios y sombras

| # | Fuente | URL | Datos que sostiene | Nivel |
|---|---|---|---|---|
| F01 | Herodoto, Historias II (relato de los egipcios y el año solar) | https://example.org/meridiano-demo/herodoto | Uso antiguo de observaciones solares para el calendario | A |
| F02 | British Sundial Society, Introduction to Sundials | https://example.org/meridiano-demo/relojes-sol | Funcionamiento del reloj de sol y sus correcciones | B |
| F03 | Artículo de ejemplo sobre la hora ferroviaria | https://example.org/meridiano-demo/hora-trenes | Unificación de husos horarios en el siglo XIX | C |
""",
        "export_video": "", "short": "", "clips": {}, "external_clips": [], "archive": None, "cues": [],
    }
    make_episode(CANAL, 1, ep1_meta)
    make_episode(CANAL, 2, ep2_meta)
    make_episode(CANAL, 3, ep3_meta)
    total = sum(f.stat().st_size for f in CANAL.rglob("*") if f.is_file())
    print(f"Demo generado en {CANAL} · {total/1024/1024:.2f} MB")


if __name__ == "__main__":
    main()