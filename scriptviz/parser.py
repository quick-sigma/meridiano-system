"""Carga y normalización de guiones (beats_es.json o GUION_LITERARIO_ES.md).

Determinista y sin red. Produce un Script con offsets exactos por oración y avisos de parseo.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import Beat, Chapter, Script, sentences_from_spans
from .textnorm import collapse_ws, count_words, sha256_text, split_sentences, strip_markdown_inline

WORD_MISMATCH_TOLERANCE = 0.05

_CHAPTER_RE = re.compile(
    r"^##\s+Cap[ií]tulo\s+(\d+)\s*[·\-–—]\s*(.+?)\s*[·\-–—]\s*"
    r"(\d{1,2}:\d{2}(?::\d{2})?)\s*[–\-—]\s*(\d{1,2}:\d{2}(?::\d{2})?)(?:\s*\([^)]*\))?\s*$"
)
_BEAT_RE = re.compile(
    r"^###\s+Beat\s+(\S+)\s*[·\-–—]\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[–\-—]\s*"
    r"(\d{1,2}:\d{2}(?::\d{2})?)\s*·\s*(\d+)\s+palabras?(.*)$"
)
_EPISODE_RE = re.compile(r"\*\*Episodio:\*\*\s*([0-9A-Za-z]+)")
_VERSION_RE = re.compile(r"\*\*Versión:\*\*\s*([^\s·]+)")
_WPM_RE = re.compile(r"a\s+(\d+(?:[.,]\d+)?)\s+palabras/min")
_PAUSE_RE = re.compile(
    r"pausas de\s+([\d.,]+)\s*s entre beats y\s+([\d.,]+)\s*s por capítulo"
)
_MD_META = {
    "subtitle": re.compile(r"^\s*\*\*Subtítulo:\*\*\s*(.+?)\s*$"),
    "question": re.compile(r"^\s*\*\*Pregunta del capítulo:\*\*\s*(.+?)\s*$"),
    "mood": re.compile(r"^\s*\*\*Música / mood:\*\*\s*([^·\n]+)"),
    "words": re.compile(r"\*\*Palabras:\*\*\s*(\d+)"),
}


class ParseError(ValueError):
    """Error estructural del guion (IDs duplicados, campos obligatorios ausentes…)."""


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ParseError(f"Número inválido: {value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ParseError(f"Número inválido: {value!r}") from exc


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError) as exc:
        raise ParseError(f"Entero inválido: {value!r}") from exc


def _hms_to_s(value: str) -> float:
    parts = [p.strip() for p in value.split(":")]
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        raise ParseError(f"Tiempo inválido: {value!r}")
    nums = [int(p) for p in parts]
    if len(nums) == 2:
        return float(nums[0] * 60 + nums[1])
    return float(nums[0] * 3600 + nums[1] * 60 + nums[2])


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError(f"{path}: el archivo no está en UTF-8 ({exc})") from exc


def _add_warning(warnings: list[dict[str, Any]], code: str, message: str, *,
                 chapter_id: str | None = None, beat_id: str | None = None,
                 details: dict[str, Any] | None = None) -> None:
    warnings.append({
        "code": code,
        "severity": "WARN",
        "message": message,
        "chapter_id": chapter_id,
        "beat_id": beat_id,
        "details": details or {},
    })


def _check_structure(script: Script) -> None:
    chapter_ids: list[str] = []
    beat_ids: list[str] = []
    for chapter in script.chapters:
        if not chapter.id or not chapter.id.strip():
            raise ParseError("Capítulo sin id")
        if chapter.id in chapter_ids:
            raise ParseError(f"Id de capítulo duplicado: {chapter.id!r}")
        chapter_ids.append(chapter.id)
        if not chapter.beats:
            _add_warning(script.warnings, "EMPTY_CHAPTER", f"Capítulo sin beats: {chapter.id}",
                         chapter_id=chapter.id)
        for beat in chapter.beats:
            if not beat.id or not beat.id.strip():
                raise ParseError(f"Beat sin id en capítulo {chapter.id!r}")
            if beat.id in beat_ids:
                raise ParseError(f"Id de beat duplicado: {beat.id!r}")
            beat_ids.append(beat.id)
            if not beat.text.strip():
                _add_warning(script.warnings, "EMPTY_BEAT", f"Beat sin texto: {beat.id}",
                             chapter_id=chapter.id, beat_id=beat.id)
                continue
            declared = beat.word_count_declared
            actual = beat.word_count_actual
            if declared is not None:
                if declared <= 0:
                    if actual > 0:
                        _add_warning(
                            script.warnings, "WORD_COUNT_MISMATCH",
                            f"{beat.id}: palabras declaradas={declared}, reales={actual}",
                            chapter_id=chapter.id, beat_id=beat.id,
                            details={"declared": declared, "actual": actual, "pct": None},
                        )
                else:
                    diff = abs(actual - declared) / declared
                    if diff > WORD_MISMATCH_TOLERANCE:
                        _add_warning(
                            script.warnings, "WORD_COUNT_MISMATCH",
                            f"{beat.id}: palabras declaradas={declared}, reales={actual} "
                            f"(discrepancia {diff * 100:.1f} % > 5 %)",
                            chapter_id=chapter.id, beat_id=beat.id,
                            details={"declared": declared, "actual": actual,
                                     "pct": round(diff * 100, 4)},
                        )


def _attach_sentences(script: Script) -> None:
    for beat in script.all_beats():
        beat.sentences = sentences_from_spans(split_sentences(beat.text))


# ------------------------------------------------------------------ JSON
def parse_beats_json(path: Path | str) -> Script:
    path = Path(path)
    raw = _read_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ParseError(f"{path}: JSON inválido ({exc})") from exc
    if not isinstance(data, dict):
        raise ParseError(f"{path}: la raíz debe ser un objeto JSON")
    chapters_raw = data.get("chapters")
    if not isinstance(chapters_raw, list):
        raise ParseError(f"{path}: falta la lista 'chapters'")

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ParseError(f"{path}: falta 'title' o está vacío")
    wpm = _num(data.get("wpm_target", data.get("wpm_estimate", 125.0)))
    if wpm is None:
        wpm = 125.0

    warnings: list[dict[str, Any]] = []
    chapters: list[Chapter] = []
    for ci, ch_raw in enumerate(chapters_raw, 1):
        if not isinstance(ch_raw, dict):
            raise ParseError(f"{path}: capítulo {ci} no es un objeto")
        cid = str(ch_raw.get("id") or "").strip()
        ctitle = str(ch_raw.get("title") or "").strip()
        if not cid or not ctitle:
            raise ParseError(f"{path}: capítulo {ci} sin id o title")
        beats_raw = ch_raw.get("beats")
        if not isinstance(beats_raw, list):
            raise ParseError(f"{path}: capítulo {cid!r} sin lista 'beats'")
        chapter = Chapter(
            id=cid,
            idx=ci,
            title=ctitle,
            question=str(ch_raw.get("question") or ""),
            subtitle=str(ch_raw.get("subtitle") or ""),
            mood=str(ch_raw.get("mood") or ""),
            start_s=_num(ch_raw.get("start_s")),
            end_s=_num(ch_raw.get("end_s")),
        )
        for bi, b_raw in enumerate(beats_raw, 1):
            if not isinstance(b_raw, dict):
                raise ParseError(f"{path}: beat {bi} de {cid} no es un objeto")
            bid = str(b_raw.get("id") or "").strip()
            text = b_raw.get("text")
            if not bid:
                raise ParseError(f"{path}: beat {bi} de {cid} sin id")
            if not isinstance(text, str):
                raise ParseError(f"{path}: beat {bid} sin 'text'")
            beat = Beat(
                id=bid,
                idx=_int_or_none(b_raw.get("idx")) or bi,
                chapter_id=cid,
                text=text.replace("\r\n", "\n").replace("\r", "\n"),
                start_s=_num(b_raw.get("start_s")),
                end_s=_num(b_raw.get("end_s")),
                word_count_declared=_int_or_none(b_raw.get("word_count_declared", b_raw.get("words"))),
                declared_function=(str(b_raw.get("tipo")).strip() if b_raw.get("tipo") else None),
                tipo_label=(str(b_raw.get("tipo_label")).strip() if b_raw.get("tipo_label") else None),
            )
            chapter.beats.append(beat)
        chapters.append(chapter)

    script = Script(
        source_path=str(path),
        source_format="json",
        source_hash=sha256_text(raw),
        title=title.strip(),
        episode=str(data.get("episode") or "").strip(),
        version=str(data.get("version") or "").strip(),
        language=str(data.get("language") or "Spanish"),
        subtitle=str(data.get("subtitle") or ""),
        question=str(data.get("question") or ""),
        wpm_target=float(wpm),
        pause_between_beats_s=float(_num(data.get("pause_between_beats_s")) or 0.45),
        pause_between_chapters_s=float(_num(data.get("pause_between_chapters_s")) or 2.0),
        chapters=chapters,
        warnings=warnings,
    )
    _check_structure(script)
    _attach_sentences(script)
    return script


# ------------------------------------------------------------------ Markdown
def parse_guion_markdown(path: Path | str) -> Script:
    path = Path(path)
    raw = _read_text(path)
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    title = ""
    episode = ""
    version = ""
    subtitle = ""
    question = ""
    wpm = 125.0
    pause_beats = 0.45
    pause_chapters = 2.0
    found_chapter = False
    warnings: list[dict[str, Any]] = []
    chapters: list[Chapter] = []

    current_chapter: Chapter | None = None
    current_beat: Beat | None = None
    beat_lines: list[str] = []

    def flush_beat() -> None:
        nonlocal current_beat, beat_lines
        if current_beat is not None and current_chapter is not None:
            joined = collapse_ws(" ".join(part.strip() for part in beat_lines))
            cleaned = strip_markdown_inline(joined).strip()
            current_beat.text = cleaned
            current_chapter.beats.append(current_beat)
        current_beat = None
        beat_lines = []

    for line in lines:
        stripped = line.strip()
        if not found_chapter:
            if not title and stripped.startswith("# "):
                head = stripped[2:].strip()
                title = head.split(" — ")[0].strip() if " — " in head else head
            if not episode:
                m = _EPISODE_RE.search(stripped)
                if m:
                    episode = m.group(1)
            if not version:
                m = _VERSION_RE.search(stripped)
                if m:
                    version = m.group(1).rstrip(".,;")
            m = _WPM_RE.search(stripped)
            if m:
                wpm = float(m.group(1).replace(",", "."))
            m = _PAUSE_RE.search(stripped)
            if m:
                pause_beats = float(m.group(1).replace(",", "."))
                pause_chapters = float(m.group(2).replace(",", "."))
            m = re.search(r"\*\*Subtítulo:\*\*\s*(.+?)\s*$", stripped)
            if m and not subtitle:
                subtitle = strip_markdown_inline(m.group(1)).strip()

        m_ch = _CHAPTER_RE.match(line)
        if m_ch:
            flush_beat()
            found_chapter = True
            current_chapter = Chapter(
                id=f"cap{int(m_ch.group(1))}",
                idx=int(m_ch.group(1)),
                title=m_ch.group(2).strip(),
                start_s=_hms_to_s(m_ch.group(3)),
                end_s=_hms_to_s(m_ch.group(4)),
            )
            chapters.append(current_chapter)
            continue

        m_bt = _BEAT_RE.match(line)
        if m_bt:
            flush_beat()
            if current_chapter is None:
                raise ParseError(f"{path}: beat {m_bt.group(1)} sin capítulo previo")
            tail = m_bt.group(5) or ""
            parts = [p.strip() for p in tail.split("·") if p.strip()]
            label = parts[0] if parts else None
            current_beat = Beat(
                id=m_bt.group(1).strip(),
                idx=len(current_chapter.beats) + 1,
                chapter_id=current_chapter.id,
                text="",
                start_s=_hms_to_s(m_bt.group(2)),
                end_s=_hms_to_s(m_bt.group(3)),
                word_count_declared=int(m_bt.group(4)),
                declared_function=label,
                tipo_label=tail.strip() or None,
            )
            beat_lines = []
            continue

        if current_beat is not None:
            if line.startswith(">"):
                content = line[1:]
                if content.startswith(" "):
                    content = content[1:]
                beat_lines.append(content)
            elif stripped == "":
                continue
            elif beat_lines:
                flush_beat()
                continue

        if current_chapter is not None and current_beat is None:
            if stripped.startswith("#"):
                continue
            for key, rx in _MD_META.items():
                if key == "words":
                    continue
                m = rx.match(line)
                if m:
                    value = strip_markdown_inline(m.group(1)).strip()
                    if key == "subtitle":
                        current_chapter.subtitle = value
                    elif key == "question":
                        current_chapter.question = value
                    elif key == "mood":
                        current_chapter.mood = value
                    break

    flush_beat()

    if not chapters:
        raise ParseError(
            f"{path}: no se encontró ningún encabezado '## Capítulo N · título · inicio–fin'"
        )
    if not title:
        title = path.stem

    script = Script(
        source_path=str(path),
        source_format="markdown",
        source_hash=sha256_text(raw),
        title=title,
        episode=episode,
        version=version,
        subtitle=subtitle,
        question=question,
        wpm_target=float(wpm),
        pause_between_beats_s=float(pause_beats),
        pause_between_chapters_s=float(pause_chapters),
        chapters=chapters,
        warnings=warnings,
    )
    _check_structure(script)
    _attach_sentences(script)
    return script


def load_script(path: Path | str) -> Script:
    path = Path(path)
    if not path.is_file():
        raise ParseError(f"No existe el archivo de guion: {path}")
    if path.suffix.lower() == ".json":
        return parse_beats_json(path)
    if path.suffix.lower() in (".md", ".markdown"):
        return parse_guion_markdown(path)
    raise ParseError(f"Entrada no soportada (use .json o .md): {path}")


def cross_check(primary: Script, alternative: Script) -> list[dict[str, Any]]:
    """Compara dos representaciones del mismo guion (JSON vs Markdown)."""
    out: list[dict[str, Any]] = []
    p_beats = {b.id: b for b in primary.all_beats()}
    a_beats = {b.id: b for b in alternative.all_beats()}
    only_p = sorted(set(p_beats) - set(a_beats))
    only_a = sorted(set(a_beats) - set(p_beats))
    if only_p:
        out.append({"code": "CROSS_INPUT_BEATS", "severity": "WARN",
                    "message": f"Beats solo en {primary.source_format}: {', '.join(only_p)}",
                    "chapter_id": None, "beat_id": None,
                    "details": {"beats": only_p, "source": primary.source_format}})
    if only_a:
        out.append({"code": "CROSS_INPUT_BEATS", "severity": "WARN",
                    "message": f"Beats solo en {alternative.source_format}: {', '.join(only_a)}",
                    "chapter_id": None, "beat_id": None,
                    "details": {"beats": only_a, "source": alternative.source_format}})
    if primary.total_words != alternative.total_words:
        out.append({
            "code": "CROSS_INPUT_WORD_COUNT", "severity": "WARN",
            "message": f"Conteo total difiere: {primary.source_format}={primary.total_words}, "
                       f"{alternative.source_format}={alternative.total_words}",
            "chapter_id": None, "beat_id": None,
            "details": {"primary": primary.total_words, "alternative": alternative.total_words},
        })
    for bid in sorted(set(p_beats) & set(a_beats)):
        pw = p_beats[bid].word_count_actual
        aw = a_beats[bid].word_count_actual
        if pw != aw:
            limit = max(pw, aw) * WORD_MISMATCH_TOLERANCE
            if abs(pw - aw) > limit:
                out.append({
                    "code": "CROSS_INPUT_WORD_COUNT", "severity": "WARN",
                    "message": f"{bid}: {primary.source_format}={pw} palabras, "
                               f"{alternative.source_format}={aw}",
                    "chapter_id": p_beats[bid].chapter_id, "beat_id": bid,
                    "details": {"primary": pw, "alternative": aw},
                })
    return out


def compare_paths(json_path: Path | str, md_path: Path | str) -> list[dict[str, Any]]:
    """Devuelve los avisos de comparación entre beats_es.json y GUION_LITERARIO_ES.md."""
    a = load_script(json_path)
    b = load_script(md_path)
    return cross_check(a, b)
