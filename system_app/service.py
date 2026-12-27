"""Fachada de negocio del Sistema: escrituras, sellado Git, bandeja OpenCode y seeds."""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .assets_fs import AssetVersionService, GitAssetFS
from .db import Store, new_id, now_iso
from .ingest import fmt_duration, human_size, read_text
from .script_designs import (
    MAX_ATTACH_VERSION_BYTES, SCRIPT_DESIGN_KINDS, SCRIPT_DESIGN_STATUSES,
    anchor_quote, excerpt_for_export, line_numbers_for_range, media_kind, media_mime,
    normalize_text, reanchor_changes, safe_filename,
)

DEFAULT_IDENTITY: dict[str, Any] = {
    "name": "MERIDIANO",
    "tagline": "Preguntas específicas. Historias inmensas.",
    "tagline_en": "Specific questions. Vast stories.",
    "description": (
        "Documentales de alta calidad sobre ciencia, historia, tecnología, naturaleza y economía: "
        "una pregunta muy específica por episodio, respondida desde cero, con rigor y material real."
    ),
    "audience": "Adultos curiosos (25–60), hispanohablantes y angloparlantes, sin conocimiento previo del tema.",
    "voice": "El Cronista · voz sintética original canal-v1, barítono cálido ≈100 Hz, ritmo pausado.",
    "mascot": "Pedernal · búho pequeño tallado en pedernal oscuro con gafas de latón y bufanda ocre.",
    "duration": "ES 30–50 min · versión EN 45–65 min (misma producción, guion propio).",
    "languages": "Español (original) + inglés (versión propia) + subtítulos SRT/VTT en ambos.",
    "cadence": "1 documental por mes (objetivo), con biblioteca reutilizable.",
    "purpose": "Responder una pregunta concreta, formulable en una frase, desde su origen hasta sus consecuencias actuales, con fuentes verificables y material real.",
    "handle": "@MeridianoDocumentales",
    "youtube_url": "https://www.youtube.com/@MeridianoDocumentales",
    "tiktok_url": "https://www.tiktok.com/@psychecat1",
    "colors": [
        {"name": "Obsidiana", "hex": "#0B0F14", "role": "Fondo"},
        {"name": "Pizarra", "hex": "#1C2430", "role": "Secundario"},
        {"name": "Ámbar", "hex": "#F4A63A", "role": "Acento · chispa"},
        {"name": "Cobre", "hex": "#C67B2E", "role": "Apoyo"},
        {"name": "Hueso", "hex": "#F2EADF", "role": "Texto principal"},
        {"name": "Niebla", "hex": "#9AA3AD", "role": "Texto secundario"},
    ],
    "typefaces": "Fraunces (display, 500–700) + Inter (texto, 400–700). Máximo dos familias.",
}

DEFAULT_MASCOT: dict[str, Any] = {
    "name": "Pedernal",
    "species": "Búho de pedernal",
    "essence": "Un búho pequeño y digno, tallado en pedernal oscuro: la cara visible de El Cronista. Un cronista de piedra que observa, pregunta y recuerda.",
    "personality": "Curioso, sereno, preciso, con humor seco y cordial. Nunca es sabelotodo: disfruta aprendiendo en voz alta.",
    "material": "Piedra oscura facetada (obsidiana/pedernal) con grietas que brillan en ámbar, como una chispa atrapada en la piedra.",
    "features": "Ojos grandes redondos ámbar luminoso; gafas redondas de latón con montura de alambre; bufanda tejida ocre/miel con borlas, siempre puesta; cuerpo rechoncho y alas redondeadas.",
    "relation": "Es la imagen de El Cronista (voz canal-v1). Al verlo, el espectador debe «escuchar» esa voz serena y pausada.",
    "uses": "Avatar, miniaturas (pequeño, sin tapar la imagen principal), cortinillas de marca, stickers y piezas de redes. No aparece como personaje dentro del metraje salvo en la cortinilla de marca.",
    "rules": "No cambia de especie, proporciones ni edad. Nunca lleva accesorios tecnológicos ni temáticos de un episodio. Misma paleta: obsidiana #0B0F14, ámbar #F4A63A, ocre #C67B2E, hueso #F2EADF.",
    "canonical_prompt": (
        "Brand mascot character reference: 'Pedernal', a small dignified owl carved from dark flint stone, "
        "obsidian-charcoal feathers with subtle carved stone facets and a few warm amber glowing cracks, "
        "large round amber eyes with a spark of light, small round brass wire-rimmed glasses, a short ochre "
        "woven scarf around its neck, compact round body, perched calmly. Friendly, wise, curious expression. "
        "Full body, centered, three-quarter view, plain deep charcoal background, warm amber rim light, premium "
        "animated documentary studio illustration, clean shapes, soft cinematic shading, high detail, no text, "
        "no logo, no watermark."
    ),
    "image_rel": "Brand/mascota/pedernal_ref_1024.png",
    "avatar_rel": "Brand/avatar/meridiano_avatar_1024.png",
}

DEFAULT_MEMORIES = [
    ("Identidad y lema", "Marca", "MERIDIANO — «Preguntas específicas. Historias inmensas.» Documentales generales de alta calidad; la marca no se encasilla en un solo dominio.", "marca, lema, identidad", 1),
    ("Regla de material real", "Producción", "El cuerpo del documental usa material real (clips con crédito, archivo PD/CC, stock con licencia y gráficos propios). Las imágenes o videos generados con IA se usan solo para marca y marketing (miniaturas, banners, avatar, mascota), nunca dentro del metraje.", "material real, ia, magnific, creditos", 1),
    ("Voz El Cronista", "Voz", "La voz del canal es El Cronista (canal-v1, Qwen3-TTS): barítono cálido ≈100 Hz, español neutro latinoamericano, ritmo pausado de 120–125 palabras por minuto. Debe declararse que es voz sintética.", "voz, cronista, qwen3-tts", 0),
    ("Cobertura visual 100 %", "Edición", "Ninguna pantalla puede quedar con solo el fondo obsidiana. Cada hueco del timeline se cubre con animación propia, clip, imagen, tarjeta, gráfico o rótulo; QA cada ≤2 s.", "edicion, cobertura, qa", 0),
    ("Cierre abierto", "Guion", "Cada episodio cierra con «esta es una historia en desarrollo…» y una pregunta que abre el siguiente. Una sola pregunta específica por episodio, respondida desde cero.", "guion, cierre, estructura", 0),
    ("Cuidado térmico del PC", "Operación", "Antes de cargas pesadas (TTS, render, compilación) medir temperaturas. Pausar TTS si GPU ≥ 72–74 °C o CPU ≥ 82 °C; usar modo conservador, pocos hilos y pausas. Si el PC va lento o caliente, detener, medir y avisar.", "hardware, temperatura, tts", 0),
]

DEFAULT_ACCOUNTS = [
    {"platform": "YouTube", "display_name": "MERIDIANO", "handle": "@MeridianoDocumentales",
     "url": "https://www.youtube.com/@MeridianoDocumentales", "status": "Conectada",
     "followers": "29 suscriptores", "notes": "Canal principal · documentales largos, Shorts, playlists y posts de comunidad.", "sort_order": 0},
    {"platform": "TikTok", "display_name": "MERIDIANO", "handle": "@psychecat1",
     "url": "https://www.tiktok.com/@psychecat1", "status": "Conectada",
     "followers": "185 seguidores", "notes": "Usuario no modificable (@psychecat1); perfil rebrandeado como MERIDIANO.", "sort_order": 1},
    {"platform": "Reddit", "display_name": "Cuenta activa de difusión", "handle": "—",
     "url": "https://www.reddit.com/", "status": "Disponible",
     "followers": "83 de karma", "notes": "Sesión iniciada. Participar antes de compartir en comunidades con reglas de autopromoción.", "sort_order": 2},
]


