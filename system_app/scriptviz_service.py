"""Adaptador entre MERIDIANO System y el núcleo scriptviz (Fase 4).

- Detecta las entradas del episodio (beats_es.json preferido y GUION_LITERARIO_ES.md
  como respaldo y contraste; FUENTES.md, INVESTIGACION.md, tts_lexicon.json).
- Cachea auditorías en ``System/data/auditorias/<project>/<input_stem>/<fingerprint>/``
  junto a un ``manifest.json`` con SHA-256/mtime de cada archivo detectado, hashes de
  motor/config y hashes de los artefactos. La clave de caché (``input_signature``)
  cubre contenido de entradas + config + versión de herramienta + hash del código de
  scriptviz y del propio adaptador; el ``fingerprint`` del reporte se guarda también.
- Guarda versiones explícitas en ``Documentales/<ep>/auditoria/<input_stem>/vN_YYYYMMDD/``
  usando el mismo lote atómico de ``renderer.write_artifacts`` y deduplica si el
  fingerprint ya es el de la última versión guardada.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from scriptviz import SCHEMA_VERSION, __version__
from scriptviz.audit import run_audit
from scriptviz.config import config_hash, load_concepts, load_rules, load_tags
from scriptviz.models import canonical_dumps
from scriptviz.parser import load_script
from scriptviz.renderer import write_artifacts

ADAPTER_VERSION = "1"
CACHE_MANIFEST_SCHEMA = "scriptviz.cache-manifest/1"
SAVED_MANIFEST_SCHEMA = "scriptviz.saved-manifest/1"
CORE_DIR = Path(__file__).resolve().parent.parent / "scriptviz"
_ENGINE_SUFFIXES = {".py", ".yaml", ".yml", ".json", ".j2"}


class ScriptVizError(RuntimeError):
    """Error de entrada o de guardado del adaptador."""


@dataclass
class AuditRequest:
    project_id: str
    episode_dir: Path
    script_rel: str | None
    input_path: Path
    input_rel: str
    alternative_path: Path | None = None
    alternative_rel: str | None = None
    source_paths: list[Path] = field(default_factory=list)
    source_rels: list[str] = field(default_factory=list)
    lexicon_path: Path | None = None
    lexicon_rel: str | None = None


@dataclass
class AuditBundle:
    report: dict[str, Any]
    cache_hit: bool
    cache_key: str
    cache_dir: Path
    manifest: dict[str, Any]
    request: AuditRequest


# --------------------------------------------------------------------- utils
def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rel(service: Any, path: Path) -> str:
    try:
        return path.resolve().relative_to(service.root.resolve()).as_posix()
    except ValueError:
        return path.name


@lru_cache(maxsize=1)
def engine_hash() -> str:
    """SHA-256 del código de scriptviz + configuración por defecto + este adaptador."""
    h = hashlib.sha256()
    files: list[Path] = []
    if CORE_DIR.is_dir():
        for p in sorted(CORE_DIR.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix in _ENGINE_SUFFIXES:
                files.append(p)
    files.append(Path(__file__).resolve())
    seen: set[Path] = set()
    for p in files:
        if p in seen:
            continue
        seen.add(p)
        try:
            rel = p.relative_to(CORE_DIR.parent).as_posix()
        except ValueError:
            rel = p.name
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    h.update(ADAPTER_VERSION.encode("ascii"))
    return h.hexdigest()


def _file_record(service: Any, path: Path, role: str) -> dict[str, Any]:
    data = path.read_bytes()
    st = path.stat()
    return {
        "role": role,
        "rel_path": _rel(service, path),
        "name": path.name,
        "size": st.st_size,
        "sha256": _sha256_bytes(data),
        "mtime_ns": st.st_mtime_ns,
        "mtime_iso": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
    }


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _artifact_hashes(directory: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in ("audit_report.json", "reporte_auditoria.md", "dashboard.html"):
        p = directory / name
        if p.is_file():
            data = p.read_bytes()
            out[name] = {"sha256": _sha256_bytes(data), "size": len(data)}
    return out


# ----------------------------------------------------------------- request
def resolve_request(service: Any, project_id: str, script_rel: str | None = None) -> AuditRequest:
    project = service.store.get_project(project_id)
    if not project:
        raise ScriptVizError(f"Proyecto no encontrado: {project_id}")
    episode_dir = service.root / project.get("dir_rel", "")
    if not episode_dir.is_dir():
        raise ScriptVizError(f"No existe la carpeta del episodio: {episode_dir}")

    chosen_rel = script_rel
    if not chosen_rel:
        scripts = project.get("scripts") or []
        literario = next((s for s in scripts if Path(s.get("rel_path", "")).name == "GUION_LITERARIO_ES.md"), None)
        chosen = literario or next((s for s in scripts if s.get("rel_path")), None)
        chosen_rel = chosen.get("rel_path") if chosen else None

    md_path = (service.root / chosen_rel) if chosen_rel else None
    md_name = Path(chosen_rel).name if chosen_rel else None
    json_path = episode_dir / "beats_es.json"
    md_exists = bool(md_path and md_path.is_file())

    if chosen_rel and not md_exists and not (md_name == "GUION_LITERARIO_ES.md" and json_path.is_file()):
        raise ScriptVizError(f"No se encontró el guion del episodio: {chosen_rel} en {episode_dir}")

    if json_path.is_file() and (chosen_rel is None or md_name == "GUION_LITERARIO_ES.md"):
        # Preferencia: beats_es.json; el guion literario Markdown queda como contraste.
        input_path = json_path
        alternative = md_path if (md_exists and md_name == "GUION_LITERARIO_ES.md") else None
    else:
        if not md_exists:
            raise ScriptVizError(f"No se encontró el guion del episodio: {chosen_rel or '(sin scripts)'} en {episode_dir}")
        input_path = md_path
        alternative = None

    if not input_path.is_file():
        raise ScriptVizError(f"No se encontró la entrada de auditoría: {input_path}")

    source_paths: list[Path] = []
    for name in ("FUENTES.md", "INVESTIGACION.md"):
        p = episode_dir / name
        if p.is_file():
            source_paths.append(p)
    lex_path = episode_dir / "tts_lexicon.json"
    lexicon_path = lex_path if lex_path.is_file() else None

    return AuditRequest(
        project_id=project_id,
        episode_dir=episode_dir,
        script_rel=chosen_rel,
        input_path=input_path,
        input_rel=_rel(service, input_path),
        alternative_path=alternative,
        alternative_rel=_rel(service, alternative) if alternative else None,
        source_paths=source_paths,
        source_rels=[_rel(service, p) for p in source_paths],
        lexicon_path=lexicon_path,
        lexicon_rel=_rel(service, lexicon_path) if lexicon_path else None,
    )


def _collect_inputs(service: Any, request: AuditRequest, rules: dict, tags: dict, concepts: dict) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    records.append(_file_record(service, request.input_path, "input"))
    if request.alternative_path and request.alternative_path.is_file():
        records.append(_file_record(service, request.alternative_path, "alternative"))
    for p in request.source_paths:
        records.append(_file_record(service, p, "source"))
    if request.lexicon_path and request.lexicon_path.is_file():
        records.append(_file_record(service, request.lexicon_path, "lexicon"))
    cfg_hash = config_hash({"rules": rules, "tags": tags, "concepts": concepts})
    payload = {
        "adapter_version": ADAPTER_VERSION,
        "engine_hash": engine_hash(),
        "tool_version": __version__,
        "schema": SCHEMA_VERSION,
        "config_hash": cfg_hash,
        "files": sorted(
            [{"role": r["role"], "rel_path": r["rel_path"], "sha256": r["sha256"]} for r in records],
            key=lambda r: (r["role"], r["rel_path"]),
        ),
    }
    signature = _sha256_bytes(canonical_dumps(payload).encode("utf-8"))
    return {"records": records, "signature": signature, "config_hash": cfg_hash}


def current_signature(service: Any, project_id: str, script_rel: str | None = None) -> str:
    """Firma actual de las entradas + config + motor (sin ejecutar la auditoría).

    Sirve para saber si la caché en memoria de la UI sigue siendo válida cuando
    los archivos del episodio cambiaron en disco.
    """
    rules = load_rules()
    tags = load_tags()
    concepts = load_concepts()
    request = resolve_request(service, project_id, script_rel)
    return _collect_inputs(service, request, rules, tags, concepts)["signature"]


def _load_lexicon(request: AuditRequest) -> Any:
    if not request.lexicon_path:
        return None
    try:
        return json.loads(request.lexicon_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScriptVizError(f"tts_lexicon.json inválido: {exc}") from exc


def _cache_base(service: Any, request: AuditRequest) -> Path:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", request.input_path.stem) or "guion"
    return Path(service.data_dir) / "auditorias" / request.project_id / stem


def _manifest_valid(entry_dir: Path, manifest: dict[str, Any], signature: str) -> bool:
    if manifest.get("input_signature") != signature:
        return False
    fp = manifest.get("fingerprint")
    if not fp or entry_dir.name != fp:
        return False
    artifacts = manifest.get("artifacts") or {}
    for name in ("audit_report.json", "reporte_auditoria.md", "dashboard.html"):
        meta = artifacts.get(name)
        p = entry_dir / name
        if not meta or not p.is_file():
            return False
        if _sha256_bytes(p.read_bytes()) != meta.get("sha256"):
            return False
    return True


def _find_cache_hit(service: Any, request: AuditRequest, signature: str) -> tuple[Path, dict[str, Any]] | None:
    base = _cache_base(service, request)
    if not base.is_dir():
        return None
    for entry in sorted(base.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        mpath = entry / "manifest.json"
        if not mpath.is_file():
            continue
        try:
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if _manifest_valid(entry, manifest, signature):
            return entry, manifest
    return None


# ----------------------------------------------------------------- audit
def audit_project_script(service: Any, project_id: str, script_rel: str | None = None, *,
                         refresh: bool = False, now: str | None = None) -> AuditBundle:
    """Audita el guion del proyecto usando caché por firma de entradas + motor + config."""
    rules = load_rules()
    tags = load_tags()
    concepts = load_concepts()
    request = resolve_request(service, project_id, script_rel)
    collected = _collect_inputs(service, request, rules, tags, concepts)
    signature = collected["signature"]

    if not refresh:
        hit = _find_cache_hit(service, request, signature)
        if hit is not None:
            entry_dir, manifest = hit
            report = json.loads((entry_dir / "audit_report.json").read_text(encoding="utf-8"))
            return AuditBundle(report=report, cache_hit=True, cache_key=signature,
                               cache_dir=entry_dir, manifest=manifest, request=request)

    script = load_script(request.input_path)
    alt_script = load_script(request.alternative_path) if request.alternative_path else None
    sources = [p.read_text(encoding="utf-8") for p in request.source_paths]
    lexicon = _load_lexicon(request)
    report = run_audit(
        script, rules=rules, tags=tags, concepts_cfg=concepts,
        sources=sources if sources else None, lexicon=lexicon,
        now=now, alternative_script=alt_script,
    )

    entry_dir = _cache_base(service, request) / report["fingerprint"]
    write_artifacts(report, entry_dir)
    manifest = {
        "manifest_schema": CACHE_MANIFEST_SCHEMA,
        "fingerprint": report["fingerprint"],
        "input_signature": signature,
        "adapter_version": ADAPTER_VERSION,
        "engine_hash": engine_hash(),
        "tool_version": __version__,
        "schema": SCHEMA_VERSION,
        "config_hash": collected["config_hash"],
        "created_at": now or report.get("generated_at"),
        "input": {
            "format": report["input"]["format"],
            "rel_path": request.input_rel,
            "alternative_rel_path": request.alternative_rel,
        },
        "files": collected["records"],
        "artifacts": _artifact_hashes(entry_dir),
    }
    _atomic_write_text(entry_dir / "manifest.json", canonical_dumps(manifest, pretty=True))
    return AuditBundle(report=report, cache_hit=False, cache_key=signature,
                       cache_dir=entry_dir, manifest=manifest, request=request)


# ----------------------------------------------------------------- save versioned
_VERSION_RE = re.compile(r"^v(\d+)_(\d{8})$")


def _existing_versions(episode_audit_dir: Path) -> list[tuple[int, Path]]:
    if not episode_audit_dir.is_dir():
        return []
    out: list[tuple[int, Path]] = []
    for p in episode_audit_dir.iterdir():
        if not p.is_dir():
            continue
        m = _VERSION_RE.match(p.name)
        if m:
            out.append((int(m.group(1)), p))
    out.sort(key=lambda t: t[0])
    return out


def _read_saved_fingerprint(version_dir: Path) -> str | None:
    mpath = version_dir / "manifest.json"
    if mpath.is_file():
        try:
            m = json.loads(mpath.read_text(encoding="utf-8"))
            if m.get("fingerprint"):
                return str(m["fingerprint"])
        except (OSError, json.JSONDecodeError):
            pass
    rpath = version_dir / "audit_report.json"
    if rpath.is_file():
        try:
            return json.loads(rpath.read_text(encoding="utf-8")).get("fingerprint")
        except (OSError, json.JSONDecodeError):
            pass
    return None


def _date_tag(report: dict[str, Any], now: str | None) -> str:
    raw = now or report.get("generated_at") or ""
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return dt.strftime("%Y%m%d")
    except ValueError:
        return datetime.now().strftime("%Y%m%d")


def save_audit_report(service: Any, project_id: str, script_rel: str | None = None, *,
                      bundle: AuditBundle | None = None, now: str | None = None) -> dict[str, Any]:
    """Guarda una versión explícita en Documentales/<ep>/auditoria/<stem>/vN_YYYYMMDD/.

    - Si el fingerprint coincide con la última versión guardada, no duplica: devuelve
      ``deduplicated=True`` y la versión existente.
    - Cada versión nueva referencia el fingerprint anterior en su manifest.json.
    - Los artefactos se escriben con el lote atómico de ``write_artifacts`` y luego se
      versionan en el Git local de System (snapshot_asset por archivo).
    """
    bundle = bundle or audit_project_script(service, project_id, script_rel, now=now)
    report = bundle.report
    fp = report.get("fingerprint")
    if not fp:
        raise ScriptVizError("El reporte no tiene fingerprint; vuelve a ejecutar la auditoría.")
    request = bundle.request
    episode_dir = request.episode_dir
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", request.input_path.stem) or "guion"
    audit_root = episode_dir / "auditoria" / stem
    versions = _existing_versions(audit_root)
    last_n, last_dir = (versions[-1] if versions else (0, None))
    last_fp = _read_saved_fingerprint(last_dir) if last_dir else None

    if last_dir is not None and last_fp == fp:
        return {
            "saved": False,
            "deduplicated": True,
            "version": last_dir.name.split("_", 1)[0],
            "version_label": last_dir.name,
            "version_dir": str(last_dir),
            "rel_dir": _rel(service, last_dir),
            "fingerprint": fp,
            "previous_fingerprint": None,
            "files": [],
            "snapshots": [],
            "snapshot_errors": [],
        }

    n = last_n + 1
    date_tag = _date_tag(report, now)
    label = f"v{n}_{date_tag}"
    version_dir = audit_root / label
    write_artifacts(report, version_dir)
    manifest = {
        "manifest_schema": SAVED_MANIFEST_SCHEMA,
        "version": f"v{n}",
        "version_label": label,
        "date": date_tag,
        "fingerprint": fp,
        "previous_fingerprint": last_fp,
        "created_at": now or report.get("generated_at"),
        "input_signature": bundle.cache_key,
        "source_cache": _rel(service, bundle.cache_dir) if bundle.cache_dir.exists() else None,
        "input": {
            "format": report["input"]["format"],
            "rel_path": request.input_rel,
            "alternative_rel_path": request.alternative_rel,
        },
        "files": bundle.manifest.get("files", []),
        "artifacts": _artifact_hashes(version_dir),
    }
    _atomic_write_text(version_dir / "manifest.json", canonical_dumps(manifest, pretty=True))

    written = [version_dir / name for name in ("audit_report.json", "reporte_auditoria.md", "dashboard.html", "manifest.json")]
    snapshots: list[Any] = []
    snapshot_errors: list[str] = []
    message = f"Auditoría scriptviz {label} · {stem} · fingerprint {fp[:12]}"
    if last_fp:
        message += f" · prev {last_fp[:12]}"
    for p in written:
        try:
            snap = service.snapshot_asset(_rel(service, p), message, project_id=project_id)
            snapshots.append(snap)
        except Exception as exc:  # no bloquear el guardado si Git local falla
            snapshot_errors.append(f"{p.name}: {exc}")
    return {
        "saved": True,
        "deduplicated": False,
        "version": f"v{n}",
        "version_label": label,
        "version_dir": str(version_dir),
        "rel_dir": _rel(service, version_dir),
        "fingerprint": fp,
        "previous_fingerprint": last_fp,
        "files": [str(p) for p in written],
        "snapshots": snapshots,
        "snapshot_errors": snapshot_errors,
    }


def clear_project_cache(service: Any, project_id: str | None = None) -> int:
    """Borra entradas de caché (opcionalmente solo de un proyecto). Devuelve directorios eliminados."""
    import shutil

    root = Path(service.data_dir) / "auditorias"
    target = root / project_id if project_id else root
    if not target.exists():
        return 0
    count = 0
    for p in sorted(target.rglob("manifest.json")):
        if p.is_file():
            entry = p.parent
            shutil.rmtree(entry, ignore_errors=True)
            count += 1
    if project_id and target.is_dir() and not any(target.iterdir()):
        shutil.rmtree(target, ignore_errors=True)
    return count