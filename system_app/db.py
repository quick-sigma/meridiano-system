"""Capa de persistencia local en SQLite.

Toda la información estructurada del Sistema vive en `system.sqlite3`:
proyectos y assets indexados (con overrides manuales), comentarios, anotaciones,
comentarios de redes, cuentas, informes, memorias, versiones Git y actividad.
Los archivos originales del canal nunca se duplican aquí.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    slug TEXT,
    title TEXT,
    data_json TEXT NOT NULL,
    overrides_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    title TEXT,
    data_json TEXT NOT NULL,
    overrides_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assets_project_kind ON assets(project_id, kind);
CREATE TABLE IF NOT EXISTS comments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    section TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_label TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'nota',
    author TEXT NOT NULL DEFAULT 'Director',
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'abierto',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_project ON comments(project_id, section);
CREATE TABLE IF NOT EXISTS annotations (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    t REAL NOT NULL DEFAULT 0,
    end_t REAL,
    kind TEXT NOT NULL DEFAULT 'correccion',
    body TEXT NOT NULL,
    region_json TEXT,
    status TEXT NOT NULL DEFAULT 'abierto',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS social_comments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'YouTube',
    author TEXT NOT NULL,
    body TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'pregunta',
    target_label TEXT NOT NULL DEFAULT '',
    published_at TEXT,
    status TEXT NOT NULL DEFAULT 'pendiente',
    reply_body TEXT NOT NULL DEFAULT '',
    replied_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    display_name TEXT NOT NULL,
    handle TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Conectada',
    followers TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'informe_ia',
    report_date TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scorecards (
    project_id TEXT PRIMARY KEY,
    rel_path TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Dirección',
    body TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    pinned INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'Director',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asset_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT,
    rel_path TEXT NOT NULL,
    asset_id TEXT,
    commit_hash TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT 'Director',
    auto INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_versions_path ON asset_versions(rel_path, created_at);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS script_designs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    script_rel TEXT NOT NULL,
    quote TEXT NOT NULL,
    start_offset INTEGER NOT NULL DEFAULT 0,
    end_offset INTEGER NOT NULL DEFAULT 0,
    line_start INTEGER,
    line_end INTEGER,
    title TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'visual',
    description TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'abierto',
    anchor_ok INTEGER NOT NULL DEFAULT 1,
    author TEXT NOT NULL DEFAULT 'Director',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_script_designs ON script_designs(project_id, script_rel);
"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex[:12]
    return f"{prefix}{raw}" if prefix else raw


def _loads(raw: Any, default: Any = None):
    if raw in (None, ""):
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def merge_overrides(base: dict, overrides: dict) -> dict:
    out = dict(base)
    out.update(overrides or {})
    out["_overrides"] = overrides or {}
    return out


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.db_path = self.data_dir / "system.sqlite3"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.db_path, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys=ON")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def init_schema(self) -> None:
        con = sqlite3.connect(self.db_path, timeout=20)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.executescript(SCHEMA)
            con.commit()
        finally:
            con.close()

    # ------------------------------------------------------------------ kv
    def kv_get(self, key: str, default: Any = None) -> Any:
        with self.connect() as con:
            row = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return _loads(row["value"], default) if row else default

    def kv_set(self, key: str, value: Any) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def kv_has(self, key: str) -> bool:
        with self.connect() as con:
            return con.execute("SELECT 1 FROM kv WHERE key=?", (key,)).fetchone() is not None

    # -------------------------------------------------------------- projects
    @staticmethod
    def _upsert_project_con(con: sqlite3.Connection, project: dict, ts: str | None = None) -> None:
        ts = ts or now_iso()
        pid = project["id"]
        base = {k: v for k, v in project.items() if not k.startswith("_") and k != "overrides"}
        con.execute(
            """INSERT INTO projects(id, slug, title, data_json, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 slug=excluded.slug, title=excluded.title, data_json=excluded.data_json,
                 updated_at=excluded.updated_at""",
            (pid, project.get("slug", pid), project.get("title", pid),
             json.dumps(base, ensure_ascii=False), ts, ts),
        )

    def upsert_project(self, project: dict) -> None:
        with self.connect() as con:
            self._upsert_project_con(con, project)

    def update_project_overrides(self, pid: str, overrides: dict) -> None:
        with self.connect() as con:
            row = con.execute("SELECT overrides_json FROM projects WHERE id=?", (pid,)).fetchone()
            current = _loads(row["overrides_json"], {}) if row else {}
            current.update(overrides)
            con.execute(
                "UPDATE projects SET overrides_json=?, updated_at=? WHERE id=?",
                (json.dumps(current, ensure_ascii=False), now_iso(), pid),
            )

    def prune_projects(self, valid_ids: Iterable[str]) -> None:
        valid = list(valid_ids)
        with self.connect() as con:
            if not valid:
                con.execute("DELETE FROM projects")
                return
            marks = ",".join("?" for _ in valid)
            con.execute(f"DELETE FROM projects WHERE id NOT IN ({marks})", valid)

    def _project_from_row(self, row: sqlite3.Row) -> dict:
        base = _loads(row["data_json"], {})
        overrides = _loads(row["overrides_json"], {})
        return merge_overrides(base, overrides)

    def get_projects(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM projects ORDER BY id").fetchall()
            counts = con.execute(
                "SELECT project_id, kind, COUNT(*) AS n FROM assets GROUP BY project_id, kind"
            ).fetchall()
        count_map: dict[str, dict[str, int]] = {}
        for c in counts:
            count_map.setdefault(c["project_id"], {})[c["kind"]] = c["n"]
        out = []
        for row in rows:
            p = self._project_from_row(row)
            p["counts"] = count_map.get(p["id"], {})
            out.append(p)
        return out

    def get_project(self, pid: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        if not row:
            return None
        project = self._project_from_row(row)
        with self.connect() as con:
            counts = con.execute(
                "SELECT kind, COUNT(*) AS n FROM assets WHERE project_id=? GROUP BY kind", (pid,)
            ).fetchall()
        project["counts"] = {c["kind"]: c["n"] for c in counts}
        return project

    # ---------------------------------------------------------------- assets
    def upsert_asset(self, asset: dict) -> None:
        base = {k: v for k, v in asset.items() if k != "_overrides"}
        ts = now_iso()
        with self.connect() as con:
            con.execute(
                """INSERT INTO assets(id, project_id, kind, rel_path, title, data_json, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     project_id=excluded.project_id, kind=excluded.kind, rel_path=excluded.rel_path,
                     title=excluded.title, data_json=excluded.data_json, updated_at=excluded.updated_at""",
                (asset["id"], asset["project_id"], asset["kind"], asset["rel_path"],
                 asset.get("title", ""), json.dumps(base, ensure_ascii=False), ts),
            )

    @staticmethod
    def _replace_assets_con(con: sqlite3.Connection, project_id: str, kind: str,
                            assets: list[dict], ts: str | None = None) -> None:
        ts = ts or now_iso()
        existing = {
            r["id"]: r["overrides_json"]
            for r in con.execute(
                "SELECT id, overrides_json FROM assets WHERE project_id=? AND kind=?",
                (project_id, kind),
            ).fetchall()
        }
        new_ids = set()
        for asset in assets:
            base = {k: v for k, v in asset.items() if k != "_overrides"}
            new_ids.add(asset["id"])
            con.execute(
                """INSERT INTO assets(id, project_id, kind, rel_path, title, data_json, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     project_id=excluded.project_id, kind=excluded.kind, rel_path=excluded.rel_path,
                     title=excluded.title, data_json=excluded.data_json, updated_at=excluded.updated_at""",
                (asset["id"], project_id, kind, asset["rel_path"], asset.get("title", ""),
                 json.dumps(base, ensure_ascii=False), ts),
            )
        stale = [aid for aid in existing if aid not in new_ids]
        for aid in stale:
            con.execute("DELETE FROM assets WHERE id=?", (aid,))

    def replace_assets(self, project_id: str, kind: str, assets: list[dict]) -> None:
        """Sincroniza una categoría conservando los overrides de los assets existentes."""
        with self.connect() as con:
            self._replace_assets_con(con, project_id, kind, assets)

    def apply_sync(self, projects: list[dict], assets_by_kind: dict[tuple[str, str], list[dict]],
                   seen_project_ids: Iterable[str]) -> None:
        """Aplica una sincronización completa en UNA sola transacción (mucho más rápido en NTFS).

        projects: lista de proyectos escaneados.
        assets_by_kind: {(project_id, kind): [assets...]}.
        seen_project_ids: proyectos que siguen existiendo en disco; el resto se elimina.
        """
        ts = now_iso()
        seen = [str(x) for x in seen_project_ids]
        with self.connect() as con:
            for project in projects:
                self._upsert_project_con(con, project, ts)
            for (project_id, kind), assets in assets_by_kind.items():
                self._replace_assets_con(con, project_id, kind, assets, ts)
            if seen:
                marks = ",".join("?" for _ in seen)
                keep = set(seen)
                existing_pids = [r["id"] for r in con.execute("SELECT id FROM projects").fetchall()]
                for pid in existing_pids:
                    if pid not in keep:
                        con.execute("DELETE FROM assets WHERE project_id=?", (pid,))
                con.execute(f"DELETE FROM projects WHERE id NOT IN ({marks})", seen)
            else:
                con.execute("DELETE FROM assets")
                con.execute("DELETE FROM projects")

    def _asset_from_row(self, row: sqlite3.Row) -> dict:
        base = _loads(row["data_json"], {})
        overrides = _loads(row["overrides_json"], {})
        return merge_overrides(base, overrides)

    def get_assets(self, project_id: str, kind: str | None = None) -> list[dict]:
        q = "SELECT * FROM assets WHERE project_id=?"
        args: list[Any] = [project_id]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        with self.connect() as con:
            rows = con.execute(q, args).fetchall()
        return [self._asset_from_row(r) for r in rows]

    def get_asset(self, aid: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
        return self._asset_from_row(row) if row else None

    def set_asset_overrides(self, aid: str, overrides: dict) -> None:
        with self.connect() as con:
            row = con.execute("SELECT overrides_json FROM assets WHERE id=?", (aid,)).fetchone()
            current = _loads(row["overrides_json"], {}) if row else {}
            current.update(overrides)
            con.execute(
                "UPDATE assets SET overrides_json=?, updated_at=? WHERE id=?",
                (json.dumps(current, ensure_ascii=False), now_iso(), aid),
            )

    def reset_asset_overrides(self, aid: str) -> None:
        with self.connect() as con:
            con.execute("UPDATE assets SET overrides_json='{}', updated_at=? WHERE id=?", (now_iso(), aid))

    # -------------------------------------------------------------- comments
    def list_comments(self, project_id: str | None = None, section: str | None = None) -> list[dict]:
        q = "SELECT * FROM comments WHERE 1=1"
        args: list[Any] = []
        if project_id:
            q += " AND project_id=?"
            args.append(project_id)
        if section:
            q += " AND section=?"
            args.append(section)
        q += " ORDER BY created_at DESC"
        with self.connect() as con:
            return [dict(r) for r in con.execute(q, args).fetchall()]

    def get_comment(self, cid: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM comments WHERE id=?", (cid,)).fetchone()
        return dict(row) if row else None

    def add_comment(self, project_id: str, section: str, target_type: str, target_id: str,
                    target_label: str, body: str, kind: str = "nota",
                    author: str = "Director", status: str = "abierto") -> dict:
        cid = new_id("cm_")
        ts = now_iso()
        with self.connect() as con:
            con.execute(
                """INSERT INTO comments(id, project_id, section, target_type, target_id, target_label,
                                        kind, author, body, status, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, project_id, section, target_type, target_id, target_label, kind, author,
                 body.strip(), status, ts, ts),
            )
        return self.get_comment(cid)  # type: ignore[return-value]

    def update_comment(self, cid: str, **fields) -> None:
        allowed = {"body", "kind", "status", "author", "target_label"}
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(cid)
        with self.connect() as con:
            con.execute(f"UPDATE comments SET {', '.join(sets)} WHERE id=?", args)

    def delete_comment(self, cid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM comments WHERE id=?", (cid,))

    # ----------------------------------------------------------- annotations
    def list_annotations(self, project_id: str) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM annotations WHERE project_id=? ORDER BY t, created_at", (project_id,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["region"] = _loads(r["region_json"], None)
            out.append(d)
        return out

    def add_annotation(self, project_id: str, t: float, body: str, kind: str = "correccion",
                       end_t: float | None = None, region: dict | None = None) -> dict:
        aid = new_id("an_")
        ts = now_iso()
        with self.connect() as con:
            con.execute(
                """INSERT INTO annotations(id, project_id, t, end_t, kind, body, region_json, status, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (aid, project_id, float(t), end_t, kind, body.strip(),
                 json.dumps(region) if region else None, "abierto", ts, ts),
            )
        return next(a for a in self.list_annotations(project_id) if a["id"] == aid)

    def update_annotation(self, aid: str, **fields) -> None:
        allowed = {"body", "kind", "status", "t", "end_t", "region"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "region":
                sets.append("region_json=?")
                args.append(json.dumps(v) if v else None)
            else:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(aid)
        with self.connect() as con:
            con.execute(f"UPDATE annotations SET {', '.join(sets)} WHERE id=?", args)

    def delete_annotation(self, aid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM annotations WHERE id=?", (aid,))

    # ---------------------------------------------------------- script designs
    @staticmethod
    def _design_from_row(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["attachments"] = _loads(d.pop("attachments_json", "[]"), []) or []
        d["anchor_ok"] = bool(d.get("anchor_ok", 1))
        return d

    def list_script_designs(self, project_id: str | None = None, script_rel: str | None = None,
                            status: str | None = None) -> list[dict]:
        q = "SELECT * FROM script_designs WHERE 1=1"
        args: list[Any] = []
        if project_id:
            q += " AND project_id=?"
            args.append(project_id)
        if script_rel:
            q += " AND script_rel=?"
            args.append(script_rel)
        if status:
            q += " AND status=?"
            args.append(status)
        q += " ORDER BY COALESCE(line_start, 0), start_offset, created_at"
        with self.connect() as con:
            rows = con.execute(q, args).fetchall()
        return [self._design_from_row(r) for r in rows]

    def get_script_design(self, design_id: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM script_designs WHERE id=?", (design_id,)).fetchone()
        return self._design_from_row(row) if row else None

    def add_script_design(self, project_id: str, script_rel: str, quote: str,
                          start_offset: int = 0, end_offset: int = 0,
                          line_start: int | None = None, line_end: int | None = None,
                          title: str = "", description: str = "", kind: str = "visual",
                          attachments: list[dict] | None = None, status: str = "abierto",
                          anchor_ok: bool = True, author: str = "Director") -> dict:
        did = new_id("sd_")
        ts = now_iso()
        with self.connect() as con:
            con.execute(
                """INSERT INTO script_designs(id, project_id, script_rel, quote, start_offset, end_offset,
                                              line_start, line_end, title, kind, description,
                                              attachments_json, status, anchor_ok, author, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (did, project_id, script_rel, quote, int(start_offset), int(end_offset),
                 line_start, line_end, title.strip(), kind, description.strip(),
                 json.dumps(attachments or [], ensure_ascii=False), status,
                 1 if anchor_ok else 0, author, ts, ts),
            )
        return self.get_script_design(did)  # type: ignore[return-value]

    def update_script_design(self, design_id: str, **fields) -> None:
        allowed = {"script_rel", "quote", "start_offset", "end_offset", "line_start", "line_end",
                   "title", "kind", "description", "attachments", "status", "anchor_ok"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "attachments":
                sets.append("attachments_json=?")
                args.append(json.dumps(v or [], ensure_ascii=False))
            elif k == "anchor_ok":
                sets.append("anchor_ok=?")
                args.append(1 if v else 0)
            else:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(design_id)
        with self.connect() as con:
            con.execute(f"UPDATE script_designs SET {', '.join(sets)} WHERE id=?", args)

    def delete_script_design(self, design_id: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM script_designs WHERE id=?", (design_id,))

    # ------------------------------------------------------ social comments
    def list_social_comments(self, project_id: str) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM social_comments WHERE project_id=? ORDER BY COALESCE(published_at, created_at) DESC",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_social_comment(self, project_id: str, author: str, body: str, kind: str = "pregunta",
                           platform: str = "YouTube", target_label: str = "",
                           published_at: str | None = None, status: str = "pendiente") -> dict:
        cid = new_id("sc_")
        ts = now_iso()
        with self.connect() as con:
            con.execute(
                """INSERT INTO social_comments(id, project_id, platform, author, body, kind, target_label,
                                               published_at, status, reply_body, replied_at, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, project_id, platform, author, body.strip(), kind, target_label,
                 published_at or ts, status, "", None, ts, ts),
            )
        return next(c for c in self.list_social_comments(project_id) if c["id"] == cid)

    def update_social_comment(self, cid: str, **fields) -> None:
        allowed = {"author", "body", "kind", "platform", "target_label", "published_at",
                   "status", "reply_body", "replied_at"}
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(cid)
        with self.connect() as con:
            con.execute(f"UPDATE social_comments SET {', '.join(sets)} WHERE id=?", args)

    def delete_social_comment(self, cid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM social_comments WHERE id=?", (cid,))

    # --------------------------------------------------------------- accounts
    def list_accounts(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM accounts ORDER BY sort_order, platform").fetchall()
        return [dict(r) for r in rows]

    def save_account(self, data: dict) -> dict:
        ts = now_iso()
        aid = data.get("id") or new_id("ac_")
        fields = (data.get("platform", "Plataforma"), data.get("display_name", ""),
                  data.get("handle", ""), data.get("url", ""), data.get("status", "Conectada"),
                  str(data.get("followers", "")), data.get("notes", ""), int(data.get("sort_order", 0)))
        with self.connect() as con:
            con.execute(
                """INSERT INTO accounts(id, platform, display_name, handle, url, status, followers, notes,
                                        sort_order, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET platform=excluded.platform, display_name=excluded.display_name,
                     handle=excluded.handle, url=excluded.url, status=excluded.status, followers=excluded.followers,
                     notes=excluded.notes, sort_order=excluded.sort_order, updated_at=excluded.updated_at""",
                (aid, *fields, ts, ts),
            )
        return next(a for a in self.list_accounts() if a["id"] == aid)

    def delete_account(self, aid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM accounts WHERE id=?", (aid,))

    # ---------------------------------------------------------------- reports
    def list_reports(self, project_id: str) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM reports WHERE project_id=? ORDER BY COALESCE(NULLIF(report_date,''), created_at) DESC",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_report(self, rid: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
        return dict(row) if row else None

    def save_report(self, data: dict) -> dict:
        ts = now_iso()
        rid = data.get("id") or new_id("rp_")
        with self.connect() as con:
            con.execute(
                """INSERT INTO reports(id, project_id, title, kind, report_date, summary, body, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET title=excluded.title, kind=excluded.kind,
                     report_date=excluded.report_date, summary=excluded.summary, body=excluded.body,
                     updated_at=excluded.updated_at""",
                (rid, data["project_id"], data.get("title", "Sin título"), data.get("kind", "informe_ia"),
                 data.get("report_date", ""), data.get("summary", ""), data.get("body", ""), ts, ts),
            )
        return self.get_report(rid)  # type: ignore[return-value]

    def delete_report(self, rid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM reports WHERE id=?", (rid,))

    # ------------------------------------------------------------- scorecards
    def save_scorecard(self, project_id: str, rel_path: str, data: dict) -> None:
        with self.connect() as con:
            con.execute(
                """INSERT INTO scorecards(project_id, rel_path, data_json, updated_at)
                   VALUES(?,?,?,?)
                   ON CONFLICT(project_id) DO UPDATE SET rel_path=excluded.rel_path,
                     data_json=excluded.data_json, updated_at=excluded.updated_at""",
                (project_id, rel_path, json.dumps(data, ensure_ascii=False), now_iso()),
            )

    def get_scorecard(self, project_id: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM scorecards WHERE project_id=?", (project_id,)).fetchone()
        if not row:
            return None
        data = _loads(row["data_json"], {})
        return {"project_id": row["project_id"], "rel_path": row["rel_path"],
                "updated_at": row["updated_at"], "data": data}

    def list_scorecards(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT project_id, rel_path, data_json, updated_at FROM scorecards ORDER BY project_id").fetchall()
        out = []
        for r in rows:
            data = _loads(r["data_json"], {})
            sc = data.get("score") if isinstance(data, dict) else {}
            out.append({"project_id": r["project_id"], "rel_path": r["rel_path"],
                        "updated_at": r["updated_at"], "score": (sc or {}).get("value"),
                        "band": (sc or {}).get("band"), "episode": (data.get("campaign") or {}).get("episode") if isinstance(data, dict) else None})
        return out

    def delete_scorecard(self, project_id: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM scorecards WHERE project_id=?", (project_id,))

    # --------------------------------------------------------------- memories
    def list_memories(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM memories ORDER BY pinned DESC, updated_at DESC").fetchall()
        return [dict(r) for r in rows]

    def save_memory(self, data: dict) -> dict:
        ts = now_iso()
        mid = data.get("id") or new_id("mem_")
        with self.connect() as con:
            con.execute(
                """INSERT INTO memories(id, title, category, body, tags, pinned, source, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET title=excluded.title, category=excluded.category,
                     body=excluded.body, tags=excluded.tags, pinned=excluded.pinned, source=excluded.source,
                     updated_at=excluded.updated_at""",
                (mid, data.get("title", "Sin título").strip(), data.get("category", "Dirección"),
                 data.get("body", "").strip(), data.get("tags", ""), int(bool(data.get("pinned", 0))),
                 data.get("source", "Director"), ts, ts),
            )
        return next(m for m in self.list_memories() if m["id"] == mid)

    def delete_memory(self, mid: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM memories WHERE id=?", (mid,))

    # --------------------------------------------------------------- versions
    def record_version(self, project_id: str | None, rel_path: str, commit_hash: str, message: str,
                       size: int, sha256: str, asset_id: str | None = None, auto: bool = False,
                       author: str = "Director") -> int:
        with self.connect() as con:
            cur = con.execute(
                """INSERT INTO asset_versions(project_id, rel_path, asset_id, commit_hash, message, size, sha256,
                                              author, auto, created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (project_id, rel_path, asset_id, commit_hash, message, int(size), sha256, author,
                 int(auto), now_iso()),
            )
            return int(cur.lastrowid)

    def list_versions(self, rel_path: str | None = None, project_id: str | None = None,
                      limit: int = 200) -> list[dict]:
        q = "SELECT * FROM asset_versions WHERE 1=1"
        args: list[Any] = []
        if rel_path:
            q += " AND rel_path=?"
            args.append(rel_path)
        if project_id:
            q += " AND project_id=?"
            args.append(project_id)
        q += " ORDER BY created_at DESC, id DESC LIMIT ?"
        args.append(limit)
        with self.connect() as con:
            return [dict(r) for r in con.execute(q, args).fetchall()]

    def distinct_versioned(self, project_id: str | None = None) -> list[dict]:
        q = """SELECT rel_path, project_id, MAX(created_at) AS last_at, COUNT(*) AS n,
                      (SELECT commit_hash FROM asset_versions v2 WHERE v2.rel_path=v.rel_path
                       ORDER BY created_at DESC, id DESC LIMIT 1) AS last_commit,
                      (SELECT message FROM asset_versions v3 WHERE v3.rel_path=v.rel_path
                       ORDER BY created_at DESC, id DESC LIMIT 1) AS last_message
               FROM asset_versions v"""
        args: list[Any] = []
        if project_id:
            q += " WHERE project_id=?"
            args.append(project_id)
        q += " GROUP BY rel_path ORDER BY last_at DESC"
        with self.connect() as con:
            return [dict(r) for r in con.execute(q, args).fetchall()]

    # --------------------------------------------------------------- activity
    def log_activity(self, project_id: str | None, kind: str, title: str, detail: str = "") -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO activity(project_id, kind, title, detail, created_at) VALUES(?,?,?,?,?)",
                (project_id, kind, title, detail, now_iso()),
            )

    def list_activity(self, limit: int = 30) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # --------------------------------------------------------------- exports
    def export_snapshot(self) -> dict:
        """Volcado completo para respaldo / lectura de OpenCode."""
        tables = ["projects", "assets", "comments", "annotations", "script_designs",
                  "social_comments", "accounts", "reports", "scorecards", "memories", "asset_versions", "activity"]
        out: dict[str, Any] = {"generado_en": now_iso(), "kv": {}}
        with self.connect() as con:
            for key, value in con.execute("SELECT key, value FROM kv").fetchall():
                out["kv"][key] = _loads(value, value)
            for t in tables:
                out[t] = [dict(r) for r in con.execute(f"SELECT * FROM {t}").fetchall()]
        return out
