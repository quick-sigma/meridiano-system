"""Utilidades de texto deterministas: normalización, oraciones y Markdown inline."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import NamedTuple


class SentenceSpan(NamedTuple):
    text: str
    start_char: int
    end_char: int


WORD_RE = re.compile(r"\d+(?:[.,]\d+)+|[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?:[’'\-][0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*")

# Abreviaturas frecuentes en español (sin acentos, minúsculas). Un punto tras ellas no cierra oración.
ABBREVIATIONS = {
    "sr", "sra", "srta", "dr", "dra", "prof", "profa", "lic", "ing", "arq", "ud", "uds",
    "vd", "vds", "etc", "ej", "p", "ej", "vs", "vid", "cf", "aprox", "num", "núm", "nro",
    "art", "arts", "cap", "caps", "pag", "pág", "pags", "págs", "vol", "vols", "ed", "eds",
    "trad", "sig", "sigs", "fig", "figs", "tab", "min", "max", "tel", "av", "avda", "st",
    "mr", "mrs", "ms", "ee", "uu", "aa", "ss", "cc", "dd", "pp", "rr", "a", "c", "d",
    "s", "v", "n", "b", "g", "m", "l", "t", "qq", "ss", "ff",
}

_SENT_END = ".!?…"
_CLOSERS = "»”\"')]}"
_WS_RE = re.compile(r"\s+")
_MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def normalize_analysis(text: str) -> str:
    """Normaliza para índices: minúsculas, sin acentos, espacios colapsados."""
    return _WS_RE.sub(" ", strip_accents(text).lower()).strip()


def collapse_ws(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def word_tokens(text: str) -> list[tuple[str, int, int]]:
    """Tokens de palabra con offsets exactos sobre el texto original."""
    return [(m.group(0), m.start(), m.end()) for m in WORD_RE.finditer(text)]


def count_words(text: str) -> int:
    return sum(1 for _ in WORD_RE.finditer(text))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_abbreviation(text: str, start: int, dot_index: int) -> bool:
    segment = text[start:dot_index]
    m = re.search(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)$", segment)
    if not m:
        return False
    word = m.group(1)
    lw = strip_accents(word).lower()
    if lw in ABBREVIATIONS:
        return True
    # Inicial suelta: «J.», «K.», «a. C.», «s. XIX» (una sola letra seguida de punto).
    if len(word) == 1 and word.isalpha():
        return True
    return False


def split_sentences(text: str) -> list[SentenceSpan]:
    """Segmenta oraciones con offsets exactos.

    Sensible a abreviaturas, iniciales y números decimales/miles (3.5, 1.000).
    No modifica el texto: los offsets apuntan al original.
    """
    spans: list[SentenceSpan] = []
    n = len(text)
    start = 0
    i = 0

    def _emit(end: int) -> None:
        seg = text[start:end]
        if not seg.strip():
            return
        s0 = start + (len(seg) - len(seg.lstrip()))
        e0 = end
        while e0 > s0 and text[e0 - 1].isspace():
            e0 -= 1
        if e0 > s0:
            spans.append(SentenceSpan(text[s0:e0], s0, e0))

    while i < n:
        ch = text[i]
        if ch not in _SENT_END:
            i += 1
            continue
        j = i
        while j < n and text[j] in _SENT_END:
            j += 1
        k = j
        while k < n and text[k] in _CLOSERS:
            k += 1
        is_boundary = True
        if ch == "." and j == i + 1:
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < n else ""
            if prev.isdigit() and nxt.isdigit():
                is_boundary = False
            elif _is_abbreviation(text, start, i):
                is_boundary = False
        if is_boundary:
            _emit(k)
            start = k
        i = k
    _emit(n)
    return spans


def strip_markdown_inline(text: str) -> str:
    """Quita marcas Markdown inline conservando el texto legible."""
    text = _MD_LINK_RE.sub(r"\1", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"\1", text)
    text = text.replace("`", "")
    return text
