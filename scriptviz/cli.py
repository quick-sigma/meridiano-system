"""CLI de scriptviz: auditoría determinista de guiones TTS.

Uso:
    python -m scriptviz.cli audit --input GUION.md [--sources FUENTES.md INVESTIGACION.md]
        [--lexicon tts_lexicon.json] [--config config/rules.yaml] --out dist/ep05
        [--fail-on NONE|WARN|CRIT] [--now ISO]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .audit import run_audit
from .config import load_concepts, load_rules, load_tags
from .parser import ParseError, load_script
from .renderer import write_artifacts

EXIT_OK = 0
EXIT_GATE = 1
EXIT_ERROR = 2


def _err(message: str) -> None:
    print(f"scriptviz: error: {message}", file=sys.stderr)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m scriptviz.cli",
        description="scriptviz — auditoría y telemetría determinista de guiones TTS (MERIDIANO).",
    )
    parser.add_argument("--version", action="version", version=f"scriptviz {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("audit", help="Audita un guion y escribe audit_report.json, reporte_auditoria.md y dashboard.html")
    p.add_argument("--input", required=True, help="Guion: beats_es.json o GUION_LITERARIO_ES.md")
    p.add_argument("--sources", nargs="*", default=None,
                   help="FUENTES.md / INVESTIGACION.md (si se omite, se autodetectan junto al guion)")
    p.add_argument("--lexicon", default=None,
                   help="tts_lexicon.json (si se omite, se autodetecta junto al guion)")
    p.add_argument("--config", default=None, help="rules.yaml (se mezcla con los valores por defecto)")
    p.add_argument("--tags", default=None, help="tags.yaml (clasificador narrativo)")
    p.add_argument("--concepts", default=None, help="concepts.json (catálogo de conceptos)")
    p.add_argument("--out", default=None, help="Directorio de salida (por defecto dist/<stem>)")
    p.add_argument("--fail-on", default="NONE", type=str.upper, choices=["NONE", "WARN", "CRIT"],
                   help="Código de salida no-cero si hay hallazgos de al menos esa severidad")
    p.add_argument("--now", default=None, help="Timestamp ISO para generated_at (determinismo en pruebas)")
    return parser


def _load_optional_json(path: Path, what: str):
    if not path.is_file():
        raise FileNotFoundError(f"{what} no encontrado: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{what} inválido ({path}): {exc}") from exc


def _cmd_audit(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    if not input_path.is_file():
        _err(f"no existe el guion de entrada: {input_path}")
        return EXIT_ERROR

    try:
        script = load_script(input_path)
    except ParseError as exc:
        _err(str(exc))
        return EXIT_ERROR

    # Fuentes: explícitas o autodetección hermana.
    if args.sources is None:
        candidates = [input_path.parent / "FUENTES.md", input_path.parent / "INVESTIGACION.md"]
        source_paths = [p for p in candidates if p.is_file()]
    else:
        source_paths = [Path(s) for s in args.sources]
    missing_sources = [str(p) for p in source_paths if not p.is_file()]
    if missing_sources:
        _err("fuentes no encontradas: " + ", ".join(missing_sources))
        return EXIT_ERROR
    sources = [p.read_text(encoding="utf-8") for p in source_paths]

    # Lexicón: explícito o autodetección hermana.
    lexicon = None
    lex_path = Path(args.lexicon) if args.lexicon else None
    if lex_path is None:
        auto = input_path.parent / "tts_lexicon.json"
        if auto.is_file():
            lex_path = auto
    if lex_path is not None:
        try:
            lexicon = _load_optional_json(lex_path, "lexicon")
        except (FileNotFoundError, ValueError) as exc:
            _err(str(exc))
            return EXIT_ERROR

    try:
        rules = load_rules(args.config) if args.config else load_rules()
        tags = load_tags(args.tags) if args.tags else load_tags()
        concepts = load_concepts(args.concepts) if args.concepts else load_concepts()
    except FileNotFoundError as exc:
        _err(f"archivo de configuración no encontrado: {exc.filename or exc}")
        return EXIT_ERROR
    except Exception as exc:  # YAML/JSON inválido
        _err(f"configuración inválida: {exc}")
        return EXIT_ERROR

    report = run_audit(
        script, rules=rules, tags=tags, concepts_cfg=concepts,
        sources=sources if sources else None, lexicon=lexicon, now=args.now,
    )

    out_dir = Path(args.out) if args.out else Path("dist") / input_path.stem
    try:
        files = write_artifacts(report, out_dir)
    except OSError as exc:
        _err(f"no se pudieron escribir los artefactos en {out_dir}: {exc}")
        return EXIT_ERROR

    sc = report["scorecard"]
    c = sc["counts"]
    claims_counts = report["claims"]["counts"]
    print(f"scriptviz audit · {report['metadata'].get('title', '')}"
          + (f" ({report['metadata'].get('episode')})" if report['metadata'].get('episode') else ""))
    print(f"  score: {sc['global']:.1f}/100 ({sc['band']})"
          + (" · techo aplicado" if any(x.get('reduced') for x in sc.get('caps_applied', [])) else ""))
    print(f"  fingerprint: {report['fingerprint']}")
    print(f"  hallazgos: CRIT {c['CRIT']} · WARN {c['WARN']} · INFO {c['INFO']} · "
          f"claims MATCHED {claims_counts.get('MATCHED_CANDIDATE', 0)} / "
          f"UNMATCHED {claims_counts.get('UNMATCHED', 0)} / "
          f"NO_SOURCES {claims_counts.get('NO_SOURCES_PROVIDED', 0)}")
    print("  artefactos:")
    for path in files:
        print(f"    - {path}")

    gate = args.fail_on.upper()
    if gate == "NONE":
        return EXIT_OK
    failed = (c.get("CRIT", 0) > 0) if gate == "CRIT" else ((c.get("CRIT", 0) + c.get("WARN", 0)) > 0)
    if failed:
        print(f"gate --fail-on {gate}: NO superado")
        return EXIT_GATE
    print(f"gate --fail-on {gate}: superado")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "audit":
        return _cmd_audit(args)
    parser.error(f"comando desconocido: {args.command}")
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())