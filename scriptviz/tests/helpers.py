from __future__ import annotations

import json
from pathlib import Path


def make_script(tmp_path: Path, chapters: list[dict], **meta):
    from scriptviz.parser import parse_beats_json

    data = {"title": "Prueba", "episode": "EP99", "wpm_estimate": 125, "chapters": chapters}
    data.update(meta)
    tmp_path.mkdir(parents=True, exist_ok=True)
    p = tmp_path / "beats_es.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return parse_beats_json(p)


def ch(cid: str, *beats: str | tuple, title: str | None = None) -> dict:
    out = []
    for i, b in enumerate(beats, 1):
        if isinstance(b, tuple):
            text, extra = b[0], b[1]
        else:
            text, extra = b, {}
        entry = {"id": extra.pop("id", f"{cid}b{i:02d}"), "text": text}
        entry.update(extra)
        out.append(entry)
    return {"id": cid, "title": title or cid, "beats": out}