def doc_path(root: Path, rel: str) -> Path:
    return Path(root) / rel


def _strip_md(text: str) -> str:
    return re.sub(r"[*_`]", "", text).strip()


def episode_dir_matches(name: str, episode: str) -> bool:
    """¿La carpeta de campaña corresponde al episodio? Acepta EP01, EP1, 01 y 1."""
    digits = re.sub(r"\D", "", str(episode or "")) or "0"
    n = digits.lstrip("0") or "0"
    pattern = rf"(?i)(?:^|[_-])(?:EP)?0?{re.escape(n)}(?:[_-]|$)"
    return re.search(pattern, name) is not None


def parse_identity_from_docs(root: Path) -> dict[str, Any]:
    identity = json.loads(json.dumps(DEFAULT_IDENTITY, ensure_ascii=False))
    tratado = read_text(Path(root) / "Brand" / "TRATADO_DEL_CANAL.md")
    field_map = {
        "nombre": "name", "lema": "tagline", "que es": "description", "audiencia": "audience",
        "voz": "voice", "mascota": "mascot", "duracion": "duration", "idiomas": "languages",
        "cadencia": "cadence",
    }
    import unicodedata
    for line in tratado.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        key = _strip_md(cells[0]).lower()
        key = "".join(ch for ch in unicodedata.normalize("NFD", key) if unicodedata.category(ch) != "Mn")
        mapped = field_map.get(key)
        if mapped and cells[1]:
            val = _strip_md(cells[1])
            if mapped == "name":
                val = val.split("(")[0].strip()
            if mapped == "tagline":
                val = val.split(" · EN")[0].strip().strip("«»").strip()
            identity[mapped] = val
    return identity


def service_bootstrap(store: Store, channel_root: Path, data_dir: Path, is_demo: bool) -> "SystemService":
    fs = GitAssetFS(channel_root, data_dir / "assets.git")
    svc = SystemService(store, channel_root, data_dir, is_demo, fs)
    svc.seed()
    return svc


