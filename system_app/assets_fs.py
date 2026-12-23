"""Sistema de archivos versionado con Git local.

`GitAssetFS` usa un repositorio Git *bare* aislado (`data/assets.git`) cuyo
work-tree es la raíz del canal. Así los assets originales se versionan en su
mismo lugar, sin copiar el canal ni crear un `.git` dentro de `Canal/`.

Cada versión es un commit real de Git; el hash, tamaño y sha256 se indexan en
SQLite mediante `AssetVersionService`. Restaurar una versión:
1) crea automáticamente un snapshot del estado actual (la restauración es reversible),
2) escribe el contenido histórico con `git show <commit>:<ruta>`.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .db import Store


class GitAssetError(RuntimeError):
    pass


class GitAssetFS:
    def __init__(self, channel_root: Path, git_dir: Path, author_name: str = "Director MERIDIANO",
                 author_email: str = "director@meridiano.local"):
        self.root = Path(channel_root).absolute()
        self.git_dir = Path(git_dir).absolute()
        self.author_name = author_name
        self.author_email = author_email
        self._init_repo()

    # ------------------------------------------------------------- plumbing
    def _env(self) -> dict:
        env = os.environ.copy()
        env.setdefault("GIT_AUTHOR_NAME", self.author_name)
        env.setdefault("GIT_AUTHOR_EMAIL", self.author_email)
        env.setdefault("GIT_COMMITTER_NAME", self.author_name)
        env.setdefault("GIT_COMMITTER_EMAIL", self.author_email)
        env["GIT_TERMINAL_PROMPT"] = "0"
        return env

    def _cmd(self, *args: str) -> list[str]:
        return ["git", f"--git-dir={self.git_dir}", f"--work-tree={self.root}", *args]

    def _run(self, *args: str, check: bool = True, binary: bool = False,
             timeout: int | None = None) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            self._cmd(*args),
            cwd=str(self.root),
            env=self._env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        if check and proc.returncode != 0:
            if binary:
                err = proc.stderr.decode("utf-8", "replace").strip()
            else:
                err = (proc.stderr or b"").decode("utf-8", "replace").strip()
            raise GitAssetError(f"git {' '.join(args[:3])}: {err or 'error desconocido'}")
        if not binary:
            proc.stdout = proc.stdout.decode("utf-8", "replace")  # type: ignore[assignment]
            proc.stderr = proc.stderr.decode("utf-8", "replace")  # type: ignore[assignment]
        return proc

    def _init_repo(self) -> None:
        self.git_dir.parent.mkdir(parents=True, exist_ok=True)
        if not (self.git_dir / "HEAD").exists():
            subprocess.run(["git", "init", "--bare", "-q", str(self.git_dir)], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for key, value in (
            ("user.name", self.author_name),
            ("user.email", self.author_email),
            ("core.quotepath", "false"),
            ("core.autocrlf", "false"),
            ("commit.gpgsign", "false"),
            ("gc.auto", "0"),
        ):
            self._run("config", key, value)

    def rel_path(self, path: str | Path) -> str:
        p = Path(path)
        if not p.is_absolute():
            p = self.root / p
        p = Path(os.path.normpath(str(p.absolute())))
        try:
            rel = p.relative_to(self.root)
        except ValueError as exc:
            raise GitAssetError(f"El archivo está fuera del canal: {path}") from exc
        return rel.as_posix()

    def abs_path(self, rel_path: str) -> Path:
        return (self.root / rel_path).absolute()

    def is_repo_ready(self) -> bool:
        return (self.git_dir / "HEAD").exists()

    def has_commits(self) -> bool:
        return self._run("rev-parse", "--verify", "HEAD", check=False).returncode == 0

    # ------------------------------------------------------------- snapshots
    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def snapshot(self, path: str | Path, message: str, author: str | None = None) -> dict:
        rel = self.rel_path(path)
        abs_path = self.abs_path(rel)
        if not abs_path.exists():
            raise GitAssetError(f"No existe el archivo: {rel}")
        if not abs_path.is_file():
            raise GitAssetError(f"No es un archivo regular: {rel}")
        size = abs_path.stat().st_size
        sha = self._sha256(abs_path)
        env = self._env()
        if author:
            env["GIT_AUTHOR_NAME"] = author
            env["GIT_COMMITTER_NAME"] = author
        add = subprocess.run(self._cmd("add", "-f", "--", rel), cwd=str(self.root), env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if add.returncode != 0:
            raise GitAssetError(add.stderr.decode("utf-8", "replace").strip())
        # ¿Hay algo nuevo frente al último commit?
        diff = subprocess.run(self._cmd("diff", "--cached", "--quiet", "--", rel), cwd=str(self.root),
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if diff.returncode == 0:
            rev = subprocess.run(self._cmd("rev-parse", "HEAD"), cwd=str(self.root), env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            commit = rev.stdout.decode().strip() if rev.returncode == 0 else ""
            return {"rel_path": rel, "commit": commit, "size": size, "sha256": sha,
                    "message": message, "unchanged": True}
        commit_msg = message.strip() or "Snapshot de asset"
        commit = subprocess.run(
            self._cmd("commit", "--no-verify", "-q", "-m", commit_msg, "--", rel),
            cwd=str(self.root), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if commit.returncode != 0:
            raise GitAssetError(commit.stderr.decode("utf-8", "replace").strip())
        rev = subprocess.run(self._cmd("rev-parse", "HEAD"), cwd=str(self.root), env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if rev.returncode != 0:
            raise GitAssetError("No se pudo leer el hash del commit")
        return {"rel_path": rel, "commit": rev.stdout.decode().strip(), "size": size, "sha256": sha,
                "message": commit_msg, "unchanged": False}

    # ------------------------------------------------------------ inspection
    def file_at(self, commit: str, rel_path: str) -> bytes:
        rel = self.rel_path(rel_path)
        proc = self._run("show", f"{commit}:{rel}", binary=True)
        return proc.stdout  # type: ignore[return-value]

    def file_info(self, commit: str, rel_path: str) -> dict:
        rel = self.rel_path(rel_path)
        out = self._run("ls-tree", commit, "--", rel).stdout.strip()
        if not out:
            return {}
        meta, _, _ = out.partition("\t")
        mode, typ, blob = meta.split()
        return {"mode": mode, "type": typ, "blob": blob}

    def commit_exists(self, commit: str) -> bool:
        return self._run("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode == 0

    def log(self, rel_path: str | None = None, limit: int = 50) -> list[dict]:
        fmt = "%H%x1f%an%x1f%aI%x1f%s"
        args = ["log", f"--max-count={limit}", f"--format={fmt}"]
        if rel_path:
            args += ["--", self.rel_path(rel_path)]
        proc = self._run(*args, check=False)
        if proc.returncode != 0:
            return []
        out = []
        for line in proc.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 4:
                out.append({"commit": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]})
        return out

    # -------------------------------------------------------------- restore
    def restore(self, commit: str, rel_path: str, backup_current: bool = True,
                backup_message: str | None = None, backup_cb: Callable[[str], None] | None = None) -> dict:
        rel = self.rel_path(rel_path)
        if not self.commit_exists(commit):
            raise GitAssetError(f"El commit {commit[:10]} no existe en el repositorio local")
        info = self.file_info(commit, rel)
        if not info:
            raise GitAssetError(f"La ruta {rel} no existe en el commit {commit[:10]}")
        abs_path = self.abs_path(rel)
        backup_commit = None
        if backup_current and abs_path.exists() and abs_path.is_file() and info.get("mode") != "120000":
            msg = backup_message or f"Auto: estado previo a restaurar {commit[:10]} ({rel})"
            b = self.snapshot(rel, msg, author="Sistema")
            backup_commit = None if b.get("unchanged") else b.get("commit")
            if backup_cb and backup_commit:
                backup_cb(backup_commit)
        if info.get("mode") == "120000":
            target = self.file_at(commit, rel).decode("utf-8", "replace")
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            if abs_path.is_symlink() or abs_path.exists():
                abs_path.unlink()
            os.symlink(target, abs_path)
        else:
            proc = self._run("show", f"{commit}:{rel}", binary=True)
            data = proc.stdout
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".sys_restore_", dir=str(abs_path.parent))
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)  # type: ignore[arg-type]
                os.replace(tmp, abs_path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        return {"rel_path": rel, "commit": commit, "backup_commit": backup_commit,
                "size": abs_path.stat().st_size if abs_path.exists() else 0}


class AssetVersionService:
    """Fachada que coordina GitAssetFS con el índice SQLite."""

    def __init__(self, store: Store, fs: GitAssetFS):
        self.store = store
        self.fs = fs

    def snapshot(self, path: str | Path, message: str, project_id: str | None = None,
                 asset_id: str | None = None, auto: bool = False, author: str = "Director") -> dict:
        info = self.fs.snapshot(path, message, author=author)
        if not info.get("unchanged"):
            vid = self.store.record_version(
                project_id=project_id, rel_path=info["rel_path"], commit_hash=info["commit"],
                message=info["message"], size=info["size"], sha256=info["sha256"],
                asset_id=asset_id, auto=auto, author=author,
            )
            info["id"] = vid
            self.store.log_activity(project_id, "version", f"Versión creada · {Path(info['rel_path']).name}",
                                    info["message"])
        else:
            rows = self.store.list_versions(info["rel_path"], limit=1)
            info["id"] = rows[0]["id"] if rows else None
        return info

    def versions(self, rel_path: str | None = None, project_id: str | None = None, limit: int = 200) -> list[dict]:
        rows = self.store.list_versions(rel_path=rel_path, project_id=project_id, limit=limit)
        for row in rows:
            row["short"] = row["commit_hash"][:10]
        return rows

    def restore(self, rel_path: str, commit: str, project_id: str | None = None,
                asset_id: str | None = None) -> dict:
        res = self.fs.restore(commit, rel_path, backup_current=True)
        if res.get("backup_commit"):
            # El snapshot de respaldo ya quedó en Git; registrarlo también en SQLite.
            backup_sha = self.fs._sha256(self.fs.abs_path(rel_path))
            # El backup es el contenido anterior, no el restaurado: leer su sha desde git.
            raw = self.fs.file_at(res["backup_commit"], res["rel_path"])
            backup_sha = hashlib.sha256(raw).hexdigest()
            self.store.record_version(
                project_id=project_id, rel_path=res["rel_path"], commit_hash=res["backup_commit"],
                message="Auto: estado previo a restaurar", size=len(raw), sha256=backup_sha,
                asset_id=asset_id, auto=True, author="Sistema",
            )
        # La restauración deja el árbol de trabajo en el contenido histórico. Registramos
        # una entrada de trazabilidad que apunta al commit restaurado.
        self.store.log_activity(project_id, "restore",
                                f"Versión restaurada · {Path(rel_path).name}", f"commit {commit[:10]}")
        return res

    def restore_and_snapshot(self, rel_path: str, commit: str, message: str,
                             project_id: str | None = None, asset_id: str | None = None) -> dict:
        """Restaura y registra una nueva versión de trabajo con el contenido restaurado."""
        res = self.fs.restore(commit, rel_path, backup_current=True)
        if res.get("backup_commit"):
            raw = self.fs.file_at(res["backup_commit"], res["rel_path"])
            self.store.record_version(
                project_id=project_id, rel_path=res["rel_path"], commit_hash=res["backup_commit"],
                message="Auto: estado previo a restaurar", size=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), asset_id=asset_id, auto=True, author="Sistema",
            )
        info = self.fs.snapshot(rel_path, message, author="Director")
        self.store.record_version(
            project_id=project_id, rel_path=info["rel_path"], commit_hash=info["commit"],
            message=message, size=info["size"], sha256=info["sha256"], asset_id=asset_id,
            auto=False, author="Director",
        )
        self.store.log_activity(project_id, "restore",
                                f"Versión restaurada · {Path(rel_path).name}",
                                f"contenido de {commit[:10]} → nuevo commit {info['commit'][:10]}")
        return info
