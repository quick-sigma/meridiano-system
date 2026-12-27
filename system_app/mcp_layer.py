"""Capa MCP local de MERIDIANO System.

Expone la bandeja de OpenCode, comentarios, anotaciones de previsualización,
respuestas a la audiencia, informes, memoria, edición manual y el versionado
Git local como herramientas MCP (stdio) para agentes como OpenCode.

Uso local:
    python mcp_server.py                 # autodetecta canal real o demo
    python mcp_server.py --demo
    python mcp_server.py --canal /ruta --data-dir /ruta/datos
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .db import now_iso
from .ingest import human_size, read_text, sync_channel
from .paths import make_dirs, resolve_channel_root, resolve_data_dir
from .script_designs import SCRIPT_DESIGN_KINDS, SCRIPT_DESIGN_STATUSES
from .service import SystemService, service_bootstrap

TEXT_EXTENSIONS = {".md", ".txt", ".json", ".srt", ".vtt", ".csv", ".yaml", ".yml", ".py", ".sh", ".toml"}
PROTECTED_ASSET_KEYS = {"id", "project_id", "kind", "rel_path", "abs_path", "_overrides", "media"}
PROJECT_OVERRIDE_KEYS = {
    "title", "subtitle", "question", "status", "description", "youtube_url",
    "estimated_duration", "thumbnail", "episode", "export_video", "scripts",
}
COMMENT_KINDS = {"nota", "correccion", "idea", "aprobacion", "pregunta"}
ANNOTATION_KINDS = {"correccion", "visual", "audio", "ritmo", "idea", "elogio", "otro"}
SOCIAL_KINDS = {"pregunta", "correccion", "sugerencia", "elogio", "spam", "otro"}
SOCIAL_STATUSES = {"pendiente", "respondido", "archivado"}
REPORT_KINDS = {"evaluacion", "informe_ia", "analisis", "acta", "otro"}
BIG_FILE_BYTES = 150 * 1024 * 1024


def _project_for_path(rel: str) -> str | None:
    m = re.search(r"(?:Documentales|Videos|Imagenes)/(\d+)_", rel)
    return f"ep{m.group(1).zfill(2)}" if m else None


def _project_label(project: dict | None, pid: str) -> str:
    if not project:
        return pid
    return f"EP{project.get('episode', pid[2:])} · {project.get('title', '')}".strip()


def _asset_brief(asset: dict) -> dict:
    keep = [
        "id", "kind", "title", "creator", "date", "origin_label", "rel_path", "source",
        "license", "level", "code", "annotation", "url", "has_pdf", "pdf_rel", "used_in_project",
        "n_cues", "mood", "beat_id", "chapter_title", "words", "wps", "word_rate", "format_summary",
        "description", "notes", "value_note", "group", "episodes", "is_own",
    ]
    out = {k: asset[k] for k in keep if asset.get(k) not in (None, "")}
    med = asset.get("media") or {}
    for mk in ("duration_s", "duration", "width", "height", "fps", "sample_rate", "channels", "size_human"):
        if med.get(mk) not in (None, ""):
            out[mk] = med[mk]
    if asset.get("_overrides"):
        out["manual_overrides"] = sorted(asset["_overrides"].keys())
    return out


class CanalContext:
    """Carga perezosa de SQLite + servicio (no bloquea el arranque del servidor MCP)."""

    def __init__(self, channel_root: str | None = None, data_dir: str | None = None, demo: bool = False):
        self.root, self.is_demo = resolve_channel_root(channel_root, force_demo=demo)
        self.data_dir = resolve_data_dir(self.root, self.is_demo, data_dir)
        make_dirs(self.data_dir)
        self._store = None
        self._service: SystemService | None = None

    def loaded(self) -> bool:
        return self._service is not None

    def ensure(self) -> tuple[Any, SystemService]:
        if self._service is None:
            from .db import Store
            store = Store(self.data_dir)
            if not store.get_projects():
                sync_channel(store, self.root, self.data_dir)
            self._store = store
            self._service = service_bootstrap(store, self.root, self.data_dir, self.is_demo)
        return self._store, self._service

    @property
    def store(self):
        self.ensure()
        return self._store

    @property
    def service(self) -> SystemService:
        self.ensure()
        return self._service  # type: ignore[return-value]


def build_server(ctx: CanalContext | None = None, name: str = "meridiano-system") -> FastMCP:
    ctx = ctx or CanalContext()
    mcp = FastMCP(
        name,
        instructions=(
            "Capa MCP de MERIDIANO System. Empieza con overview e inbox para ver pendientes. "
            "Lee los comentarios, anotaciones y diseños visuales de guion abiertos, ejecuta los cambios "
            "en los archivos del canal (cada diseño visual cita el fragmento exacto del guion y adjunta "
            "imágenes/video en attachments), versiona con snapshot_asset/write_document y marca los "
            "elementos como resueltos con resolve_comment/resolve_annotation/resolve_script_design. "
            "No publiques en redes externas: prepara y guarda las respuestas con reply_social_comment. "
            "Para marketing, list_campaigns/get_scorecard resumen el rendimiento de una campaña "
            "(score, metas, alertas, snapshots); rebuild_scorecard regenera desde los archivos y "
            "save_scorecard guarda ediciones manuales."
        ),
    )

    # ------------------------------------------------------------------ helpers
    def _projects_index() -> dict[str, dict]:
        return {p["id"]: p for p in ctx.store.get_projects()}

    def _open_counts(pid: str | None = None) -> dict:
        store = ctx.store
        projects = [pid] if pid else [p["id"] for p in store.get_projects()]
        comments = 0
        annotations = 0
        socials = 0
        designs = 0
        for p in projects:
            comments += len([c for c in store.list_comments(p) if c["status"] != "resuelto"])
            annotations += len([a for a in store.list_annotations(p) if a["status"] != "resuelto"])
            socials += len([s for s in store.list_social_comments(p) if s["status"] == "pendiente"])
            designs += len([d for d in store.list_script_designs(p) if d["status"] == "abierto"])
        return {"comentarios_abiertos": comments, "anotaciones_abiertas": annotations,
                "disenos_guion_abiertos": designs, "comentarios_redes_pendientes": socials}

    def _design_payload(d: dict, project: dict | None = None) -> dict:
        item = dict(d)
        if project:
            item["project_label"] = _project_label(project, d["project_id"])
        atts = []
        for a in d.get("attachments") or []:
            att = dict(a)
            rel = att.get("rel_path", "")
            abs_p = (ctx.service.root / rel) if rel else None
            att["abs_path"] = str(abs_p) if abs_p else ""
            att["exists"] = bool(abs_p and abs_p.is_file())
            atts.append(att)
        item["attachments"] = atts
        return item

    def _resolve_path(path: str) -> str:
        return ctx.service.fs.rel_path(path)

    def _text_file(rel: str) -> Path:
        p = ctx.service.root / rel
        if p.suffix.lower() not in TEXT_EXTENSIONS:
            raise ValueError(f"Extensión no permitida para lectura/escritura de texto: {p.suffix}. "
                             f"Permitidas: {', '.join(sorted(TEXT_EXTENSIONS))}")
        return p

    # ---------------------------------------------------------------- contexto
    @mcp.tool()
    def overview() -> dict[str, Any]:
        """Resumen inicial del sistema: modo, rutas, proyectos, pendientes y cómo operar."""
        store, svc = ctx.ensure()
        projects = store.get_projects()
        counts = _open_counts()
        return {
            "sistema": "MERIDIANO System",
            "modo": "demo" if ctx.is_demo else "canal real",
            "canal": str(ctx.service.root),
            "datos": str(ctx.service.data_dir),
            "sqlite": str(ctx.service.store.db_path),
            "git_assets": str(ctx.service.fs.git_dir),
            "bandeja_md": str(ctx.service.exports_dir / "opencode_inbox.md"),
            "bandeja_json": str(ctx.service.exports_dir / "opencode_inbox.json"),
            "memoria_md": str(ctx.service.exports_dir / "memoria_para_opencode.md"),
            "proyectos": [
                {"id": p["id"], "title": p.get("title"), "status": p.get("status"),
                 "question": p.get("question"), "counts": p.get("counts", {})}
                for p in projects
            ],
            "pendientes": counts,
            "memorias": len(store.list_memories()),
            "cuentas": len(store.list_accounts()),
            "archivos_versionados": len(store.distinct_versioned()),
            "flujo_recomendado": [
                "1. inbox() para leer comentarios, anotaciones, diseños visuales de guion y respuestas pendientes.",
                "2. Ejecutar los cambios en los archivos reales del canal (los diseños visuales citan el fragmento exacto del guion y adjuntan imágenes/video de referencia).",
                "3. Versionar con snapshot_asset() o write_document() (auto-versiona y reancla los diseños del guion).",
                "4. Marcar resuelto con resolve_comment()/resolve_annotation()/resolve_script_design() o reply_social_comment().",
                "5. Volver a llamar inbox() y responder al director con IDs y commits.",
            ],
        }

    @mcp.tool()
    def list_projects(status: str | None = None) -> dict[str, Any]:
        """Lista los proyectos del canal con estado, pregunta, conteos y guiones.

        status: filtra por estado exacto (Publicado, Programado, Listo para publicar, En producción...).
        """
        store, _ = ctx.ensure()
        items = []
        for p in store.get_projects():
            if status and p.get("status") != status:
                continue
            items.append({
                "id": p["id"], "episode": p.get("episode"), "title": p.get("title"),
                "subtitle": p.get("subtitle", ""), "status": p.get("status"),
                "question": p.get("question"), "counts": p.get("counts", {}),
                "n_chapters": p.get("n_chapters"), "total_words": p.get("total_words"),
                "estimated_duration": p.get("estimated_duration", ""),
                "youtube_url": p.get("youtube_url", ""), "export_video": p.get("export_video", ""),
                "thumbnail": p.get("thumbnail", ""), "dir_rel": p.get("dir_rel", ""),
                "scripts": [{"label": s.get("label"), "rel_path": s.get("rel_path"), "words": s.get("words")}
                            for s in (p.get("scripts") or [])],
            })
        return {"total": len(items), "projects": items}

    @mcp.tool()
    def get_project(project_id: str) -> dict[str, Any]:
        """Detalle completo de un proyecto: capítulos, guiones, export, campaña y pendientes."""
        store, svc = ctx.ensure()
        p = store.get_project(project_id)
        if not p:
            raise ValueError(f"Proyecto no encontrado: {project_id}. Usa list_projects().")
        campaign = svc.campaign_info(p)
        docs = svc.find_marketing_docs(p)
        out = dict(p)
        out["campaign"] = {
            "campaign_doc": campaign.get("campaign_doc", ""),
            "baseline_file": campaign.get("baseline_file", ""),
            "baseline": campaign.get("baseline"),
            "checkpoints": len(campaign.get("checkpoints") or []),
        }
        out["marketing_docs"] = [{"label": d["label"], "rel_path": d["rel_path"], "group": d["group"]} for d in docs]
        out["reports_count"] = len(store.list_reports(project_id))
        out["publications"] = store.kv_get(f"links:{project_id}", None)
        out["pendientes"] = _open_counts(project_id)
        sc = store.get_scorecard(project_id)
        if sc:
            sc_data = sc.get("data") or {}
            sc_score = sc_data.get("score") or {}
            out["scorecard"] = {"rel_path": sc.get("rel_path"), "updated_at": sc.get("updated_at"),
                                "score": sc_score, "band": sc_score.get("band")}
        for camp in svc.list_campaigns():
            if camp["project_id"] == project_id:
                out["campaign"] = camp
                break
        return out

    @mcp.tool()
    def list_assets(
        project_id: str,
        kind: str,
        query: str | None = None,
        limit: int = 25,
        offset: int = 0,
        only_used: bool | None = None,
        level: str | None = None,
    ) -> dict[str, Any]:
        """Lista activos indexados de un proyecto.

        kind: clip (clips de video), voice (clips de voz Qwen3-TTS), music (pistas) o paper (fuentes).
        query: búsqueda de texto en título, creador, descripción, texto, anotación, URL o ruta.
        only_used: solo música usada en el episodio (para kind=music).
        level: filtra fuentes por nivel A/B/C (para kind=paper).
        """
        store, _ = ctx.ensure()
        if kind not in ("clip", "voice", "music", "paper"):
            raise ValueError("kind debe ser: clip, voice, music o paper")
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        items = store.get_assets(project_id, kind)
        q = (query or "").strip().lower()
        filtered = []
        for a in items:
            if only_used is not None and kind == "music" and bool(a.get("used_in_project")) != bool(only_used):
                continue
            if level and kind == "paper" and (a.get("level") or "—") != level:
                continue
            if q:
                hay = " ".join(str(v) for k, v in a.items() if not isinstance(v, (dict, list)) and not k.startswith("_")).lower()
                if q not in hay:
                    continue
            filtered.append(a)
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        page = filtered[offset: offset + limit]
        return {
            "project_id": project_id, "kind": kind, "total": len(filtered),
            "offset": offset, "returned": len(page),
            "next_offset": offset + limit if offset + limit < len(filtered) else None,
            "assets": [_asset_brief(a) for a in page],
        }

    @mcp.tool()
    def get_asset(asset_id: str) -> dict[str, Any]:
        """Ficha completa de un activo (todos sus metadatos, overrides manuales y ruta)."""
        store, _ = ctx.ensure()
        asset = store.get_asset(asset_id)
        if not asset:
            raise ValueError(f"Activo no encontrado: {asset_id}. Obtén IDs con list_assets().")
        return asset

    @mcp.tool()
    def search(query: str, project_id: str | None = None, kinds: list[str] | None = None,
               limit: int = 15) -> dict[str, Any]:
        """Busca en todo el sistema: activos, comentarios, anotaciones, redes, memorias, informes y cuentas.

        kinds: subconjunto opcional de ['project','asset','comment','annotation','script_design','social','report','memory','account'].
        """
        store, _ = ctx.ensure()
        q = (query or "").strip().lower()
        if len(q) < 2:
            raise ValueError("La búsqueda necesita al menos 2 caracteres.")
        wanted = set(kinds) if kinds else {"project", "asset", "comment", "annotation", "script_design", "social", "report", "memory", "account"}
        limit = max(1, min(int(limit), 50))
        hits: list[dict] = []

        def add(kind: str, ident: str, title: str, text: str, pid: str | None = None):
            hay = f"{title} {text}".lower()
            if q in hay:
                snippet = re.sub(r"\s+", " ", text or title).strip()
                if len(snippet) > 260:
                    snippet = snippet[:257] + "…"
                hits.append({"kind": kind, "id": ident, "project_id": pid, "title": title, "snippet": snippet})

        projects = store.get_projects()
        pids = [project_id] if project_id else [p["id"] for p in projects]
        pmap = {p["id"]: p for p in projects}
        if "project" in wanted:
            for p in projects:
                if project_id and p["id"] != project_id:
                    continue
                add("project", p["id"], f"EP{p.get('episode', '')} · {p.get('title', '')}",
                    f"{p.get('question', '')} {p.get('description', '')}", p["id"])
        if "memory" in wanted:
            for m in store.list_memories():
                add("memory", m["id"], m["title"], f"{m['category']} {m['body']} {m['tags']}")
        if "account" in wanted:
            for acc in store.list_accounts():
                add("account", acc["id"], f"{acc['platform']} · {acc['display_name']}",
                    f"{acc.get('handle', '')} {acc.get('notes', '')}")
        for pid in pids:
            if pid not in pmap:
                continue
            if "asset" in wanted:
                for a in store.get_assets(pid):
                    text = " ".join(str(a.get(k, "")) for k in (
                        "title", "creator", "description", "annotation", "text", "notes", "url",
                        "source", "mood", "chapter_title", "rel_path", "level", "code", "value_note"))
                    add("asset", a["id"], f"{a.get('code', '') + ' · ' if a.get('code') else ''}{a.get('title', '')}", text, pid)
            if "comment" in wanted:
                for c in store.list_comments(pid):
                    add("comment", c["id"], f"[{c['status']}] {c['kind']} · {c['target_label']}", c["body"], pid)
            if "annotation" in wanted:
                for an in store.list_annotations(pid):
                    add("annotation", an["id"], f"{an['t']:.1f}s · {an['kind']} [{an['status']}]", an["body"], pid)
            if "script_design" in wanted:
                for d in store.list_script_designs(pid):
                    add("script_design", d["id"],
                        f"[{d['kind']}] {d.get('title') or 'Diseño visual'} · {d.get('script_rel', '')}",
                        f"{d.get('quote', '')} {d.get('description', '')}", pid)
            if "social" in wanted:
                for s in store.list_social_comments(pid):
                    add("social", s["id"], f"{s['platform']} · {s['author']} [{s['status']}]",
                        f"{s['body']} {s.get('reply_body', '')}", pid)
            if "report" in wanted:
                for r in store.list_reports(pid):
                    add("report", r["id"], f"[{r['kind']}] {r['title']}", f"{r.get('summary', '')} {r.get('body', '')}", pid)
        return {"query": query, "total_matches": len(hits), "returned": min(limit, len(hits)), "results": hits[:limit]}

    # ------------------------------------------------------------ documentos
    @mcp.tool()
    def read_document(path: str, offset: int = 0, max_chars: int = 30000) -> dict[str, Any]:
        """Lee un documento de texto del canal (relativo a la raíz del canal, p. ej. Documentales/.../GUION_ES.md).

        offset/max_chars permiten leer por partes si el documento es muy largo (guiones).
        """
        ctx.ensure()
        rel = _resolve_path(path)
        p = _text_file(rel)
        if not p.is_file():
            raise ValueError(f"No existe el documento: {rel}")
        text = read_text(p)
        offset = max(0, int(offset))
        max_chars = max(1000, min(int(max_chars), 60000))
        chunk = text[offset: offset + max_chars]
        return {
            "rel_path": rel, "abs_path": str(p), "total_chars": len(text), "size": human_size(p.stat().st_size),
            "offset": offset, "returned_chars": len(chunk),
            "next_offset": offset + max_chars if offset + max_chars < len(text) else None,
            "content": chunk,
        }

    @mcp.tool()
    def write_document(path: str, content: str, message: str = "", project_id: str | None = None) -> dict[str, Any]:
        """Guarda un documento de texto del canal versionando automáticamente el contenido anterior en Git local.

        Solo extensiones de texto (.md, .txt, .json, .srt, .vtt, .csv, .yaml, .yml, .py, .sh, .toml).
        Para activos binarios (videos, audio, PDFs) usa snapshot_asset().
        """
        store, svc = ctx.ensure()
        rel = _resolve_path(path)
        p = _text_file(rel)
        if len(content) > 1_000_000:
            raise ValueError("Contenido demasiado grande (> 1.000.000 caracteres).")
        pid = project_id or _project_for_path(rel)
        if pid and not store.get_project(pid):
            pid = None
        msg = message.strip() or f"Edición vía MCP · {p.name}"
        result = svc.save_text_file(rel, content, pid, msg, author="OpenCode")
        return {
            "saved": True, "rel_path": rel, "project_id": pid, "message": msg,
            "previous_snapshot": result.get("previous_snapshot"),
            "designs_reanchored": result.get("designs_reanchored", 0),
            "hint": "El contenido anterior quedó versionado si el archivo cambió. Usa list_versions(path) para ver el historial.",
        }

    # ----------------------------------------------------------------- bandeja
    @mcp.tool()
    def inbox(format: str = "json", include_resolved: bool = False) -> Any:
        """Bandeja de trabajo para OpenCode: comentarios, anotaciones, redes pendientes y memoria.

        format: 'json' (compacto y estructurado) o 'markdown' (texto de exports/opencode_inbox.md).
        """
        store, svc = ctx.ensure()
        svc.export_inbox()
        if format.lower() in ("md", "markdown", "text"):
            return read_text(svc.exports_dir / "opencode_inbox.md")
        items_status = (lambda s: True) if include_resolved else (lambda s: s != "resuelto")
        projects = store.get_projects()
        pmap = {p["id"]: p for p in projects}
        comments = []
        annotations = []
        designs = []
        socials = []
        for p in projects:
            pid = p["id"]
            for c in store.list_comments(pid):
                if items_status(c["status"]):
                    comments.append({**c, "project_label": _project_label(pmap.get(pid), pid)})
            for a in store.list_annotations(pid):
                if items_status(a["status"]):
                    annotations.append({**a, "project_label": _project_label(pmap.get(pid), pid)})
            for d in store.list_script_designs(pid):
                if include_resolved or d["status"] == "abierto":
                    designs.append(_design_payload(d, pmap.get(pid)))
            for s in store.list_social_comments(pid):
                if include_resolved or s["status"] == "pendiente":
                    socials.append({**s, "project_label": _project_label(pmap.get(pid), pid)})
        return {
            "generado_en": now_iso(),
            "canal": str(ctx.service.root),
            "archivos": {"md": str(svc.exports_dir / "opencode_inbox.md"),
                         "json": str(svc.exports_dir / "opencode_inbox.json"),
                         "memoria": str(svc.exports_dir / "memoria_para_opencode.md")},
            "counts": {"comentarios": len(comments), "anotaciones": len(annotations),
                       "disenos_guion": len(designs),
                       "redes_pendientes": len([s for s in socials if s["status"] == "pendiente"]),
                       "memorias": len(store.list_memories())},
            "comentarios": comments,
            "anotaciones": annotations,
            "disenos_guion": designs,
            "comentarios_redes": socials,
        }

    # --------------------------------------------------------------- comentarios
    @mcp.tool()
    def add_comment(project_id: str, section: str, target_type: str, target_id: str,
                    target_label: str, body: str, kind: str = "nota", author: str = "OpenCode") -> dict[str, Any]:
        """Añade un comentario a un proyecto (se guarda en SQLite y se exporta a la bandeja).

        section: content, marketing, preview u otra sección lógica.
        target_type/target_id/target_label: elemento al que se refiere (asset, script, doc, report, section...).
        kind: nota, correccion, idea, aprobacion, pregunta.
        """
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in COMMENT_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(COMMENT_KINDS)}")
        if not body.strip():
            raise ValueError("El comentario no puede estar vacío.")
        c = svc.add_comment(project_id=project_id, section=section, target_type=target_type,
                            target_id=target_id, target_label=target_label, body=body, kind=kind, author=author)
        return {"comment": c, "bandeja": str(svc.exports_dir / "opencode_inbox.md")}

    @mcp.tool()
    def resolve_comment(comment_id: str, note: str = "") -> dict[str, Any]:
        """Marca un comentario como resuelto (después de ejecutar el cambio solicitado)."""
        store, svc = ctx.ensure()
        c = store.get_comment(comment_id)
        if not c:
            raise ValueError(f"Comentario no encontrado: {comment_id}")
        svc.update_comment(comment_id, status="resuelto")
        if note.strip():
            store.log_activity(c["project_id"], "mcp", f"Comentario resuelto · {c['target_label']}", note.strip())
        updated = store.get_comment(comment_id)
        return {"resolved": True, "comment": updated}

    @mcp.tool()
    def reopen_comment(comment_id: str) -> dict[str, Any]:
        """Reabre un comentario resuelto."""
        store, svc = ctx.ensure()
        if not store.get_comment(comment_id):
            raise ValueError(f"Comentario no encontrado: {comment_id}")
        svc.update_comment(comment_id, status="abierto")
        return {"reopened": True, "comment": store.get_comment(comment_id)}

    @mcp.tool()
    def delete_comment(comment_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina definitivamente un comentario. Requiere confirm=True y pedido explícito del director."""
        store, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_comment es irreversible: vuelve a llamarlo con confirm=True solo si el director lo pidió.")
        c = store.get_comment(comment_id)
        if not c:
            raise ValueError(f"Comentario no encontrado: {comment_id}")
        svc.delete_comment(comment_id)
        return {"deleted": True, "comment_id": comment_id}

    # -------------------------------------------------------------- anotaciones
    @mcp.tool()
    def list_annotations(project_id: str, include_resolved: bool = False) -> dict[str, Any]:
        """Lista las anotaciones de previsualización de un proyecto (tiempo, tipo, zona y estado)."""
        store, _ = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        anns = store.list_annotations(project_id)
        if not include_resolved:
            anns = [a for a in anns if a["status"] != "resuelto"]
        return {"project_id": project_id, "total": len(anns), "annotations": anns,
                "region_nota": "Las regiones usan coordenadas normalizadas x,y,w,h (0..1) respecto al cuadro del video."}

    @mcp.tool()
    def add_annotation(project_id: str, t: float, body: str, kind: str = "correccion",
                       end_t: float | None = None, region: dict[str, float] | None = None) -> dict[str, Any]:
        """Añade una anotación de previsualización en el segundo t; region opcional {x,y,w,h} normalizada 0..1."""
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in ANNOTATION_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(ANNOTATION_KINDS)}")
        if not body.strip():
            raise ValueError("La anotación no puede estar vacía.")
        if region is not None:
            try:
                region = {k: float(region[k]) for k in ("x", "y", "w", "h")}
            except Exception as exc:
                raise ValueError("region debe ser {x, y, w, h} numérico (0..1)") from exc
            if not (0 <= region["x"] <= 1 and 0 <= region["y"] <= 1 and 0 < region["w"] <= 1 and 0 < region["h"] <= 1):
                raise ValueError("region fuera de rango: x,y ∈ [0,1]; w,h ∈ (0,1]")
        a = svc.add_annotation(project_id=project_id, t=float(t), body=body, kind=kind, end_t=end_t, region=region)
        return {"annotation": a}

    @mcp.tool()
    def resolve_annotation(annotation_id: str, note: str = "") -> dict[str, Any]:
        """Marca una anotación de previsualización como resuelta."""
        store, svc = ctx.ensure()
        all_anns = [a for p in store.get_projects() for a in store.list_annotations(p["id"])]
        a = next((x for x in all_anns if x["id"] == annotation_id), None)
        if not a:
            raise ValueError(f"Anotación no encontrada: {annotation_id}")
        svc.update_annotation(annotation_id, status="resuelto")
        if note.strip():
            store.log_activity(a["project_id"], "mcp", f"Anotación resuelta · {a['t']:.1f}s", note.strip())
        updated = next(x for x in store.list_annotations(a["project_id"]) if x["id"] == annotation_id)
        return {"resolved": True, "annotation": updated}

    @mcp.tool()
    def reopen_annotation(annotation_id: str) -> dict[str, Any]:
        """Reabre una anotación resuelta."""
        store, svc = ctx.ensure()
        for p in store.get_projects():
            if any(a["id"] == annotation_id for a in store.list_annotations(p["id"])):
                svc.update_annotation(annotation_id, status="abierto")
                return {"reopened": True, "annotation_id": annotation_id}
        raise ValueError(f"Anotación no encontrada: {annotation_id}")

    @mcp.tool()
    def delete_annotation(annotation_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina definitivamente una anotación. Requiere confirm=True y pedido explícito."""
        store, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_annotation es irreversible: usa confirm=True solo si el director lo pidió.")
        svc.delete_annotation(annotation_id)
        return {"deleted": True, "annotation_id": annotation_id}

    # ------------------------------------------------------- diseños de guion
    @mcp.tool()
    def list_script_designs(project_id: str, script_rel: str | None = None,
                            include_done: bool = False) -> dict[str, Any]:
        """Lista los diseños visuales de guion de un proyecto.

        Cada diseño está anclado a un fragmento del guion (quote, offsets, líneas), tiene una
        descripción visual y adjuntos de imagen/video. Por defecto solo devuelve los abiertos.
        """
        store, svc = ctx.ensure()
        p = store.get_project(project_id)
        if not p:
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        items = svc.list_script_designs(project_id, script_rel=script_rel)
        if not include_done:
            items = [d for d in items if d["status"] == "abierto"]
        return {
            "project_id": project_id,
            "script_rel": svc.fs.rel_path(script_rel) if script_rel else None,
            "total": len(items),
            "designs": [_design_payload(d, p) for d in items],
            "nota": "Cada diseño cita el fragmento del guion (quote + start_offset/end_offset + line_start/line_end) "
                    "y adjunta imágenes/video de referencia; implementa lo descrito en la edición y luego usa "
                    "resolve_script_design(design_id).",
        }

    @mcp.tool()
    def get_script_design(design_id: str) -> dict[str, Any]:
        """Ficha completa de un diseño visual de guion, incluidos sus adjuntos (imagen/video)."""
        store, svc = ctx.ensure()
        d = store.get_script_design(design_id)
        if not d:
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        return _design_payload(d, store.get_project(d["project_id"]))

    @mcp.tool()
    def add_script_design(project_id: str, script_rel: str, quote: str = "", title: str = "",
                          description: str = "", kind: str = "visual",
                          start_offset: int | None = None, end_offset: int | None = None) -> dict[str, Any]:
        """Crea un diseño visual anclado a un fragmento exacto del guion (cita y/o offsets)."""
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in SCRIPT_DESIGN_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(SCRIPT_DESIGN_KINDS)}")
        d = svc.add_script_design(project_id=project_id, script_rel=script_rel, quote=quote,
                                  start_offset=start_offset, end_offset=end_offset,
                                  title=title, description=description, kind=kind, author="OpenCode")
        return {"design": _design_payload(d, store.get_project(project_id))}

    @mcp.tool()
    def update_script_design(design_id: str, title: str | None = None, description: str | None = None,
                             kind: str | None = None, status: str | None = None,
                             quote: str | None = None, start_offset: int | None = None,
                             end_offset: int | None = None) -> dict[str, Any]:
        """Actualiza un diseño visual de guion (título, descripción, tipo, estado o reancla el fragmento)."""
        store, svc = ctx.ensure()
        if not store.get_script_design(design_id):
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        fields: dict[str, Any] = {}
        for k, v in (("title", title), ("description", description), ("kind", kind),
                     ("status", status), ("quote", quote), ("start_offset", start_offset),
                     ("end_offset", end_offset)):
            if v is not None:
                fields[k] = v
        if not fields:
            raise ValueError("Envía al menos un campo a actualizar.")
        d = svc.update_script_design(design_id, **fields)
        return {"updated": True, "design": _design_payload(d, store.get_project(d["project_id"]))}

    @mcp.tool()
    def resolve_script_design(design_id: str, note: str = "") -> dict[str, Any]:
        """Marca un diseño visual del guion como implementado tras aplicar el cambio en el video."""
        store, svc = ctx.ensure()
        d = svc.resolve_script_design(design_id, note)
        return {"resolved": True, "design": _design_payload(d, store.get_project(d["project_id"]))}

    @mcp.tool()
    def reopen_script_design(design_id: str) -> dict[str, Any]:
        """Reabre un diseño visual de guion (vuelve a estado abierto)."""
        store, svc = ctx.ensure()
        d = svc.reopen_script_design(design_id)
        return {"reopened": True, "design": _design_payload(d, store.get_project(d["project_id"]))}

    @mcp.tool()
    def delete_script_design(design_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina un diseño visual de guion y sus adjuntos copiados. Requiere confirm=True."""
        store, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_script_design es irreversible: usa confirm=True solo si el director lo pidió.")
        if not svc.delete_script_design(design_id):
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        return {"deleted": True, "design_id": design_id}

    @mcp.tool()
    def attach_script_design_media(design_id: str, media_path: str) -> dict[str, Any]:
        """Adjunta una imagen o video local a un diseño visual de guion.

        Copia el archivo a Documentales/<ep>/diseno_visual/<design_id>/ y lo versiona en Git local.
        """
        store, svc = ctx.ensure()
        if not store.get_script_design(design_id):
            raise ValueError(f"Diseño visual no encontrado: {design_id}")
        src = Path(media_path).expanduser()
        if not src.is_absolute():
            src = svc.root / src
        if not src.is_file():
            raise ValueError(f"Archivo no encontrado: {media_path}")
        att = svc.attach_design_media(design_id, src)
        d = store.get_script_design(design_id)
        return {"attached": True, "attachment": att,
                "design": _design_payload(d, store.get_project(d["project_id"]))}

    # ---------------------------------------------------------------- redes
    @mcp.tool()
    def list_social_comments(project_id: str, status: str | None = None, kind: str | None = None) -> dict[str, Any]:
        """Lista comentarios de audiencia de un proyecto; filtra por status (pendiente/respondido/archivado) o kind."""
        store, _ = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        items = store.list_social_comments(project_id)
        if status:
            items = [s for s in items if s["status"] == status]
        if kind:
            items = [s for s in items if s["kind"] == kind]
        return {"project_id": project_id, "total": len(items), "comments": items}

    @mcp.tool()
    def add_social_comment(project_id: str, author: str, body: str, platform: str = "YouTube",
                           kind: str = "pregunta", target_label: str = "",
                           published_at: str | None = None, status: str = "pendiente") -> dict[str, Any]:
        """Registra manualmente un comentario de audiencia (no lo publica en la plataforma)."""
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in SOCIAL_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(SOCIAL_KINDS)}")
        if status not in SOCIAL_STATUSES:
            raise ValueError(f"status inválido: {status}. Usa: {sorted(SOCIAL_STATUSES)}")
        c = svc.add_social(project_id=project_id, author=author, body=body, kind=kind, platform=platform,
                           target_label=target_label, published_at=published_at, status=status)
        return {"comment": c}

    @mcp.tool()
    def reply_social_comment(comment_id: str, reply_body: str, mark_as: str = "respondido") -> dict[str, Any]:
        """Guarda la respuesta a un comentario de audiencia y actualiza su estado (respondido/archivado/pendiente).

        No envía nada a YouTube/TikTok: deja la respuesta lista para copiar/publicar.
        """
        store, svc = ctx.ensure()
        if mark_as not in SOCIAL_STATUSES:
            raise ValueError(f"mark_as inválido: {mark_as}. Usa: {sorted(SOCIAL_STATUSES)}")
        target = None
        pid = None
        for p in store.get_projects():
            for s in store.list_social_comments(p["id"]):
                if s["id"] == comment_id:
                    target = s
                    pid = p["id"]
                    break
            if target:
                break
        if not target:
            raise ValueError(f"Comentario de red no encontrado: {comment_id}")
        text = reply_body.strip()
        fields: dict[str, Any] = {"reply_body": text, "status": mark_as}
        if mark_as == "respondido":
            fields["replied_at"] = now_iso()
        elif mark_as == "pendiente":
            fields["replied_at"] = None
        svc.update_social(comment_id, **fields)
        updated = next(s for s in store.list_social_comments(pid) if s["id"] == comment_id)
        return {"updated": True, "comment": updated,
                "recordatorio": "La respuesta quedó guardada; publícala en la plataforma cuando corresponda."}

    # --------------------------------------------------------------- marketing
    @mcp.tool()
    def list_reports(project_id: str, include_body: bool = False) -> dict[str, Any]:
        """Lista evaluaciones e informes IA de un proyecto."""
        store, _ = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        items = []
        for r in store.list_reports(project_id):
            item = dict(r)
            if not include_body:
                item.pop("body", None)
            items.append(item)
        return {"project_id": project_id, "total": len(items), "reports": items}

    @mcp.tool()
    def get_report(report_id: str) -> dict[str, Any]:
        """Obtiene un informe completo (incluido su cuerpo Markdown)."""
        store, _ = ctx.ensure()
        r = store.get_report(report_id)
        if not r:
            raise ValueError(f"Informe no encontrado: {report_id}")
        return r

    @mcp.tool()
    def save_report(project_id: str, title: str, kind: str = "informe_ia", summary: str = "",
                    body: str = "", report_date: str = "", report_id: str | None = None) -> dict[str, Any]:
        """Crea o actualiza (si pasas report_id) una evaluación o informe IA en Marketing."""
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if kind not in REPORT_KINDS:
            raise ValueError(f"kind inválido: {kind}. Usa: {sorted(REPORT_KINDS)}")
        if not title.strip():
            raise ValueError("El título es obligatorio.")
        data = {"project_id": project_id, "title": title.strip(), "kind": kind,
                "summary": summary.strip(), "body": body, "report_date": report_date or datetime.now().strftime("%Y-%m-%d")}
        if report_id:
            existing = store.get_report(report_id)
            if not existing:
                raise ValueError(f"Informe no encontrado: {report_id}")
            data["id"] = report_id
        rep = svc.save_report(data)
        return {"report": rep}

    @mcp.tool()
    def delete_report(report_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina un informe. Requiere confirm=True."""
        store, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_report es irreversible: usa confirm=True solo si el director lo pidió.")
        if not store.get_report(report_id):
            raise ValueError(f"Informe no encontrado: {report_id}")
        svc.delete_report(report_id)
        return {"deleted": True, "report_id": report_id}

    # ------------------------------------------------------------ scorecards
    @mcp.tool()
    def list_campaigns() -> dict[str, Any]:
        """Lista las campañas de marketing detectadas en Marketing/ (CAMPANA_EPxx_...) con su scorecard disponible."""
        store, svc = ctx.ensure()
        items = []
        cached = {r["project_id"]: r for r in store.list_scorecards()}
        for c in svc.list_campaigns():
            item = dict(c)
            sc = cached.get(c["project_id"])
            if sc:
                item["score"] = sc.get("score")
                item["band"] = sc.get("band")
            items.append(item)
        return {"total": len(items), "campaigns": items}

    @mcp.tool()
    def get_scorecard(project_id: str, campaign_dir: str | None = None, rebuild: bool = False) -> dict[str, Any]:
        """Devuelve el scorecard de la campaña del proyecto (score 0-100, metas, KPIs, alertas, snapshots, piezas, informes).

        project_id: 'ep01', 'ep02'... campaign_dir opcional para elegir otra campaña. rebuild=True regenera desde los archivos antes de devolver.
        Si no existe campaña para el proyecto, devuelve error.
        """
        store, svc = ctx.ensure()
        data = svc.get_scorecard(project_id, campaign_dir=campaign_dir, rebuild=rebuild)
        if data is None:
            raise ValueError(f"No hay campaña de marketing para {project_id}. Usa list_campaigns().")
        return data

    @mcp.tool()
    def rebuild_scorecard(project_id: str, campaign_dir: str | None = None) -> dict[str, Any]:
        """Regenera scorecard.json desde CAMPANA.md, baseline, checkpoints e informes (conserva ediciones manuales)."""
        store, svc = ctx.ensure()
        camp = svc._resolve_campaign(project_id, campaign_dir)
        data = svc.rebuild_scorecard(camp["project_id"], campaign_dir=camp["dir"])
        return {"scorecard": data, "file": f"{camp['dir']}/scorecard.json",
                "hint": "El scorecard quedó versionado en Git local; los informes Markdown no se modifican."}

    @mcp.tool()
    def save_scorecard(project_id: str, manual: dict[str, Any] | None = None,
                       campaign_dir: str | None = None) -> dict[str, Any]:
        """Guarda ediciones manuales del scorecard y lo regenera.

        manual admite: resumen, veredicto, accion_recomendada (textos) y goals {id: {target, weight, label}}.
        Enviar {} borra los overrides manuales y vuelve a los valores automáticos de los archivos.
        """
        store, svc = ctx.ensure()
        camp = svc._resolve_campaign(project_id, campaign_dir)
        data = svc.save_scorecard_manual(camp["project_id"], manual or {}, campaign_dir=camp["dir"])
        return {"scorecard": data, "file": f"{camp['dir']}/scorecard.json",
                "hint": "Se conserva el informe Markdown original; el scorecard solo resume y grafica."}

    @mcp.tool()
    def export_scorecard(project_id: str, format: str = "pdf", campaign_dir: str | None = None,
                         output_path: str | None = None, overwrite: bool = False) -> dict[str, Any]:
        """Exporta el scorecard de la campaña como PDF o HTML y lo versiona en Git local.

        format: 'pdf' (por defecto) o 'html'. Sin output_path se guarda en
        Marketing/INFORMES/scorecard_<EPxx>_<fecha>.<ext>. Si output_path es relativo se
        resuelve bajo la raíz del canal. El PNG del panel se exporta desde la UI.
        """
        _, svc = ctx.ensure()
        return svc.export_scorecard(project_id, fmt=format, campaign_dir=campaign_dir,
                                    output_path=output_path, overwrite=overwrite)

    @mcp.tool()
    def list_accounts() -> dict[str, Any]:
        """Lista las cuentas conectadas del canal (YouTube, TikTok, Reddit...)."""
        _, _ = ctx.ensure()
        return {"accounts": ctx.store.list_accounts()}

    @mcp.tool()
    def save_account(platform: str, display_name: str, handle: str = "", url: str = "",
                     status: str = "Conectada", followers: str = "", notes: str = "",
                     account_id: str | None = None, sort_order: int = 0) -> dict[str, Any]:
        """Crea o actualiza (si pasas account_id) una cuenta conectada."""
        _, svc = ctx.ensure()
        data = {"platform": platform, "display_name": display_name, "handle": handle, "url": url,
                "status": status, "followers": followers, "notes": notes, "sort_order": sort_order}
        if account_id:
            data["id"] = account_id
        acc = svc.save_account(data)
        return {"account": acc}

    @mcp.tool()
    def delete_account(account_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina una cuenta conectada del registro local. Requiere confirm=True."""
        _, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_account es irreversible: usa confirm=True solo si el director lo pidió.")
        svc.delete_account(account_id)
        return {"deleted": True, "account_id": account_id}

    # ---------------------------------------------------------------- memoria
    @mcp.tool()
    def list_memories(category: str | None = None, query: str | None = None) -> dict[str, Any]:
        """Lista los recuerdos del director (opcionalmente por categoría o texto)."""
        store, _ = ctx.ensure()
        items = store.list_memories()
        if category:
            items = [m for m in items if m["category"].lower() == category.lower()]
        if query:
            q = query.lower()
            items = [m for m in items if q in f"{m['title']} {m['body']} {m['tags']} {m['category']}".lower()]
        return {"total": len(items), "memories": items}

    @mcp.tool()
    def save_memory(title: str, body: str, category: str = "Dirección", tags: str = "",
                    pinned: bool = False, memory_id: str | None = None, source: str = "OpenCode") -> dict[str, Any]:
        """Crea o actualiza (si pasas memory_id) un recuerdo del director; se exporta a memoria_para_opencode.md."""
        _, svc = ctx.ensure()
        if not title.strip() or not body.strip():
            raise ValueError("title y body son obligatorios.")
        data = {"title": title.strip(), "category": category.strip() or "Dirección", "body": body.strip(),
                "tags": tags.strip(), "pinned": 1 if pinned else 0, "source": source}
        if memory_id:
            data["id"] = memory_id
        mem = svc.save_memory(data)
        return {"memory": mem}

    @mcp.tool()
    def delete_memory(memory_id: str, confirm: bool = False) -> dict[str, Any]:
        """Elimina un recuerdo. Requiere confirm=True."""
        _, svc = ctx.ensure()
        if not confirm:
            raise ValueError("delete_memory es irreversible: usa confirm=True solo si el director lo pidió.")
        svc.delete_memory(memory_id)
        return {"deleted": True, "memory_id": memory_id}

    @mcp.tool()
    def get_identity() -> dict[str, Any]:
        """Devuelve la identidad editable del canal (nombre, lema, descripción, voz, mascota, colores...)."""
        _, svc = ctx.ensure()
        return svc.get_identity()

    @mcp.tool()
    def update_identity(patch: dict[str, Any]) -> dict[str, Any]:
        """Actualiza campos de la identidad del canal; solo se modifican las claves enviadas en patch."""
        _, svc = ctx.ensure()
        if not isinstance(patch, dict) or not patch:
            raise ValueError("patch debe ser un objeto con al menos un campo.")
        identity = dict(svc.get_identity())
        identity.update(patch)
        svc.save_identity(identity)
        return {"identity": identity}

    @mcp.tool()
    def get_mascot() -> dict[str, Any]:
        """Devuelve la ficha editable de Pedernal (mascota del canal)."""
        _, svc = ctx.ensure()
        return svc.get_mascot()

    @mcp.tool()
    def update_mascot(patch: dict[str, Any]) -> dict[str, Any]:
        """Actualiza campos de la ficha de Pedernal; solo se modifican las claves enviadas."""
        _, svc = ctx.ensure()
        if not isinstance(patch, dict) or not patch:
            raise ValueError("patch debe ser un objeto con al menos un campo.")
        mascot = dict(svc.get_mascot())
        mascot.update(patch)
        svc.save_mascot(mascot)
        return {"mascot": mascot}

    # ------------------------------------------------------- versiones / Git
    @mcp.tool()
    def list_versions(path: str | None = None, project_id: str | None = None, limit: int = 30) -> dict[str, Any]:
        """Lista el historial de versiones Git locales de un archivo (path) o de un proyecto."""
        _, svc = ctx.ensure()
        rel = _resolve_path(path) if path else None
        pid = project_id or (_project_for_path(rel) if rel else None)
        rows = svc.versions(rel_path=rel, project_id=pid, limit=max(1, min(int(limit), 200)))
        for r in rows:
            r["short"] = r["commit_hash"][:10]
        return {"rel_path": rel, "project_id": pid, "total": len(rows), "versions": rows}

    @mcp.tool()
    def versioned_assets(project_id: str | None = None, limit: int = 50) -> dict[str, Any]:
        """Lista los archivos que tienen al menos una versión registrada en el Git local de assets."""
        store, _ = ctx.ensure()
        rows = store.distinct_versioned(project_id)
        return {"total": len(rows), "limit": limit, "assets": rows[:max(1, min(int(limit), 200))]}

    @mcp.tool()
    def snapshot_asset(path: str, message: str = "", project_id: str | None = None) -> dict[str, Any]:
        """Crea una versión (commit Git local) de cualquier archivo del canal: video, audio, PDF, guion, etc.

        path es relativo a la raíz del canal. Si el archivo no cambió desde la última versión, no duplica el commit.
        Para archivos >150 MB advierte antes de crearlo (Git guarda una copia completa).
        """
        store, svc = ctx.ensure()
        rel = _resolve_path(path)
        abs_path = svc.root / rel
        if not abs_path.is_file():
            raise ValueError(f"No existe el archivo: {rel}")
        size = abs_path.stat().st_size
        pid = project_id or _project_for_path(rel)
        if pid and not store.get_project(pid):
            pid = None
        msg = message.strip() or f"Versión vía MCP · {abs_path.name}"
        info = svc.snapshot_asset(rel, msg, pid, None)
        out = {"snapshot": info, "size_bytes": size, "size_human": human_size(size), "rel_path": rel}
        if size > BIG_FILE_BYTES:
            out["aviso"] = f"Archivo grande ({human_size(size)}): Git guarda una copia completa por versión."
        return out

    @mcp.tool()
    def restore_version(path: str, commit: str, project_id: str | None = None) -> dict[str, Any]:
        """Restaura un archivo a una versión anterior (commit) de forma reversible.

        Antes de sobrescribir guarda el estado actual como versión automática y registra una nueva versión de trabajo.
        """
        store, svc = ctx.ensure()
        rel = _resolve_path(path)
        pid = project_id or _project_for_path(rel)
        if pid and not store.get_project(pid):
            pid = None
        info = svc.restore_version(rel, commit, pid)
        return {"restored": True, "rel_path": rel, "from_commit": commit, "result": info,
                "hint": "Puedes volver a la versión anterior restaurando el commit de respaldo o el historial."}

    # -------------------------------------------------------- edición manual
    @mcp.tool()
    def update_asset_metadata(asset_id: str, overrides: dict[str, Any] | None = None, reset: bool = False) -> dict[str, Any]:
        """Edita manualmente metadatos de un activo (overrides en SQLite) o restablece los originales con reset=True.

        overrides: pares clave→valor (p. ej. title, creator, description, notes, source, license, mood, annotation, level, url...).
        No se permite modificar claves estructurales (id, kind, rel_path, media...).
        """
        store, svc = ctx.ensure()
        asset = store.get_asset(asset_id)
        if not asset:
            raise ValueError(f"Activo no encontrado: {asset_id}")
        if reset:
            svc.reset_asset_overrides(asset_id)
            return {"reset": True, "asset": _asset_brief(store.get_asset(asset_id))}
        if not isinstance(overrides, dict) or not overrides:
            raise ValueError("Envía overrides con al menos un campo, o reset=True.")
        clean = {}
        for k, v in overrides.items():
            if k in PROTECTED_ASSET_KEYS or str(k).startswith("_"):
                raise ValueError(f"Clave protegida: {k}")
            if v is None:
                continue
            clean[str(k)] = str(v)
        if not clean:
            raise ValueError("No hay overrides válidos para guardar.")
        svc.save_asset_overrides(asset_id, clean)
        return {"updated": True, "asset": _asset_brief(store.get_asset(asset_id))}

    @mcp.tool()
    def update_project(project_id: str, overrides: dict[str, Any]) -> dict[str, Any]:
        """Edita manualmente un proyecto (title, subtitle, question, status, description, youtube_url, thumbnail, etc.)."""
        store, svc = ctx.ensure()
        if not store.get_project(project_id):
            raise ValueError(f"Proyecto no encontrado: {project_id}")
        if not isinstance(overrides, dict) or not overrides:
            raise ValueError("Envía overrides con al menos un campo.")
        bad = [k for k in overrides if k not in PROJECT_OVERRIDE_KEYS]
        if bad:
            raise ValueError(f"Claves no permitidas: {bad}. Permitidas: {sorted(PROJECT_OVERRIDE_KEYS)}")
        clean = {k: "" if v is None else v for k, v in overrides.items()}
        svc.save_project_overrides(project_id, clean)
        p = store.get_project(project_id)
        return {"updated": True, "project": {k: p.get(k) for k in ("id", "title", "status", "question", "subtitle", "description", "youtube_url")},
                "manual_overrides": sorted((p.get("_overrides") or {}).keys())}

    @mcp.tool()
    def attach_pdf(asset_id: str, pdf_path: str) -> dict[str, Any]:
        """Adjunta un PDF local a una fuente (paper): lo copia a Documentales/<ep>/fuentes_pdf/ y lo versiona en Git."""
        store, svc = ctx.ensure()
        asset = store.get_asset(asset_id)
        if not asset:
            raise ValueError(f"Activo no encontrado: {asset_id}")
        if asset.get("kind") != "paper":
            raise ValueError("attach_pdf solo aplica a activos de tipo paper (fuentes).")
        src = Path(pdf_path).expanduser()
        if not src.is_file() or src.suffix.lower() != ".pdf":
            raise ValueError(f"PDF no válido o inexistente: {pdf_path}")
        rel = svc.attach_pdf(asset, src)
        return {"attached": True, "pdf_rel": rel, "asset": _asset_brief(store.get_asset(asset_id)),
                "hint": "El PDF quedó copiado al proyecto y con versión inicial en Git."}

    @mcp.tool()
    def export_state() -> dict[str, Any]:
        """Exporta un volcado JSON completo del estado del sistema y devuelve su ruta."""
        store, svc = ctx.ensure()
        path = svc.export_full_snapshot()
        return {"path": str(path), "size_human": human_size(path.stat().st_size)}

    # ------------------------------------------------------------- recursos
    @mcp.resource("meridiano://inbox")
    def resource_inbox() -> str:
        """Bandeja de OpenCode en Markdown."""
        _, svc = ctx.ensure()
        svc.export_inbox()
        return read_text(svc.exports_dir / "opencode_inbox.md")

    @mcp.resource("meridiano://memoria")
    def resource_memoria() -> str:
        """Memoria del canal (identidad + recuerdos) en Markdown."""
        _, svc = ctx.ensure()
        svc.export_inbox()
        return read_text(svc.exports_dir / "memoria_para_opencode.md")

    @mcp.resource("meridiano://overview")
    def resource_overview() -> str:
        """Resumen del sistema en JSON."""
        return json.dumps(overview(), ensure_ascii=False, indent=2)

    return mcp


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os
    ap = argparse.ArgumentParser(description="Servidor MCP local de MERIDIANO System (stdio)")
    ap.add_argument("--canal", help="Raíz del canal (por defecto autodetecta o usa MERIDIANO_CANAL)")
    ap.add_argument("--data-dir", help="Directorio de datos locales (SQLite, assets.git, exports)")
    ap.add_argument("--demo", action="store_true", help="Forzar canal de demostración")
    args = ap.parse_args(argv if argv is not None else [a for a in __import__("sys").argv[1:]])
    demo = args.demo or os.environ.get("MERIDIANO_DEMO", "").lower() in ("1", "true", "yes", "si", "sí")
    ctx = CanalContext(channel_root=args.canal or os.environ.get("MERIDIANO_CANAL") or None,
                       data_dir=args.data_dir or os.environ.get("MERIDIANO_DATA_DIR") or None,
                       demo=demo)
    server = build_server(ctx)
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())