class SystemService:
    def __init__(self, store: Store, channel_root: Path, data_dir: Path, is_demo: bool,
                 fs: GitAssetFS | None = None):
        self.store = store
        self.root = Path(channel_root)
        self.data_dir = Path(data_dir)
        self.is_demo = is_demo
        self.fs = fs or GitAssetFS(self.root, self.data_dir / "assets.git")
        self.versioning = AssetVersionService(store, self.fs)
        self.exports_dir = self.data_dir / "exports"
        self.exports_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ seeds
    def seed(self) -> None:
        if not self.store.kv_has("identity"):
            self.store.kv_set("identity", parse_identity_from_docs(self.root))
        if not self.store.kv_has("mascot"):
            self.store.kv_set("mascot", DEFAULT_MASCOT)
        if not self.store.kv_has("seeded_foundation"):
            if not self.store.list_accounts():
                for acc in DEFAULT_ACCOUNTS:
                    self.store.save_account(acc)
            for title, cat, body, tags, pinned in DEFAULT_MEMORIES:
                self.store.save_memory({"title": title, "category": cat, "body": body, "tags": tags,
                                        "pinned": pinned, "source": "Documento fundacional"})
            self.store.kv_set("seeded_foundation", now_iso())
        if self.is_demo and not self.store.kv_has("seeded_demo_content"):
            self._seed_demo_content()
            self.store.kv_set("seeded_demo_content", now_iso())
        self.export_inbox()

    def _seed_demo_content(self) -> None:
        """Contenido de ejemplo solo para el canal de demostración del repositorio."""
        projects = self.store.get_projects()
        if not projects:
            return
        pid = projects[0]["id"]
        first_clip = next((a for a in self.store.get_assets(pid, "clip")), None)
        first_voice = next((a for a in self.store.get_assets(pid, "voice")), None)
        first_paper = next((a for a in self.store.get_assets(pid, "paper")), None)
        project = self.store.get_project(pid) or {}
        scripts = project.get("scripts") or []
        script_rel = scripts[0]["rel_path"] if scripts else f"{project.get('dir_rel', '')}/GUION_LITERARIO_ES.md"
        comments = [
            ("content", "asset", first_clip["id"] if first_clip else "clip", f"Clip · {(first_clip or {}).get('title', 'sin título')[:38]}", "correccion",
             "El fragmento entra bien, pero el rótulo de crédito desaparece antes de terminar el plano. Mantener el crédito en pantalla durante toda la toma."),
            ("content", "asset", first_voice["id"] if first_voice else "voice", f"Voz · {(first_voice or {}).get('beat_id', 'cap1b01')}", "idea",
             "Bajar 0,5 dB la respiración inicial para que el arranque quede más limpio antes de la primera frase."),
            ("content", "script", script_rel, "Guión literario · ES", "correccion",
             "En el cierre del capítulo 2, sustituir «máquina que piensa» por una formulación técnica: los procesadores ejecutan instrucciones."),
            ("content", "paper", first_paper["id"] if first_paper else "paper", f"Fuente · {(first_paper or {}).get('code', 'F01')}", "aprobacion",
             "Dato verificado contra la fuente primaria. Mantener la fecha de consulta en la descripción del video."),
            ("marketing", "doc", "Marketing/ESTRATEGIA_MARKETING_COSTO_0.md", "Estrategia de contenido", "idea",
             "Añadir una columna de «estado de permiso» a la tabla de comunidades externas antes de la difusión."),
            ("preview", "video", "preview", "Previsualización", "correccion",
             "Revisar este plano: el rótulo se solapa con el tercio inferior donde irá el subtítulo."),
        ]
        for section, ttype, tid, label, kind, body in comments:
            self.store.add_comment(pid, section, ttype, tid, label, body, kind=kind, author="Director")
        annotations = [
            (2.2, "visual", "El rótulo de capítulo queda muy cerca del borde superior. Bajar 8 % y mantener 3 s más.", None, "abierto"),
            (4.4, "ritmo", "Este plano puede durar 1,5 s menos: la idea ya quedó clara con la animación anterior.", None, "abierto"),
            (6.0, "correccion", "El crédito en pantalla se solapa con el subtítulo. Mover a la esquina superior derecha.", {"x": 0.58, "y": 0.66, "w": 0.34, "h": 0.20}, "abierto"),
            (1.2, "elogio", "Buen ritmo de montaje y transición de sonido impecable.", None, "resuelto"),
        ]
        for t, kind, body, region, status in annotations:
            a = self.store.add_annotation(pid, t, body, kind=kind, region=region)
            if status != "abierto":
                self.store.update_annotation(a["id"], status=status)
        socials = [
            ("YouTube", "Camila R.", "¿Qué software usaste para las animaciones propias? Se ven muy limpias.", "pregunta", "EP01 · El viaje del silicio", "2026-12-23T11:20:00-03:00", "pendiente", ""),
            ("YouTube", "Andrés M.", "El capítulo 2 explica mejor la evolución de la GPU que muchos cursos. Gracias por las fuentes.", "elogio", "EP01 · El viaje del silicio", "2026-12-23T12:05:00-03:00", "pendiente", ""),
            ("YouTube", "Diego Pérez", "En 14:20 el dato de litografía EUV parece de 2024, no de 2025. ¿Pueden revisarlo?", "correccion", "EP01 · El viaje del silicio", "2026-12-23T12:40:00-03:00", "pendiente", ""),
            ("TikTok", "sofi_lee", "¿La voz es humana? Suena increíble.", "pregunta", "Short 01 · cuarzo a chip", "2026-12-23T13:02:00-03:00", "pendiente", ""),
            ("YouTube", "Promo Canal X", "GANA DINERO FÁCIL CON ESTE MÉTODO https://spam.example", "spam", "EP01 · El viaje del silicio", "2026-12-23T13:10:00-03:00", "archivado", ""),
            ("YouTube", "Valentina S.", "¿Habrá versión en inglés? Me encantaría compartirlo con colegas.", "pregunta", "EP01 · El viaje del silicio", "2026-12-23T10:02:00-03:00", "respondido",
             "¡Hola Valentina! Sí, estamos trabajando en una versión propia en inglés con la misma voz. Gracias por preguntar."),
        ]
        for platform, author, body, kind, label, when, status, reply in socials:
            c = self.store.add_social_comment(pid, author, body, kind=kind, platform=platform,
                                              target_label=label, published_at=when, status=status)
            if reply:
                self.store.update_social_comment(c["id"], reply_body=reply, replied_at=now_iso(), status="respondido")
        reports = [
            {"title": "Línea base de campaña EP01", "kind": "evaluacion", "report_date": "2026-12-23",
             "summary": "Punto de partida antes de ejecutar la campaña de costo 0: 29 suscriptores, 7 vistas y CTR 6,7 % con muestra mínima (15 impresiones).",
             "body": "# Línea base\n\n- **Canal:** 29 suscriptores.\n- **EP01:** 7 vistas, 15 impresiones, CTR 6,7 %.\n- **Shorts de referencia:** 393 vistas acumuladas.\n- **TikTok:** 185 seguidores; los 3 Shorts recién subidos arrancan en 0 vistas.\n\n> Muestra demasiado pequeña para conclusiones; sirve como línea base para medir deltas a 24 h, 72 h y 7 días."},
            {"title": "Informe IA · primeras 24 h", "kind": "informe_ia", "report_date": "2026-12-24",
             "summary": "Lectura automática de métricas y tres acciones recomendadas: replicar el Short con mejor retención, ajustar miniatura si el CTR baja de 2 % y responder comentarios con pregunta.",
             "body": "# Informe de las primeras 24 h\n\n## Señales\n- El Short 1 concentra la mayor retención; conviene reutilizar su gancho inicial.\n- El tráfico externo desde TikTok aporta vistas con retención media superior a la de la audiencia de Shorts.\n- El CTR sube de 2,5 % a 3,2 % con la miniatura B.\n\n## Veredicto\nEn ritmo: retención y CTR encaminados; el tráfico externo sigue por debajo de la meta.\n\n**Acción recomendada:** mantener la miniatura B y publicar una variante del Short 1; reforzar el CTA de suscripción en el cierre.\n\n## Acciones sugeridas\n1. Publicar un cuarto Short con el mismo formato del mejor rendimiento.\n2. Si el CTR de EP01 baja de 2 %, probar la miniatura C y esperar 48 h.\n3. Convertir cada pregunta de comentarios en una pieza corta de comunidad."},
            {"title": "Evaluación de estrategia de difusión", "kind": "analisis", "report_date": "2026-12-22",
             "summary": "Las comunidades con reglas claras de autopromoción aceptan el documental si se aporta contexto; las que prohíben enlaces propios se descartan.",
             "body": "# Evaluación de canales de difusión\n\n| Vía | Acepta | Enfoque |\n|---|---|---|\n| r/IngenieriaElectronica | Sí | Post con contexto y enlace |\n| r/tecnologia | Sí, con cautela | Resumen técnico, una sola vez |\n| r/ciencia | Condicional | Pedir permiso por modmail |\n\n**Recomendación:** priorizar 3 comunidades afines, participar antes de publicar y medir tráfico externo."},
        ]
        for rep in reports:
            self.store.save_report({"project_id": pid, **rep})

    # ------------------------------------------------------------- identity
    def get_identity(self) -> dict:
        return self.store.kv_get("identity", {}) or {}

    def save_identity(self, identity: dict) -> None:
        self.store.kv_set("identity", identity)
        self.store.log_activity(None, "memory", "Identidad del canal actualizada", identity.get("tagline", ""))
        self.export_inbox()

    def get_mascot(self) -> dict:
        return self.store.kv_get("mascot", {}) or {}

    def save_mascot(self, mascot: dict) -> None:
        self.store.kv_set("mascot", mascot)
        self.store.log_activity(None, "memory", "Ficha de Pedernal actualizada", "")
        self.export_inbox()

    # ------------------------------------------------------------- comments
    def add_comment(self, **kwargs) -> dict:
        c = self.store.add_comment(**kwargs)
        self.export_inbox()
        return c

    def update_comment(self, cid: str, **fields) -> None:
        self.store.update_comment(cid, **fields)
        self.export_inbox()

    def delete_comment(self, cid: str) -> None:
        self.store.delete_comment(cid)
        self.export_inbox()

    # ---------------------------------------------------------- annotations
    def add_annotation(self, **kwargs) -> dict:
        a = self.store.add_annotation(**kwargs)
        self.export_inbox()
        return a

    def update_annotation(self, aid: str, **fields) -> None:
        self.store.update_annotation(aid, **fields)
        self.export_inbox()

    def delete_annotation(self, aid: str) -> None:
        self.store.delete_annotation(aid)
        self.export_inbox()

    # ------------------------------------------------------ social comments
    def add_social(self, **kwargs) -> dict:
        c = self.store.add_social_comment(**kwargs)
        self.export_inbox()
        return c

    def update_social(self, cid: str, **fields) -> None:
        self.store.update_social_comment(cid, **fields)
        self.export_inbox()

    def delete_social(self, cid: str) -> None:
        self.store.delete_social_comment(cid)
        self.export_inbox()

    # --------------------------------------------------------------- others
    def save_account(self, data: dict) -> dict:
        acc = self.store.save_account(data)
        self.export_inbox()
        return acc

    def delete_account(self, aid: str) -> None:
        self.store.delete_account(aid)
        self.export_inbox()

    def save_report(self, data: dict) -> dict:
        rep = self.store.save_report(data)
        self.store.log_activity(data.get("project_id"), "report", f"Informe guardado · {rep['title']}", rep.get("kind", ""))
        self.export_inbox()
        return rep

    def delete_report(self, rid: str) -> None:
        self.store.delete_report(rid)
        self.export_inbox()

    def save_memory(self, data: dict) -> dict:
        mem = self.store.save_memory(data)
        self.store.log_activity(None, "memory", f"Memoria guardada · {mem['title']}", mem.get("category", ""))
        self.export_inbox()
        return mem

    def delete_memory(self, mid: str) -> None:
        self.store.delete_memory(mid)
        self.export_inbox()

    # ------------------------------------------------------------- overrides
    def save_asset_overrides(self, asset_id: str, overrides: dict) -> None:
        self.store.set_asset_overrides(asset_id, overrides)
        asset = self.store.get_asset(asset_id)
        self.store.log_activity(asset.get("project_id") if asset else None, "edit",
                                f"Metadatos editados · {overrides.get('title') or (asset or {}).get('title', asset_id)}",
                                asset_id)
        self.export_inbox()

    def reset_asset_overrides(self, asset_id: str) -> None:
        self.store.reset_asset_overrides(asset_id)
        self.export_inbox()

    def save_project_overrides(self, project_id: str, overrides: dict) -> None:
        self.store.update_project_overrides(project_id, overrides)
        self.store.log_activity(project_id, "edit", "Proyecto editado", ", ".join(overrides.keys()))
        self.export_inbox()

    # -------------------------------------------------------- script designs
    def _script_text(self, script_rel: str) -> str | None:
        rel = self.fs.rel_path(script_rel)
        p = self.root / rel
        return normalize_text(read_text(p)) if p.is_file() else None

    def _attach_abs(self, attachments: list[dict] | None) -> list[dict]:
        out = []
        for a in attachments or []:
            item = dict(a)
            rel = item.get("rel_path", "")
            abs_p = (self.root / rel) if rel else None
            item["abs_path"] = str(abs_p) if abs_p else ""
            item["exists"] = bool(abs_p and abs_p.is_file())
            out.append(item)
        return out

    def list_script_designs(self, project_id: str | None = None, script_rel: str | None = None,
                            status: str | None = None) -> list[dict]:
        rel = self.fs.rel_path(script_rel) if script_rel else None
        return self.store.list_script_designs(project_id=project_id, script_rel=rel, status=status)

    def add_script_design(self, project_id: str, script_rel: str, quote: str = "",
                          start_offset: int | None = None, end_offset: int | None = None,
                          title: str = "", description: str = "", kind: str = "visual",
                          author: str = "Director", source_text: str | None = None) -> dict:
        if not self.store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in SCRIPT_DESIGN_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(SCRIPT_DESIGN_KINDS)}")
        rel = self.fs.rel_path(script_rel)
        if source_text is not None:
            text = normalize_text(source_text)
        else:
            text = self._script_text(rel) or ""
        quote = normalize_text(quote)
        if not quote.strip() and start_offset is not None and end_offset is not None and text:
            s = max(0, min(int(start_offset), len(text)))
            e = max(s, min(int(end_offset), len(text)))
            quote = text[s:e]
        if not quote.strip():
            raise ValueError("La cita del fragmento no puede estar vacía.")
        if start_offset is not None and end_offset is not None:
            s, e = int(start_offset), int(end_offset)
            if text and (s < 0 or e > len(text) or text[s:e] != quote):
                s, e, ok = anchor_quote(text, quote, start_offset=s, end_offset=e)
            else:
                ok = bool(text) and text[s:e] == quote
            if not text:
                ok = True
        else:
            s, e, ok = anchor_quote(text, quote)
        if text:
            ls, le = line_numbers_for_range(text, s, e)
        else:
            ls, le = 0, 0
        d = self.store.add_script_design(
            project_id=project_id, script_rel=rel, quote=quote, start_offset=s, end_offset=e,
            line_start=ls, line_end=le, title=title, description=description, kind=kind,
            anchor_ok=ok, author=author,
        )
        self.store.log_activity(project_id, "design",
                                f"Diseño visual creado · {title.strip() or excerpt_for_export(quote, 60)}", rel)
        self.export_inbox()
        return d

    def update_script_design(self, design_id: str, **fields) -> dict:
        d = self.store.get_script_design(design_id)
        if not d:
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        clean: dict[str, Any] = {}
        for k in ("title", "description"):
            if k in fields and fields[k] is not None:
                clean[k] = str(fields[k]).strip()
        if "kind" in fields and fields["kind"] is not None:
            if fields["kind"] not in SCRIPT_DESIGN_KINDS:
                raise ValueError(f"kind inválido: {fields['kind']}. Usa: {sorted(SCRIPT_DESIGN_KINDS)}")
            clean["kind"] = fields["kind"]
        if "status" in fields and fields["status"] is not None:
            if fields["status"] not in SCRIPT_DESIGN_STATUSES:
                raise ValueError(f"status inválido: {fields['status']}. Usa: {sorted(SCRIPT_DESIGN_STATUSES)}")
            clean["status"] = fields["status"]
        if "script_rel" in fields and fields["script_rel"] is not None:
            clean["script_rel"] = self.fs.rel_path(fields["script_rel"])
        if "quote" in fields and fields["quote"] is not None:
            clean["quote"] = normalize_text(fields["quote"])
            if not clean["quote"].strip():
                raise ValueError("La cita del fragmento no puede estar vacía.")
        needs_anchor = any(k in fields for k in ("quote", "start_offset", "end_offset", "script_rel"))
        if needs_anchor:
            rel = clean.get("script_rel", d["script_rel"])
            quote = clean.get("quote", d["quote"])
            hint_s = fields.get("start_offset", None if "quote" in clean else d["start_offset"])
            hint_e = fields.get("end_offset", None if "quote" in clean else d["end_offset"])
            text = self._script_text(rel)
            if text is not None:
                s, e, ok = anchor_quote(text, quote, hint_s, hint_e)
                ls, le = line_numbers_for_range(text, s, e)
                clean.update({"quote": quote, "start_offset": s, "end_offset": e,
                              "line_start": ls, "line_end": le, "anchor_ok": ok})
            else:
                clean.update({"quote": quote,
                              "start_offset": int(hint_s if hint_s is not None else d["start_offset"]),
                              "end_offset": int(hint_e if hint_e is not None else d["end_offset"]),
                              "anchor_ok": True})
        if not clean:
            return d
        self.store.update_script_design(design_id, **clean)
        self.store.log_activity(d["project_id"], "design",
                                f"Diseño visual actualizado · {clean.get('title') or d.get('title') or design_id}",
                                ", ".join(sorted(clean.keys())))
        self.export_inbox()
        return self.store.get_script_design(design_id)  # type: ignore[return-value]

    def resolve_script_design(self, design_id: str, note: str = "") -> dict:
        d = self.store.get_script_design(design_id)
        if not d:
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        self.store.update_script_design(design_id, status="implementado")
        if note.strip():
            self.store.log_activity(d["project_id"], "mcp",
                                    f"Diseño visual implementado · {d.get('title') or design_id}", note.strip())
        self.export_inbox()
        return self.store.get_script_design(design_id)  # type: ignore[return-value]

    def reopen_script_design(self, design_id: str) -> dict:
        d = self.store.get_script_design(design_id)
        if not d:
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        self.store.update_script_design(design_id, status="abierto")
        self.export_inbox()
        return self.store.get_script_design(design_id)  # type: ignore[return-value]

    def delete_script_design(self, design_id: str, remove_files: bool = True) -> bool:
        d = self.store.get_script_design(design_id)
        if not d:
            return False
        project = self.store.get_project(d["project_id"]) or {}
        design_dir_rel = f"{str(project.get('dir_rel', '')).strip('/')}/diseno_visual/{design_id}"
        if remove_files:
            for att in d.get("attachments") or []:
                rel = att.get("rel_path", "")
                if rel.startswith(design_dir_rel + "/"):
                    try:
                        (self.root / rel).unlink(missing_ok=True)
                    except OSError:
                        pass
            folder = self.root / design_dir_rel
            try:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                pass
        self.store.delete_script_design(design_id)
        self.store.log_activity(d["project_id"], "design",
                                f"Diseño visual eliminado · {d.get('title') or design_id}", d.get("script_rel", ""))
        self.export_inbox()
        return True

    def reanchor_script_designs(self, script_rel: str, new_text: str | None = None) -> int:
        rel = self.fs.rel_path(script_rel)
        designs = self.store.list_script_designs(script_rel=rel)
        if not designs:
            return 0
        text = normalize_text(new_text) if new_text is not None else (self._script_text(rel) or "")
        changes = reanchor_changes(designs, text)
        for ch in changes:
            did = ch.pop("id")
            self.store.update_script_design(did, **ch)
        return len(changes)

    def attach_design_media(self, design_id: str, source_path: str | Path) -> dict:
        d = self.store.get_script_design(design_id)
        if not d:
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        src = Path(source_path).expanduser()
        if not src.is_file():
            raise FileNotFoundError(str(src))
        kind = media_kind(src)
        if kind == "otro":
            raise ValueError("Solo se admiten imágenes (.png, .jpg, .webp, .gif, .bmp, .tif, .svg) o videos (.mp4, .mov, .mkv, .webm, .avi, .m4v).")
        project = self.store.get_project(d["project_id"]) or {}
        if not project.get("dir_rel"):
            raise ValueError("El proyecto no tiene carpeta en el canal.")
        dest_dir = self.root / project["dir_rel"] / "diseno_visual" / design_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        base = safe_filename(src.name)
        dest = dest_dir / base
        n = 2
        while dest.exists():
            p = Path(base)
            dest = dest_dir / f"{p.stem}_{n}{p.suffix}"
            n += 1
        shutil.copy2(src, dest)
        rel = dest.relative_to(self.root).as_posix()
        att = {"id": new_id("ad_"), "name": src.name, "rel_path": rel, "kind": kind,
               "mime": media_mime(dest), "size": dest.stat().st_size, "added_at": now_iso()}
        self.store.update_script_design(design_id, attachments=list(d.get("attachments") or []) + [att])
        versioned = False
        if att["size"] <= MAX_ATTACH_VERSION_BYTES:
            try:
                self.versioning.snapshot(dest, f"Adjunto de diseño visual · {d.get('title') or design_id}",
                                         project_id=d["project_id"], auto=False)
                versioned = True
            except Exception:
                versioned = False
        self.store.log_activity(d["project_id"], "design", f"Adjunto añadido al diseño · {src.name}", d.get("script_rel", ""))
        self.export_inbox()
        out = dict(att)
        out["abs_path"] = str(dest)
        out["exists"] = True
        out["versioned"] = versioned
        return out

    def remove_design_attachment(self, design_id: str, attachment_id: str) -> bool:
        d = self.store.get_script_design(design_id)
        if not d:
            return False
        atts = list(d.get("attachments") or [])
        target = next((a for a in atts if a.get("id") == attachment_id or a.get("rel_path") == attachment_id), None)
        if not target:
            return False
        remaining = [a for a in atts if a is not target]
        self.store.update_script_design(design_id, attachments=remaining)
        project = self.store.get_project(d["project_id"]) or {}
        design_dir_rel = f"{str(project.get('dir_rel', '')).strip('/')}/diseno_visual/{design_id}"
        rel = target.get("rel_path", "")
        if rel.startswith(design_dir_rel + "/"):
            try:
                (self.root / rel).unlink(missing_ok=True)
            except OSError:
                pass
            folder = self.root / design_dir_rel
            try:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                pass
        self.store.log_activity(d["project_id"], "design",
                                f"Adjunto quitado del diseño · {target.get('name', '')}", d.get("script_rel", ""))
        self.export_inbox()
        return True

    # ----------------------------------------------------------- text files
    def save_text_file(self, rel_path: str, content: str, project_id: str | None,
                       message: str, author: str = "Director") -> dict:
        """Guarda un archivo de texto versionando antes su contenido anterior."""
        path = self.root / rel_path
        old = read_text(path) if path.exists() else None
        snap = None
        if old is not None and old != content:
            snap = self.versioning.snapshot(path, f"Auto: antes de editar · {Path(rel_path).name}",
                                          project_id=project_id, auto=True, author="Sistema")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp_system")
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
        reanchored = 0
        try:
            reanchored = self.reanchor_script_designs(rel_path, content)
        except Exception:
            reanchored = 0
        self.store.log_activity(project_id, "edit", f"Documento guardado · {Path(rel_path).name}", message)
        self.export_inbox()
        return {"saved": True, "previous_snapshot": snap, "rel_path": rel_path,
                "designs_reanchored": reanchored}

    # ------------------------------------------------------------- versions
    def snapshot_asset(self, rel_path: str, message: str, project_id: str | None = None,
                       asset_id: str | None = None, auto: bool = False) -> dict:
        info = self.versioning.snapshot(self.root / rel_path, message, project_id=project_id,
                                      asset_id=asset_id, auto=auto)
        self.export_inbox()
        return info

    def restore_version(self, rel_path: str, commit: str, project_id: str | None = None,
                        asset_id: str | None = None) -> dict:
        info = self.versioning.restore_and_snapshot(rel_path, commit,
                                                  f"Restauración de versión {commit[:10]} · {Path(rel_path).name}",
                                                  project_id=project_id, asset_id=asset_id)
        self.export_inbox()
        return info

    def versions(self, rel_path: str | None = None, project_id: str | None = None, limit: int = 200) -> list[dict]:
        """Lista versiones registradas (misma firma que AssetVersionService.versions)."""
        return self.versioning.versions(rel_path=rel_path, project_id=project_id, limit=limit)

    # ---------------------------------------------------------------- PDFs
    def attach_pdf(self, asset: dict, source_pdf: str | Path) -> str:
        src = Path(source_pdf)
        if not src.is_file():
            raise FileNotFoundError(str(src))
        project = self.store.get_project(asset["project_id"])
        ep_dir = self.root / project["dir_rel"]
        dest_dir = ep_dir / "fuentes_pdf"
        dest_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", src.name)
        dest = dest_dir / safe
        if dest.exists() and dest.resolve() != src.resolve():
            stem, suffix = dest.stem, dest.suffix
            n = 2
            while dest.exists():
                dest = dest_dir / f"{stem}_{n}{suffix}"
                n += 1
        if dest.resolve() != src.resolve():
            shutil.copy2(src, dest)
        rel = dest.relative_to(self.root).as_posix()
        self.store.set_asset_overrides(asset["id"], {"pdf_rel": rel, "has_pdf": True})
        try:
            self.versioning.snapshot(dest, f"PDF adjuntado · {asset.get('title', asset['id'])}",
                                   project_id=asset["project_id"], asset_id=asset["id"], auto=False)
        except Exception:
            pass
        self.store.log_activity(asset["project_id"], "pdf", f"PDF adjuntado · {dest.name}", asset.get("title", ""))
        self.export_inbox()
        return rel

    # -------------------------------------------------------------- OpenCode
    def find_marketing_docs(self, project: dict | None = None) -> list[dict]:
        docs: list[dict] = []
        marketing_dir = self.root / "Marketing"
        if not marketing_dir.is_dir():
            return docs
        if project:
            candidates: list[Path] = []
            ep = project.get("episode", "").upper()
            for d in sorted(marketing_dir.iterdir()):
                if d.is_dir() and episode_dir_matches(d.name, ep):
                    camp = d / "CAMPANA.md"
                    if camp.is_file():
                        candidates.append(camp)
                    else:
                        md = sorted(d.glob("*.md"))
                        if md:
                            candidates.append(md[0])
            for p in candidates:
                docs.append({"key": p.relative_to(self.root).as_posix(),
                             "label": "Campaña · " + project.get("episode", p.parent.name),
                             "rel_path": p.relative_to(self.root).as_posix(), "group": "Campaña del episodio"})
        for name, label in (("ESTRATEGIA_MARKETING_COSTO_0.md", "Estrategia de marketing · costo 0"),
                            ("VIAS_DIFUSION_ACEPTADAS.md", "Vías de difusión aceptadas")):
            p = marketing_dir / name
            if p.is_file() and not any(d["rel_path"] == p.relative_to(self.root).as_posix() for d in docs):
                docs.append({"key": p.relative_to(self.root).as_posix(), "label": label,
                             "rel_path": p.relative_to(self.root).as_posix(), "group": "Estrategia general"})
        return docs

    def campaign_info(self, project: dict) -> dict:
        """Lee la campaña del episodio (CAMPANA.md + JSON de baseline/resultados)."""
        from .ingest import read_json
        info: dict = {"campaign_doc": "", "baseline": None, "checkpoints": [], "baseline_file": ""}
        marketing_dir = self.root / "Marketing"
        if not marketing_dir.is_dir() or not project:
            return info
        ep = project.get("episode", "").upper()
        for d in sorted(marketing_dir.iterdir()):
            if d.is_dir() and episode_dir_matches(d.name, ep):
                camp = d / "CAMPANA.md"
                if camp.is_file() and not info["campaign_doc"]:
                    info["campaign_doc"] = camp.relative_to(self.root).as_posix()
                if info["baseline"] is None:
                    for jf in sorted(d.glob("baseline*.json")):
                        info["baseline"] = read_json(jf, None)
                        info["baseline_file"] = jf.relative_to(self.root).as_posix()
                        break
                res_dir = d / "resultados"
                if res_dir.is_dir():
                    for jf in sorted(res_dir.glob("*.json")):
                        data = read_json(jf, None)
                        if isinstance(data, dict):
                            info["checkpoints"].append(data)
        return info

    # ----------------------------------------------------------- scorecards
    def list_campaigns(self) -> list[dict]:
        """Campañas de marketing encontradas en Marketing/ (CAMPANA_EPxx_...)."""
        marketing_dir = self.root / "Marketing"
        out: list[dict] = []
        if not marketing_dir.is_dir():
            return out
        projects = {p["id"]: p for p in self.store.get_projects()}
        for d in sorted(marketing_dir.iterdir()):
            if not d.is_dir():
                continue
            camp_md = d / "CAMPANA.md"
            baselines = sorted(d.glob("baseline*.json"))
            res_dir = d / "resultados"
            has_res = res_dir.is_dir() and any(res_dir.glob("*.json"))
            if not (camp_md.is_file() or baselines or has_res or d.name.upper().startswith("CAMPANA_EP")):
                continue
            m = re.search(r"EP(\d{1,2})", d.name, re.I)
            if not m:
                continue
            ep = f"EP{int(m.group(1)):02d}"
            pid = f"ep{int(m.group(1)):02d}"
            proj = projects.get(pid, {})
            md_text = read_text(camp_md) if camp_md.is_file() else ""
            title = ""
            mt = re.search(r"^#\s+(.+)$", md_text, re.M)
            if mt:
                title = re.sub(r"[*_`]", "", mt.group(1)).strip()
                title = re.sub(r"\s*\(MERIDIANO\)\s*$", "", title)
            score_rel = (d / "scorecard.json").relative_to(self.root).as_posix()
            out.append({
                "project_id": pid, "episode": ep, "dir": d.relative_to(self.root).as_posix(),
                "dir_name": d.name, "title": title or f"Campaña {ep}",
                "project_title": proj.get("title", ""),
                "doc": camp_md.relative_to(self.root).as_posix() if camp_md.is_file() else "",
                "baseline_file": baselines[0].relative_to(self.root).as_posix() if baselines else "",
                "n_checkpoints": len(list(res_dir.glob("*.json"))) if res_dir.is_dir() else 0,
                "has_scorecard": (d / "scorecard.json").is_file(),
                "scorecard_rel": score_rel,
            })
        # una campaña por episodio (la primera en orden; ignora carpetas auxiliares sin CAMPANA.md)
        seen: set[str] = set()
        dedup: list[dict] = []
        out.sort(key=lambda c: (0 if c["doc"] else 1, c["episode"], c["dir"]))
        for c in out:
            if c["project_id"] in seen:
                continue
            seen.add(c["project_id"])
            dedup.append(c)
        dedup.sort(key=lambda c: c["episode"])
        return dedup

    def campaign_for_project(self, project: dict) -> dict | None:
        if not project:
            return None
        pid = project.get("id")
        for c in self.list_campaigns():
            if c["project_id"] == pid:
                return c
        return None

    def _resolve_campaign(self, project_id: str, campaign_dir: str | None = None) -> dict:
        camp = None
        if campaign_dir:
            key = str(campaign_dir).rstrip("/")
            for c in self.list_campaigns():
                if c["dir"] == key or c["dir_name"] == key or self.root / key == self.root / c["dir"]:
                    camp = c
                    break
            if camp is None:
                # permitir una ruta relativa directa bajo Marketing/
                cand = self.root / key
                if (cand / "CAMPANA.md").is_file() or (cand / "resultados").is_dir() or list(cand.glob("baseline*.json")):
                    m = re.search(r"EP(\d{1,2})", cand.name, re.I)
                    ep = f"EP{int(m.group(1)):02d}" if m else project_id.upper()
                    pid = f"ep{int(m.group(1)):02d}" if m else project_id
                    camp = {"project_id": pid, "episode": ep, "dir": cand.relative_to(self.root).as_posix(),
                            "dir_name": cand.name, "title": f"Campaña {ep}", "num_checkpoints": 0}
        if camp is None:
            proj = self.store.get_project(project_id) or {"id": project_id, "episode": project_id.upper()}
            camp = self.campaign_for_project(proj)
        if camp is None:
            raise ValueError(f"No se encontró una campaña de marketing para {project_id} en {self.root / 'Marketing'}")
        return camp

    def get_scorecard(self, project_id: str, campaign_dir: str | None = None, rebuild: bool = False) -> dict | None:
        """Devuelve el scorecard de la campaña (desde scorecard.json o regenerándolo)."""
        try:
            camp = self._resolve_campaign(project_id, campaign_dir)
        except ValueError:
            return None
        cdir = self.root / camp["dir"]
        path = cdir / "scorecard.json"
        data: dict | None = None
        if not rebuild and path.is_file():
            try:
                loaded = json.loads(read_text(path))
                if isinstance(loaded, dict) and loaded.get("schema") == "meridiano.scorecard/1":
                    data = loaded
            except Exception:
                data = None
        if data is None:
            data = self.rebuild_scorecard(project_id, campaign_dir=camp["dir"])
        else:
            self.store.save_scorecard(camp["project_id"], (cdir / "scorecard.json").relative_to(self.root).as_posix(), data)
        return data

    def rebuild_scorecard(self, project_id: str, campaign_dir: str | None = None,
                          manual: dict | None = None) -> dict:
        """Regenera scorecard.json desde CAMPANA.md, baseline, checkpoints e informes.

        Conserva la sección `manual` existente salvo que se pase explícitamente.
        Versiona el contenido anterior en Git local si el archivo cambia.
        """
        from .marketing_scorecard import build_scorecard, scorecard_to_json, validate_scorecard
        camp = self._resolve_campaign(project_id, campaign_dir)
        cdir = self.root / camp["dir"]
        proj = self.store.get_project(camp["project_id"]) or self.store.get_project(project_id) or {
            "id": camp["project_id"], "episode": camp["episode"], "title": camp.get("project_title", "")}
        reports = self.store.list_reports(camp["project_id"])
        data = build_scorecard(self.root, proj, camp["dir"], reports=reports, manual=manual)
        errors = validate_scorecard(data)
        if errors:
            raise ValueError("Scorecard inválido: " + "; ".join(errors[:5]))
        path = cdir / "scorecard.json"
        rel = path.relative_to(self.root).as_posix()
        content = scorecard_to_json(data)
        existed = path.is_file()
        old = read_text(path) if existed else None
        if old != content:
            if existed:
                # asegura que el estado anterior esté en Git (si ya lo estaba, no duplica)
                try:
                    self.versioning.snapshot(path, "Auto: antes de editar · scorecard.json",
                                             project_id=camp["project_id"], auto=True, author="Sistema")
                except Exception:
                    pass
            tmp = path.with_name(path.name + ".tmp_system")
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, path)
            edited = manual is not None and bool(manual)
            msg = (f"Scorecard editado a mano · {camp['episode']}" if edited
                   else (f"Scorecard actualizado · {camp['episode']}" if existed
                         else f"Scorecard inicial · {camp['episode']}"))
            try:
                self.versioning.snapshot(path, msg, project_id=camp["project_id"], auto=False)
            except Exception:
                pass
            self.store.log_activity(camp["project_id"], "scorecard",
                                    f"Scorecard {'editado' if edited else 'regenerado'} · {camp['episode']}",
                                    f"score {data.get('score', {}).get('value')}")
        self.store.save_scorecard(camp["project_id"], rel, data)
        self.export_inbox()
        return data

    def save_scorecard_manual(self, project_id: str, manual: dict, campaign_dir: str | None = None) -> dict:
        """Guarda ediciones manuales (resumen, acción, metas/pesos) y regenera el scorecard."""
        if not isinstance(manual, dict):
            raise ValueError("manual debe ser un objeto JSON")
        allowed = {"resumen", "veredicto", "accion_recomendada", "goals"}
        clean = {k: v for k, v in manual.items() if k in allowed}
        if "goals" in clean:
            if not isinstance(clean["goals"], dict):
                raise ValueError("manual.goals debe ser un objeto {id: {target, weight, label}}")
            fixed = {}
            for gid, ov in clean["goals"].items():
                if not isinstance(ov, dict):
                    continue
                item = {}
                if ov.get("target") not in (None, ""):
                    try:
                        item["target"] = float(ov["target"])
                    except (TypeError, ValueError):
                        raise ValueError(f"target inválido para {gid}: {ov.get('target')!r}")
                if ov.get("weight") not in (None, ""):
                    try:
                        w = float(ov["weight"])
                        if w <= 0:
                            raise ValueError
                        item["weight"] = w
                    except (TypeError, ValueError):
                        raise ValueError(f"weight inválido para {gid}: {ov.get('weight')!r}")
                if ov.get("label"):
                    item["label"] = str(ov["label"]).strip()
                if item:
                    fixed[str(gid)] = item
            clean["goals"] = fixed
        for k in ("resumen", "veredicto", "accion_recomendada"):
            if k in clean:
                clean[k] = str(clean[k] or "").strip()
        clean = {k: v for k, v in clean.items() if v not in ("", {}, None)}
        return self.rebuild_scorecard(project_id, campaign_dir=campaign_dir, manual=clean)

    # ----------------------------------------------------------- scorecard export

    def _scorecard_export_target(self, camp: dict, ext: str, output_path: str | None, overwrite: bool) -> Path:
        """Resuelve la ruta de salida de un export del scorecard (por defecto Marketing/INFORMES)."""
        if output_path:
            p = Path(str(output_path)).expanduser()
            path = p if p.is_absolute() else (self.root / p)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and not overwrite:
                raise ValueError(f"El archivo ya existe: {path} (usa overwrite=true para reemplazarlo).")
            return path
        out_dir = self.root / "Marketing" / "INFORMES"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        ep = str(camp.get("episode") or camp.get("project_id") or "campaña").replace(" ", "_")
        base = f"scorecard_{ep}_{stamp}"
        path = out_dir / f"{base}.{ext}"
        n = 2
        while path.exists():
            path = out_dir / f"{base}-{n}.{ext}"
            n += 1
        return path

    def _write_scorecard_export(self, camp: dict, data: dict, fmt: str, payload: bytes,
                                output_path: str | None, overwrite: bool) -> dict:
        path = self._scorecard_export_target(camp, fmt, output_path, overwrite)
        tmp = path.with_name(path.name + ".tmp_system")
        tmp.write_bytes(payload)
        os.replace(tmp, path)
        rel = str(path)
        inside = False
        try:
            rel = path.resolve().relative_to(self.root.resolve()).as_posix()
            inside = True
        except ValueError:
            pass
        versioned = False
        if inside:
            try:
                self.versioning.snapshot(
                    path, f"Scorecard exportado ({fmt.upper()}) · {camp.get('episode') or camp.get('project_id')}",
                    project_id=camp.get("project_id"), auto=False,
                )
                versioned = True
            except Exception:
                pass
        try:
            self.store.log_activity(camp.get("project_id") or "", "scorecard",
                                    f"Scorecard exportado ({fmt.upper()}) · {camp.get('episode') or ''}", rel)
        except Exception:
            pass
        sc = data.get("score") or {}
        return {
            "project_id": camp.get("project_id") or data.get("project_id"),
            "episode": camp.get("episode"),
            "format": fmt,
            "path": str(path),
            "rel_path": rel,
            "size": len(payload),
            "versioned": versioned,
            "generated_at": data.get("generated_at"),
            "score": sc.get("value"),
            "band": sc.get("band"),
        }

    def export_scorecard(self, project_id: str, fmt: str = "pdf", campaign_dir: str | None = None,
                         output_path: str | None = None, overwrite: bool = False) -> dict:
        """Exporta el scorecard como PDF o HTML (por defecto en Marketing/INFORMES) y lo versiona en Git local."""
        fmt = str(fmt or "pdf").lower().lstrip(".")
        if fmt not in ("pdf", "html"):
            raise ValueError("Formato no soportado. Usa 'pdf' o 'html' (el PNG se exporta desde la UI).")
        data = self.get_scorecard(project_id, campaign_dir=campaign_dir)
        if data is None:
            raise ValueError(f"No hay campaña de marketing para {project_id}.")
        camp = self._resolve_campaign(project_id, campaign_dir)
        from .scorecard_export import build_scorecard_html, render_pdf_bytes
        html_text = build_scorecard_html(data)
        payload = render_pdf_bytes(html_text) if fmt == "pdf" else html_text.encode("utf-8")
        return self._write_scorecard_export(camp, data, fmt, payload, output_path, overwrite)

    def save_scorecard_png(self, project_id: str, png_bytes: bytes, campaign_dir: str | None = None,
                           output_path: str | None = None, overwrite: bool = False) -> dict:
        """Guarda una captura PNG del panel Scorecard (desde la UI), la versiona y registra la actividad."""
        if not isinstance(png_bytes, (bytes, bytearray)) or not bytes(png_bytes).startswith(b"\x89PNG"):
            raise ValueError("El archivo no es un PNG válido.")
        data = self.get_scorecard(project_id, campaign_dir=campaign_dir)
        if data is None:
            raise ValueError(f"No hay campaña de marketing para {project_id}.")
        camp = self._resolve_campaign(project_id, campaign_dir)
        return self._write_scorecard_export(camp, data, "png", bytes(png_bytes), output_path, overwrite)

    def export_inbox(self) -> None:
        store = self.store
        lines: list[str] = []
        lines.append("# Bandeja de OpenCode — MERIDIANO System")
        lines.append("")
        lines.append(f"_Generado automáticamente por System el {now_iso()}._")
        lines.append("")
        lines.append("Esta bandeja es el contrato de comunicación entre la interfaz y OpenCode. "
                     "Todo lo que se escribe o anota en System queda aquí en texto plano; "
                     "la base estructurada vive en `system.sqlite3`.")
        lines.append("")
        lines.append(f"- **Canal:** `{self.root}`")
        lines.append(f"- **Datos locales:** `{self.data_dir}`")
        lines.append(f"- **Repositorio Git de assets:** `{self.fs.git_dir}`")
        lines.append("")

        projects = {p["id"]: p for p in store.get_projects()}
        comments = [c for c in store.list_comments() if c["status"] != "resuelto"]
        anns_by_proj: dict[str, list[dict]] = {}
        for pid in projects:
            for a in store.list_annotations(pid):
                if a["status"] != "resuelto":
                    anns_by_proj.setdefault(pid, []).append(a)
        socials = [s for pid in projects for s in store.list_social_comments(pid) if s["status"] == "pendiente"]
        designs_open: list[tuple[dict, dict]] = []
        for pid, proj in projects.items():
            for d in store.list_script_designs(pid):
                if d["status"] == "abierto":
                    designs_open.append((proj, d))

        lines.append("## 1. Comentarios abiertos ({})".format(len(comments)))
        lines.append("")
        section_names = {"content": "Contenido", "marketing": "Marketing", "preview": "Previsualización"}
        for section in ("content", "marketing", "preview"):
            subset = [c for c in comments if c["section"] == section]
            if not subset:
                continue
            lines.append(f"### {section_names.get(section, section)}")
            lines.append("")
            for c in subset:
                proj = projects.get(c["project_id"], {})
                prefix = f"{proj.get('episode', c['project_id'])} · " if proj else ""
                lines.append(
                    f"- [ ] **{c['kind']}** · {prefix}{c['target_label']} — {c['body']}  "
                    f"\n  `{c['id']}` · {c['author']} · {c['created_at'][:16].replace('T', ' ')} · estado: {c['status']}"
                )
            lines.append("")
        if not comments:
            lines.append("_Sin comentarios abiertos._")
            lines.append("")

        total_anns = sum(len(v) for v in anns_by_proj.values())
        lines.append(f"## 2. Anotaciones de previsualización abiertas ({total_anns})")
        lines.append("")
        if not total_anns:
            lines.append("_Sin anotaciones abiertas._")
        for pid, anns in anns_by_proj.items():
            proj = projects.get(pid, {})
            lines.append(f"### {proj.get('episode', pid)} · {proj.get('title', '')}")
            lines.append("")
            for a in anns:
                region = ""
                if a.get("region"):
                    r = a["region"]
                    region = f" · zona x={r['x']:.2f}, y={r['y']:.2f}, w={r['w']:.2f}, h={r['h']:.2f}"
                lines.append(f"- [ ] **{fmt_duration(a['t'])}** · {a['kind']}{region} — {a['body']}  "
                             f"\n  `{a['id']}` · estado: {a['status']}")
            lines.append("")

        lines.append(f"## 3. Diseños visuales del guion abiertos ({len(designs_open)})")
        lines.append("")
        if not designs_open:
            lines.append("_Sin diseños visuales abiertos._")
            lines.append("")
        else:
            current_script = None
            for proj, d in designs_open:
                if d["script_rel"] != current_script:
                    current_script = d["script_rel"]
                    ep = proj.get("episode", d["project_id"])
                    lines.append(f"### {ep} · {proj.get('title', '')} · `{d['script_rel']}`")
                    lines.append("")
                title = d.get("title") or "Diseño sin título"
                ls, le = d.get("line_start"), d.get("line_end")
                loc = f"líneas {ls}–{le}" if ls else "fragmento"
                ok_txt = "ok" if d.get("anchor_ok") else "no localizado en el texto actual"
                lines.append(f"- [ ] **{title}** · tipo: {d['kind']} · estado: {d['status']}")
                lines.append(f"  - Fragmento ({loc}, offsets {d.get('start_offset', 0)}–{d.get('end_offset', 0)}): "
                             f"«{excerpt_for_export(d.get('quote', ''))}»")
                if d.get("description"):
                    desc = d["description"].replace("\n", "  \n    ")
                    lines.append(f"  - Descripción visual: {desc}")
                atts = self._attach_abs(d.get("attachments") or [])
                if atts:
                    parts = []
                    for a in atts:
                        missing = "" if a.get("exists") else ", faltante"
                        parts.append(f"`{a.get('rel_path', '')}` ({a.get('kind', 'archivo')}, "
                                     f"{human_size(a.get('size', 0))}{missing})")
                    lines.append("  - Adjuntos: " + " · ".join(parts))
                lines.append(f"  - `{d['id']}` · {d.get('author', 'Director')} · "
                             f"{d['created_at'][:16].replace('T', ' ')} · ancla: {ok_txt}")
            lines.append("")

        lines.append(f"## 4. Comentarios de redes pendientes de respuesta ({len(socials)})")
        lines.append("")
        if not socials:
            lines.append("_Sin comentarios pendientes._")
        for s in socials:
            proj = projects.get(s["project_id"], {})
            lines.append(f"- [ ] **{s['platform']}** · {proj.get('episode', '')} · {s['kind']} · "
                         f"**{s['author']}**: {s['body']}  \n  `{s['id']}` · respuesta pendiente")
        lines.append("")

        memories = store.list_memories()
        lines.append(f"## 5. Memorias activas ({len(memories)})")
        lines.append("")
        for m in memories:
            pin = "📌 " if m["pinned"] else ""
            lines.append(f"- {pin}**{m['title']}** ({m['category']}) — {m['body']}")
        lines.append("")

        overrides = []
        for pid in projects:
            for asset in store.get_assets(pid):
                if asset.get("_overrides"):
                    overrides.append((pid, asset))
        if overrides:
            lines.append(f"## 6. Metadatos editados manualmente ({len(overrides)})")
            lines.append("")
            for pid, asset in overrides:
                keys = ", ".join(asset["_overrides"].keys())
                lines.append(f"- **{pid}** · {asset.get('title', asset['id'])} (`{asset['id']}`): {keys}")
            lines.append("")

        scorecards = store.list_scorecards()
        if scorecards:
            lines.append(f"## 6. Scorecards de campaña ({len(scorecards)})")
            lines.append("")
            for sc in scorecards:
                val = sc.get("score")
                lines.append(f"- **{sc.get('episode') or sc['project_id']}** · score {val if val is not None else '—'}/100 "
                             f"({sc.get('band') or 'sin_datos'}) · `{sc['rel_path']}`")
            lines.append("")

        inbox_path = self.exports_dir / "opencode_inbox.md"
        inbox_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        payload = {
            "generado_en": now_iso(),
            "canal": str(self.root),
            "data_dir": str(self.data_dir),
            "git_dir": str(self.fs.git_dir),
            "comentarios_abiertos": comments,
            "anotaciones_abiertas": anns_by_proj,
            "disenos_guion_abiertos": [
                {
                    **d,
                    "project_label": f"EP{proj.get('episode', d['project_id'])} · {proj.get('title', '')}".strip(),
                    "attachments": self._attach_abs(d.get("attachments") or []),
                }
                for proj, d in designs_open
            ],
            "comentarios_redes_pendientes": socials,
            "memorias": memories,
            "scorecards": [
                {"project_id": sc["project_id"], "rel_path": sc["rel_path"], "score": sc.get("score"), "band": sc.get("band")}
                for sc in store.list_scorecards()
            ],
            "overrides": [{"project_id": pid, "asset_id": a["id"], "overrides": a["_overrides"]} for pid, a in overrides],
        }
        (self.exports_dir / "opencode_inbox.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        mem_lines = ["# Memoria del canal — MERIDIANO", "", f"_Actualizado: {now_iso()}_", ""]
        mem_lines += ["## Identidad", ""]
        ident = self.get_identity()
        for k in ("name", "tagline", "description", "audience", "voice", "mascot", "duration", "languages", "cadence"):
            if ident.get(k):
                mem_lines.append(f"- **{k}:** {ident[k]}")
        mem_lines += ["", "## Recuerdos del director", ""]
        for m in memories:
            mem_lines.append(f"### {'📌 ' if m['pinned'] else ''}{m['title']} · {m['category']}")
            mem_lines.append(m["body"])
            if m["tags"]:
                mem_lines.append(f"_Tags: {m['tags']}_")
            mem_lines.append("")
        (self.exports_dir / "memoria_para_opencode.md").write_text("\n".join(mem_lines) + "\n", encoding="utf-8")

    def export_full_snapshot(self) -> Path:
        snap = self.store.export_snapshot()
        snap["canal"] = str(self.root)
        p = self.exports_dir / "estado_sistema.json"
        p.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
        return p