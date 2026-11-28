"""Evidence helpers: stable references, verbatim quote checks, locating."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import normalise_text, read_jsonl  # noqa: E402


def _ordered(blocks: list[dict]) -> list[dict]:
    return sorted(blocks, key=lambda b: (b.get("page", 0), b.get("reading_index", 0)))


def verify_quote(quote: str, blocks: list[dict]) -> dict:
    """Return verbatim | normalised | unverified with the best matching block."""
    if not quote or not str(quote).strip():
        return {"state": "unverified", "reason": "empty_quote"}
    q = str(quote).strip()
    qn = normalise_text(q)
    for b in _ordered(blocks):
        text = b.get("text") or ""
        if q in text:
            return {"state": "verbatim", "evidence_id": b.get("evidence_id"), "page": b.get("page")}
    for b in _ordered(blocks):
        text = b.get("text") or ""
        if qn and qn in normalise_text(text):
            return {"state": "normalised", "evidence_id": b.get("evidence_id"), "page": b.get("page"),
                    "note": "matches after punctuation/space/ligature normalisation"}
    # Cross-page running heads can split a sentence; require both ends in order.
    mid = max(1, len(q) // 2)
    head, tail = q[:mid], q[mid:]
    hn, tn = normalise_text(head), normalise_text(tail)
    seq = _ordered(blocks)
    hit_head = next((i for i, b in enumerate(seq) if hn and hn in normalise_text(b.get("text") or "")), None)
    hit_tail = next((i for i, b in enumerate(seq) if tn and tn in normalise_text(b.get("text") or "")), None)
    if hit_head is not None and hit_tail is not None and hit_head < hit_tail:
        return {"state": "normalised", "evidence_id": seq[hit_tail].get("evidence_id"),
                "page": seq[hit_tail].get("page"),
                "note": "both ends found in order; possible page-boundary running head"}
    return {"state": "unverified", "reason": "quote_not_in_material"}


def locate(quote: str, blocks: list[dict], window: int = 90) -> dict:
    q = str(quote or "").strip()
    qn = normalise_text(q)
    for b in _ordered(blocks):
        text = b.get("text") or ""
        idx = text.find(q)
        if idx < 0 and qn:
            idx = normalise_text(text).find(qn)
        if idx >= 0:
            return {
                "found": True, "page": b.get("page"), "block_id": b.get("evidence_id"),
                "bbox": b.get("bbox"), "char": idx,
                "snippet": text[max(0, idx): idx + max(len(q), window)],
            }
    return {"found": False, "reason": "quote_not_in_material"}


def make_evidence(block: dict, quote: str | None = None, kind: str | None = None) -> dict:
    text = block.get("text") or ""
    quote = (quote or text).strip()
    if len(quote) > 300:
        quote = quote[:300]
    page = block.get("page")
    bbox = block.get("bbox")
    return {
        "evidence_id": block.get("evidence_id") or block.get("id"),
        "page": page,
        "bbox": bbox,
        "kind": kind or block.get("kind", "text"),
        "role": block.get("role", "body"),
        "quote": quote,
        "locator": f"page {page}, bbox {bbox}",
        "ocr": bool(block.get("ocr", False)),
        "coordinate_precision": block.get("coordinate_precision", "line"),
    }


def evidence_from_ids(ids: list[str], blocks: list[dict], quotes: dict[str, str] | None = None) -> list[dict]:
    by_id = {b.get("evidence_id") or b.get("id"): b for b in blocks}
    out = []
    for eid in ids or []:
        b = by_id.get(eid)
        if b:
            out.append(make_evidence(b, (quotes or {}).get(eid)))
    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", required=True)
    ap.add_argument("--quote")
    ap.add_argument("--mode", choices=["verify", "locate"], default="verify")
    args = ap.parse_args()
    blocks = read_jsonl(args.blocks)
    res = verify_quote(args.quote or "", blocks) if args.mode == "verify" else locate(args.quote or "", blocks)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
