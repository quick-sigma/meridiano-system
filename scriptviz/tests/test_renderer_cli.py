from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scriptviz import renderer
from scriptviz.audit import run_audit, run_audit_fingerprint
from scriptviz.cli import main
from scriptviz.config import config_hash, load_rules

from .helpers import ch, make_script

SYSTEM_ROOT = Path(__file__).resolve().parents[2]


def _clean_script(tmp_path):
    return make_script(tmp_path, [ch("cap1", "Hola mundo. Otra frase breve.")])


def _input_path(tmp_path, name="in"):
    s = make_script(tmp_path / name, [ch("cap1", "Hola mundo. Otra frase breve.")])
    return Path(s.source_path)


def test_cli_subprocess_writes_three_artifacts_deterministic(tmp_path):
    script = _input_path(tmp_path)
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    fixed = "2027-01-01T12:00:00-03:00"
    cmd = [sys.executable, "-m", "scriptviz.cli", "audit", "--input", str(script),
           "--fail-on", "NONE", "--now", fixed]
    r1 = subprocess.run(cmd + ["--out", str(out1)], cwd=str(SYSTEM_ROOT), capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    r2 = subprocess.run(cmd + ["--out", str(out2)], cwd=str(SYSTEM_ROOT), capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    names = ["audit_report.json", "reporte_auditoria.md", "dashboard.html"]
    assert sorted(p.name for p in out1.iterdir()) == sorted(names)
    for name in names:
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes(), name
    report = json.loads((out1 / "audit_report.json").read_text(encoding="utf-8"))
    assert report["fingerprint"] == run_audit_fingerprint(report)
    direct = run_audit(__import__("scriptviz.parser", fromlist=["load_script"]).load_script(script), now=fixed)
    assert report["fingerprint"] == direct["fingerprint"]
    assert "fingerprint" in report and len(report["fingerprint"]) == 64
    assert "scriptviz audit" in r1.stdout and "fingerprint" in r1.stdout
    # sin restos temporales
    assert not [p for p in out1.iterdir() if p.name.startswith(".")]


def test_cli_fail_on_thresholds(tmp_path):
    crit_script = Path(make_script(tmp_path / "crit", [ch("cap1", " ".join(f"palabra{i}" for i in range(46)) + ".")]).source_path)
    assert main(["audit", "--input", str(crit_script), "--out", str(tmp_path / "o1"), "--fail-on", "NONE"]) == 0
    assert main(["audit", "--input", str(crit_script), "--out", str(tmp_path / "o2"), "--fail-on", "CRIT"]) == 1
    assert main(["audit", "--input", str(crit_script), "--out", str(tmp_path / "o3"), "--fail-on", "WARN"]) == 1

    warn_script = Path(make_script(tmp_path / "warn", [ch("cap1", " ".join(f"palabra{i}" for i in range(33)) + ". Fin.")]).source_path)
    assert main(["audit", "--input", str(warn_script), "--out", str(tmp_path / "o4"), "--fail-on", "CRIT"]) == 0
    rep = json.loads((tmp_path / "o4" / "audit_report.json").read_text(encoding="utf-8"))
    assert rep["scorecard"]["counts"]["CRIT"] == 0
    assert rep["scorecard"]["counts"]["WARN"] >= 1
    assert main(["audit", "--input", str(warn_script), "--out", str(tmp_path / "o5"), "--fail-on", "WARN"]) == 1

    clean = _input_path(tmp_path, "clean")
    assert main(["audit", "--input", str(clean), "--out", str(tmp_path / "o6"), "--fail-on", "WARN"]) == 0


def test_cli_errors_return_2(tmp_path, capsys):
    missing = tmp_path / "nope.json"
    assert main(["audit", "--input", str(missing), "--out", str(tmp_path / "x")]) == 2
    script = _input_path(tmp_path, "err")
    assert main(["audit", "--input", str(script), "--sources", str(tmp_path / "no_fuentes.md"),
                 "--out", str(tmp_path / "y")]) == 2
    bad_cfg = tmp_path / "rules.yaml"
    bad_cfg.write_text("scoring: [\n", encoding="utf-8")
    assert main(["audit", "--input", str(script), "--config", str(bad_cfg), "--out", str(tmp_path / "z")]) == 2
    assert "error" in capsys.readouterr().err.lower()


def test_cli_sources_lexicon_and_config_flags(tmp_path):
    work = tmp_path / "ep"
    work.mkdir()
    script = make_script(work, [ch("cap1", "En 1948 Shannon publicó 25 bits. Un cohete se desintegró.")]).source_path
    f1 = work / "FUENTES.md"
    f1.write_text("Shannon, 1948: artículo sobre bits.\n", encoding="utf-8")
    f2 = work / "INVESTIGACION.md"
    f2.write_text("Notas sobre cohetes.\n", encoding="utf-8")
    lex = work / "tts_lexicon.json"
    lex.write_text(json.dumps({"shannon": "shanón"}), encoding="utf-8")
    rules_cfg = work / "rules.yaml"
    rules_cfg.write_text("scoring:\n  cap_with_critical: 80\n", encoding="utf-8")
    out = tmp_path / "res"
    code = main(["audit", "--input", str(script), "--sources", str(f1), str(f2),
                 "--lexicon", str(lex), "--config", str(rules_cfg), "--out", str(out),
                 "--now", "2027-01-01T00:00:00-03:00"])
    assert code == 0
    rep = json.loads((out / "audit_report.json").read_text(encoding="utf-8"))
    assert rep["sources"]["provided"] is True and rep["sources"]["n_documents"] == 2
    assert rep["lexicon"]["provided"] is True and rep["lexicon"]["entries"] == 1
    merged = load_rules(rules_cfg)
    assert merged["scoring"]["cap_with_critical"] == 80
    assert rep["config_hash"] == config_hash({"rules": merged, "tags": __import__("scriptviz.config", fromlist=["load_tags"]).load_tags(),
                                              "concepts": __import__("scriptviz.config", fromlist=["load_concepts"]).load_concepts()})
    assert rep["config_hash"] != config_hash({"rules": load_rules(), "tags": __import__("scriptviz.config", fromlist=["load_tags"]).load_tags(),
                                              "concepts": __import__("scriptviz.config", fromlist=["load_concepts"]).load_concepts()})
    assert any(c["source_status"] == "UNMATCHED" for c in rep["claims"]["claims"])


def test_dashboard_is_self_contained_and_paginated(tmp_path):
    script = _clean_script(tmp_path)
    rep = run_audit(script, now="2027-01-01T00:00:00-03:00")
    rep["metadata"]["title"] = '</script><script>alert("x")</script> | título'
    html = renderer.render_dashboard(rep)
    assert "http://" not in html and "https://" not in html
    assert "cdn" not in html.lower()
    assert "</script><script>alert" not in html
    assert "\\u003c/script\\u003e" in html
    assert html.count("<script") == 2
    assert '<div id="view"></div>' in html
    assert "pageSize: 25" in html
    assert "Solo CRIT" in html and "Top UNMATCHED" in html
    assert "id=\"findings-results\"" in html
    # los 3 artefactos del contrato
    files = renderer.write_artifacts(rep, tmp_path / "out")
    assert [p.name for p in files] == ["audit_report.json", "reporte_auditoria.md", "dashboard.html"]
    md = (tmp_path / "out" / "reporte_auditoria.md").read_text(encoding="utf-8")
    assert "Scorecard" in md and "Score global" in md and "\\|" in md or "|" in md
    data = json.loads((tmp_path / "out" / "audit_report.json").read_text(encoding="utf-8"))
    assert data["fingerprint"] == rep["fingerprint"]


def test_write_artifacts_failure_keeps_previous_files(tmp_path, monkeypatch):
    script = _clean_script(tmp_path)
    rep = run_audit(script, now="2027-01-01T00:00:00-03:00")
    out = tmp_path / "out"
    renderer.write_artifacts(rep, out)
    before = {p.name: p.read_bytes() for p in out.iterdir()}

    def boom(_report):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(renderer, "render_dashboard", boom)
    with pytest.raises(RuntimeError):
        renderer.write_artifacts(rep, out)
    after = {p.name: p.read_bytes() for p in out.iterdir()}
    assert after == before
    assert not [p for p in out.iterdir() if p.name.startswith(".")]


def test_markdown_report_contains_sections(tmp_path):
    script = make_script(tmp_path, [ch("cap1", "Te lo contaré más adelante. El objeto brilla. El objeto cae.")])
    rep = run_audit(script, sources="fuente sin relación", now="2027-01-01T00:00:00-03:00")
    md = renderer.render_markdown(rep)
    for section in ("## Entrada", "## Scorecard", "### Desglose de deducciones por dimensión",
                    "## Top 10 hallazgos", "## Hallazgos por regla", "## Capítulos",
                    "## Cola de verificación (claims)", "## Grafo y dispersión"):
        assert section in md, section
    assert "GANCHO_APLAZAMIENTO" in md