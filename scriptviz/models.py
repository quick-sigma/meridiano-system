"""Modelos de datos y serialización canónica de scriptviz."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .textnorm import SentenceSpan, count_words, normalize_analysis, word_tokens


def _round_floats(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        rounded = round(value, 4)
        return 0.0 if rounded == 0 else rounded
    if isinstance(value, dict):
        return {str(k): _round_floats(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_round_floats(v) for v in value]
    return value


def canonical_dumps(obj: Any, *, pretty: bool = False) -> str:
    """JSON canónico: claves ordenadas, floats redondeados, sin NaN."""
    clean = _round_floats(obj)
    if pretty:
        return json.dumps(clean, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    return json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Sentence:
    text: str
    start_char: int
    end_char: int

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "start_char": self.start_char, "end_char": self.end_char}


@dataclass
class Beat:
    id: str
    idx: int
    chapter_id: str
    text: str
    start_s: float | None = None
    end_s: float | None = None
    word_count_declared: int | None = None
    declared_function: str | None = None
    tipo_label: str | None = None
    sentences: list[Sentence] = field(default_factory=list)

    @property
    def word_count_actual(self) -> int:
        return count_words(self.text)

    @property
    def normalized_text(self) -> str:
        return normalize_analysis(self.text)

    @property
    def tokens(self) -> list[tuple[str, int, int]]:
        return word_tokens(self.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "idx": self.idx,
            "chapter_id": self.chapter_id,
            "text": self.text,
            "start_s": self.start_s,
            "end_s": self.end_s,
            "word_count_declared": self.word_count_declared,
            "word_count_actual": self.word_count_actual,
            "declared_function": self.declared_function,
            "tipo_label": self.tipo_label,
            "sentences": [s.to_dict() for s in self.sentences],
        }


@dataclass
class Chapter:
    id: str
    title: str
    idx: int
    question: str = ""
    subtitle: str = ""
    mood: str = ""
    start_s: float | None = None
    end_s: float | None = None
    beats: list[Beat] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "idx": self.idx,
            "title": self.title,
            "question": self.question,
            "subtitle": self.subtitle,
            "mood": self.mood,
            "start_s": self.start_s,
            "end_s": self.end_s,
            "beats": [b.to_dict() for b in self.beats],
        }


@dataclass
class Script:
    source_path: str
    source_format: str  # "json" | "markdown"
    source_hash: str
    title: str
    episode: str = ""
    version: str = ""
    language: str = "Spanish"
    subtitle: str = ""
    question: str = ""
    wpm_target: float = 125.0
    pause_between_beats_s: float = 0.45
    pause_between_chapters_s: float = 2.0
    chapters: list[Chapter] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def all_beats(self) -> list[Beat]:
        return [b for c in self.chapters for b in c.beats]

    @property
    def total_words(self) -> int:
        return sum(b.word_count_actual for b in self.all_beats())

    def beat_by_id(self, beat_id: str) -> Beat | None:
        for b in self.all_beats():
            if b.id == beat_id:
                return b
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": {
                "title": self.title,
                "episode": self.episode,
                "version": self.version,
                "language": self.language,
                "subtitle": self.subtitle,
                "question": self.question,
                "wpm_target": self.wpm_target,
                "pause_between_beats_s": self.pause_between_beats_s,
                "pause_between_chapters_s": self.pause_between_chapters_s,
            },
            "source": {
                "path": self.source_path,
                "format": self.source_format,
                "input_hash": self.source_hash,
            },
            "chapters": [c.to_dict() for c in self.chapters],
            "warnings": list(self.warnings),
        }


def sentences_from_spans(spans: list[SentenceSpan]) -> list[Sentence]:
    return [Sentence(s.text, s.start_char, s.end_char) for s in spans]
