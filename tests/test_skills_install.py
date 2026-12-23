"""Pruebas del instalador de skills + MCP y de las skills incluidas."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_installer():
    spec = importlib.util.spec_from_file_location("install_opencode", ROOT / "scripts" / "install_opencode.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_skills_have_valid_frontmatter():
    skills_root = ROOT / "skills"
    skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir())
    names = set()
    assert len(skill_dirs) >= 3
    for d in skill_dirs:
        text = (d / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith("---\n"), d
        front = text.split("---", 2)[1]
        meta = {}
        for line in front.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
        assert meta.get("name") == d.name, (d.name, meta.get("name"))
        assert len(meta.get("description", "")) > 40
        names.add(meta["name"])
    assert {"meridiano-system", "meridiano-assets-git", "meridiano-memoria", "iniciar-meridiano-system"} <= names


def test_installer_copies_skills_and_updates_config(tmp_path):
    mod = _load_installer()
    skills_dst = tmp_path / "opencode" / "skills"
    skills_dst.mkdir(parents=True)
    # una skill previa del usuario no debe perderse
    (skills_dst / "otra-skill").mkdir()
    (skills_dst / "otra-skill" / "SKILL.md").write_text("---\nname: otra-skill\n---\n", encoding="utf-8")
    cfg_path = tmp_path / "opencode" / "opencode.json"
    cfg_path.write_text(json.dumps({"model": "x", "mcp": {"servers": {"engram": {"type": "local", "command": ["engram"]}}}}, indent=2), encoding="utf-8")

    installed = mod.install_skills(skills_dst, dry_run=False)
    assert "meridiano-system" in installed
    assert (skills_dst / "meridiano-system" / "SKILL.md").is_file()
    assert (skills_dst / "otra-skill" / "SKILL.md").is_file()  # intacta

    root = tmp_path / "Canal"
    data = tmp_path / "datos"
    entry = mod.update_opencode_config(cfg_path, "/usr/bin/python3", root, data, False, dry_run=False)
    assert entry["type"] == "local" and entry["enabled"] is True and entry["command"][1].endswith("mcp_server.py")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["model"] == "x"  # claves existentes preservadas
    assert "engram" in cfg["mcp"]["servers"]  # otros servidores preservados
    assert cfg["mcp"]["servers"]["meridiano-system"]["environment"]["MERIDIANO_CANAL"] == str(root)
    backups = list(cfg_path.parent.glob("opencode.json.bak-*"))
    assert len(backups) == 1
    # idempotente: segunda ejecución no duplica ni rompe
    mod.update_opencode_config(cfg_path, "/usr/bin/python3", root, data, False, dry_run=False)
    cfg2 = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert set(cfg2["mcp"]["servers"]) == {"engram", "meridiano-system"}
    assert len(list(cfg_path.parent.glob("opencode.json.bak-*"))) == 2


def test_installer_demo_flag_and_dry_run(tmp_path):
    mod = _load_installer()
    cfg = tmp_path / "opencode.json"
    cfg.write_text("{}", encoding="utf-8")
    entry = mod.update_opencode_config(cfg, "/usr/bin/python3", tmp_path / "Canal", tmp_path / "datos", True, dry_run=True)
    assert entry["environment"].get("MERIDIANO_DEMO") == "1"
    assert json.loads(cfg.read_text(encoding="utf-8")) == {}  # dry-run no escribe
    assert not list(tmp_path.glob("*.bak-*"))