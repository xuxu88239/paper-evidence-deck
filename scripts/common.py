"""Shared helpers for the paper-evidence-deck skill.

All functions are deterministic and avoid network access. Never print secrets.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
    "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
}
PLACEHOLDER_PATTERNS = [
    "lorem", "ipsum", "todo", "xxx", "待补充", "此处", "占位", "{{", "}}", "[insert",
]
BANNED_PHRASES = [
    "一句话总结", "值得注意的是", "综上所述", "极大地", "显著提升",
    "具有重要意义", "众所周知",
]
GENERIC_TITLES = {
    "研究背景", "背景", "方法", "结果", "结论", "讨论", "引言", "摘要",
    "introduction", "methods", "results", "discussion", "conclusion", "background",
}


def utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def change(action: str, detail: str) -> dict:
    return {"at": utc_now(), "action": action, "detail": detail}


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: str | Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path: str | Path, obj: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def read_jsonl(path: str | Path) -> list[dict]:
    out: list[dict] = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except FileNotFoundError:
        pass
    return out


def write_jsonl(path: str | Path, rows: Iterable[dict]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return p


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalise_text(text: str) -> str:
    """Normalise punctuation/spacing/ ligatures for quote verification only."""
    text = unicodedata.normalize("NFKC", text or "")
    for k, v in LIGATURES.items():
        text = text.replace(k, v)
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[，,。．\.；;：:！!？\?“”\"'‘’（）()\[\]【】—\-–]", "", text)
    return text


def clean_extraction(text: str) -> str:
    """Expand ligatures at extraction time; keep replacement chars untouched."""
    for k, v in LIGATURES.items():
        text = text.replace(k, v)
    return text


def bbox_valid(bbox: Any) -> bool:
    return (
        isinstance(bbox, (list, tuple))
        and len(bbox) == 4
        and all(isinstance(v, (int, float)) for v in bbox)
        and bbox[2] >= bbox[0]
        and bbox[3] >= bbox[1]
    )


def is_placeholder(text: str) -> bool:
    low = (text or "").lower()
    return any(p.lower() in low for p in PLACEHOLDER_PATTERNS)


def is_generic_title(text: str) -> bool:
    t = re.sub(r"\s+", "", (text or "").lower())
    return len(t) < 10 or t in GENERIC_TITLES


def is_banned_phrase(text: str) -> bool:
    return any(p in (text or "") for p in BANNED_PHRASES)
