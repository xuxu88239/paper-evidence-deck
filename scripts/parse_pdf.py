"""Layout-aware PDF parsing with page-level evidence IDs.

Deterministic, offline, and conservative: uncertain structures are reported,
never silently invented. Requires PyMuPDF; pdfplumber/pypdf/OCR are optional.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    change, clean_extraction, ensure_dir, sha256_file, write_json, write_jsonl,
)

try:
    import pymupdf as fitz  # type: ignore
except Exception:
    try:
        import fitz  # type: ignore
    except Exception:
        fitz = None
try:
    import pdfplumber  # type: ignore
except Exception:
    pdfplumber = None
try:
    import pypdf  # type: ignore
except Exception:
    pypdf = None

# Trailing lookahead accepts punctuation, whitespace AND CJK characters, because
# "\b" never fires between a digit and a Chinese character ("表1显示了..." was missed).
CAPTION_RE = re.compile(
    r"^\s*(figure|fig\.?|table|图|表)\s*(\d+|[ivxlcdm]+)"
    r"(?=[\s.,:;、，（）()\[\]\-]|[^\x00-\x7f]|$)",
    re.I,
)
MATH_CHARS = set("∑∏∫√∂∇≤≥≠≈±×÷∈∉⊂⊃→←↔αβγδεθλμπσφωΓΔΛΠΣΩ\\^_{}")


def page_layout(lines: list[dict], page_w: float, page_h: float) -> dict:
    """Infer column gutters from left edges of narrow lines; conservative fallback."""
    eligible = [l for l in lines if (l["bbox"][2] - l["bbox"][0]) < 0.60 * page_w and len(l["text"]) > 3]
    if len(eligible) < 4:
        return {"columns": 1, "gutters": [], "confidence": "low", "reason": "too_few_narrow_lines"}
    lefts = sorted(l["bbox"][0] for l in eligible)
    clusters: list[list[float]] = []
    for x in lefts:
        if clusters and x - clusters[-1][-1] <= 8.0:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    centers = [sum(c) / len(c) for c in clusters if len(c) >= 3]
    gutters: list[float] = []
    for a, b in zip(centers, centers[1:]):
        if b - a >= 0.18 * page_w:
            gutters.append((a + b) / 2.0)
    left = sum(1 for l in eligible if l["bbox"][2] <= (gutters[0] if gutters else page_w / 2))
    right = sum(1 for l in eligible if l["bbox"][0] >= (gutters[0] if gutters else page_w / 2))
    cross = sum(1 for l in eligible if gutters and l["bbox"][0] < gutters[0] < l["bbox"][2])
    two = len(gutters) == 1 and left >= 3 and right >= 3 and cross <= max(2, int(len(eligible) * 0.18))
    if not two:
        return {"columns": 1, "gutters": [], "confidence": "low",
                "reason": "ambiguous_gutter", "left": left, "right": right, "cross": cross}
    return {"columns": 2, "gutters": [round(gutters[0], 2)],
            "confidence": "high" if cross == 0 else "medium", "left": left, "right": right, "cross": cross}


def is_full_width(line: dict, page_w: float, layout: dict) -> bool:
    x0, _, x1, _ = line["bbox"]
    if (x1 - x0) > 0.62 * page_w:
        return True
    return any(x0 < g < x1 for g in layout.get("gutters", []))


def column_of(line: dict, layout: dict) -> int:
    gutters = layout.get("gutters", [])
    if not gutters:
        return 0
    cx = (line["bbox"][0] + line["bbox"][2]) / 2.0
    return sum(1 for g in gutters if cx >= g)


def order_page(lines: list[dict], page_w: float, layout: dict) -> list[dict]:
    """Band-wise order: full-width blocks split bands; inside a band columns first."""
    if layout.get("columns", 1) == 1:
        return sorted(lines, key=lambda l: (round(l["bbox"][1], 1), round(l["bbox"][0], 1)))
    ordered: list[dict] = []
    band: list[dict] = []

    def flush() -> None:
        if not band:
            return
        ordered.extend(sorted(band, key=lambda l: (column_of(l, layout), round(l["bbox"][1], 1), round(l["bbox"][0], 1))))
        band.clear()

    for line in sorted(lines, key=lambda l: (round(l["bbox"][1], 1), round(l["bbox"][0], 1))):
        if is_full_width(line, page_w, layout):
            flush()
            ordered.append(line)
        else:
            band.append(line)
    flush()
    return ordered


def extract_lines(page: Any, page_no: int, page_w: float, page_h: float) -> tuple[list[dict], int]:
    """Return line records and raw glyph count from the text layer."""
    data = page.get_text("dict")
    lines: list[dict] = []
    total_glyphs = 0
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            if not spans:
                continue
            raw = clean_extraction("".join(s.get("text", "") for s in spans))
            if not raw.strip():
                continue
            base_size = max((s.get("size", 10) for s in spans), default=10)
            markup_parts: list[str] = []
            for s in spans:
                txt = clean_extraction(s.get("text", ""))
                if not txt:
                    continue
                flags = int(s.get("flags", 0))
                size = float(s.get("size", base_size))
                oy = float(s.get("origin", [0, 0])[1])
                if flags & 1:
                    txt = f"<sup>{txt}</sup>"
                elif size < 0.80 * base_size and oy > float(line.get("bbox", [0, 0, 0, 0])[1]) + 0.10 * base_size:
                    txt = f"<sub>{txt}</sub>"
                markup_parts.append(txt)
            bbox = [round(float(v), 2) for v in line.get("bbox", [0, 0, 0, 0])]
            total_glyphs += len(raw)
            lines.append({
                "page": page_no, "bbox": bbox, "text": raw,
                "text_markup": "".join(markup_parts) or raw,
                "size": round(base_size, 2), "font": spans[0].get("font", ""),
                "flags": int(spans[0].get("flags", 0)),
                "coordinate_precision": "line",
                "kind": "text", "role": "body", "ocr": False,
            })
    return lines, total_glyphs


def classify_running(pages: list[dict]) -> None:
    """Header/footer by position plus cross-page repetition of digit-normalised text."""
    n = max(1, len(pages))
    # A 2- or 3-page paper can never reach a fixed threshold of 3; scale with n,
    # but require at least 2 occurrences so a single-page title is not dropped.
    threshold = max(2, math.ceil(n * 0.30))
    counts: Counter[str] = Counter()
    for page in pages:
        for line in page["lines"]:
            y0, y1 = line["bbox"][1], line["bbox"][3]
            if y1 < 0.10 * page["height"] or y0 > 0.90 * page["height"]:
                key = re.sub(r"\d+", "#", line["text"].strip().lower())
                counts[key] += 1
    for page in pages:
        for line in page["lines"]:
            y0, y1 = line["bbox"][1], line["bbox"][3]
            if y1 < 0.10 * page["height"] or y0 > 0.90 * page["height"]:
                key = re.sub(r"\d+", "#", line["text"].strip().lower())
                pure_number = bool(re.fullmatch(r"[\s#\-–—\.]*", key))
                if pure_number or counts[key] >= threshold:
                    line["role"] = "running"


def looks_like_equation(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 220:
        return False
    if any(ch in t for ch in ("∑", "∫", "√", "∂", "∇")):
        return True
    words = re.findall(r"[A-Za-z]+", t)
    if len(words) > 14:
        return False
    math_hits = sum(1 for ch in t if ch in MATH_CHARS)
    return ("=" in t and math_hits >= 2) or math_hits >= 3


def overlap_ratio(a: list[float], b: list[float]) -> float:
    """Intersection divided by the LARGER box (de-duplication heuristic, not standard IoU)."""
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    aa = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    bb = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / max(aa, bb)


def extract_tables(pdf_path: str) -> tuple[list[dict], str]:
    """Prefer pdfplumber cells; fall back to conservative geometric candidates."""
    if pdfplumber is not None:
        tables: list[dict] = []
        try:
            with pdfplumber.open(pdf_path) as doc:
                for pno, page in enumerate(doc.pages, 1):
                    found = []
                    for t in (page.find_tables() or []):
                        rows = t.extract() or []
                        if len(rows) < 2 or max((len(r) for r in rows), default=0) < 2:
                            continue
                        bbox = [round(float(v), 2) for v in (t.bbox or (0, 0, 0, 0))]
                        cells = []
                        for ri, row in enumerate(rows):
                            for ci, val in enumerate(row):
                                cells.append({"row": ri, "col": ci, "text": (val or "").strip()})
                        found.append({
                            "page": pno, "bbox": bbox, "row_count": len(rows),
                            "column_count": max((len(r) for r in rows), default=0),
                            "rows": [[(c or "").strip() for c in r] for r in rows],
                            "cells": cells,
                            "method": "pdfplumber",
                            "merged_cells": "not_evaluated",
                            "cross_page_continuation": "not_evaluated",
                        })
                    found.sort(key=lambda t: (t["bbox"][2] - t["bbox"][0]) * (t["bbox"][3] - t["bbox"][1]), reverse=True)
                    kept = []
                    for t in found:
                        if not any(overlap_ratio(t["bbox"], k["bbox"]) > 0.80 for k in kept):
                            kept.append(t)
                    tables.extend(kept)
            return tables, "pdfplumber"
        except Exception:
            pass
    return [], "unavailable"


def geometric_table_candidates(pages: list[dict]) -> list[dict]:
    out: list[dict] = []

    def emit(run: list[list[dict]], pno: int) -> None:
        """Emit a row/column candidate, also called once at the end of each page."""
        if len(run) >= 2 and len({len(r) for r in run}) == 1:
            x0 = min(l["bbox"][0] for r in run for l in r)
            y0 = min(l["bbox"][1] for r in run for l in r)
            x1 = max(l["bbox"][2] for r in run for l in r)
            y1 = max(l["bbox"][3] for r in run for l in r)
            out.append({
                "page": pno, "bbox": [round(float(v), 2) for v in (x0, y0, x1, y1)],
                "row_count": len(run), "column_count": len(run[0]),
                "rows": [[l["text"] for l in r] for r in run],
                "cells": [{"row": ri, "col": ci, "text": l["text"]}
                          for ri, r in enumerate(run) for ci, l in enumerate(r)],
                "method": "geometric-candidate", "merged_cells": "not_evaluated",
                "cross_page_continuation": "not_evaluated",
            })

    for page in pages:
        body = [l for l in page["lines"] if l["role"] == "body" and not looks_like_equation(l["text"])]
        by_y: list[list[dict]] = []
        for line in sorted(body, key=lambda l: (l["bbox"][1], l["bbox"][0])):
            if by_y and abs(line["bbox"][1] - by_y[-1][0]["bbox"][1]) <= 4.0:
                by_y[-1].append(line)
            else:
                by_y.append([line])
        run: list[list[dict]] = []
        for row in by_y:
            if len(row) >= 2:
                run.append(sorted(row, key=lambda l: l["bbox"][0]))
            else:
                emit(run, page["number"])
                run = []
        emit(run, page["number"])  # a table reaching the page bottom must not be lost
    return out


def run_ocr(command: str, pdf_path: str, page_no: int, out_dir: Path) -> str | None:
    if not command:
        return None
    target = ensure_dir(out_dir / f"ocr-p{page_no:03d}")
    cmd = (command.replace("{input_pdf}", pdf_path)
                  .replace("{page}", str(page_no))
                  .replace("{output_dir}", str(target)))
    try:
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0:
            return None
        texts = [p.read_text(encoding="utf-8", errors="replace") for p in sorted(target.glob("*.txt"))]
        return "\n".join(texts).strip() or None
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--ocr-command", default=os.environ.get("PDF_OCR_COMMAND", ""))
    ap.add_argument("--zoom", type=float, default=3.0)
    args = ap.parse_args()

    work = ensure_dir(args.work)
    fig_dir = ensure_dir(work / "figures")
    prev_dir = ensure_dir(work / "previews")
    changes: list[dict] = []
    uncertainty: list[dict] = []
    status = "success"

    if fitz is None:
        write_json(work / "parse_report.json", {
            "status": "failure", "reason": "PyMuPDF unavailable",
            "uncertainty": [{"kind": "backend_missing", "item": "pymupdf", "detail": "PDF parser requires PyMuPDF"}],
        })
        print(json.dumps({"status": "failure", "reason": "pymupdf_unavailable"}, ensure_ascii=False))
        return 2

    try:
        doc = fitz.open(args.pdf)
    except Exception as exc:
        write_json(work / "parse_report.json", {
            "status": "failure", "reason": "cannot_open_pdf", "error_type": type(exc).__name__,
            "uncertainty": [{"kind": "damaged_or_not_a_pdf", "item": args.pdf, "detail": type(exc).__name__}],
        })
        print(json.dumps({"status": "failure", "reason": "cannot_open_pdf"}, ensure_ascii=False))
        return 2

    if getattr(doc, "needs_pass", False):
        write_json(work / "parse_report.json", {
            "status": "partial", "reason": "encrypted",
            "uncertainty": [{"kind": "encrypted", "item": args.pdf, "detail": "PDF requires a password; content not extracted"}],
        })
        print(json.dumps({"status": "partial", "reason": "encrypted"}, ensure_ascii=False))
        return 1

    pages: list[dict] = []
    glyph_total = 0
    for pno in range(1, len(doc) + 1):
        page = doc[pno - 1]
        pw, ph = float(page.rect.width), float(page.rect.height)
        lines, glyphs = extract_lines(page, pno, pw, ph)
        glyph_total += glyphs
        layout = page_layout(lines, pw, ph)
        if layout["columns"] == 1 and layout.get("reason") == "ambiguous_gutter":
            uncertainty.append({"kind": "layout_ambiguous", "item": f"page {pno}",
                                "detail": "gutter clustering inconclusive; conservative single-column fallback",
                                "resolution": "body order follows geometric top-to-bottom"})
            status = "partial"
        ordered = order_page(lines, pw, layout)
        # stable evidence ids per page in reading order
        for idx, line in enumerate(ordered, 1):
            line["evidence_id"] = f"p{pno:03d}-l{idx:04d}"
        try:
            pix = page.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False)
            pix.save(str(prev_dir / f"page-{pno:03d}.png"))
        except Exception:
            pass
        pages.append({"number": pno, "width": pw, "height": ph, "lines": ordered, "layout": layout})

    classify_running(pages)
    blocks: list[dict] = []
    reading_index = 0
    for page in pages:
        for line in page["lines"]:
            reading_index += 1
            line["reading_index"] = reading_index
            line["locator"] = f"page {line['page']}, bbox {line['bbox']}"
            blocks.append(line)

    # OCR fallback for pages with essentially no text layer
    ocr_pages = []
    for page in pages:
        chars = sum(len(l["text"]) for l in page["lines"])
        if chars < 20:
            ocr_text = run_ocr(args.ocr_command, args.pdf, page["number"], work) if args.ocr_command else None
            if ocr_text:
                bbox = [0, 0, round(page["width"], 2), round(page["height"], 2)]
                ocr_seq = sum(1 for b in blocks if b.get("ocr") and b.get("page") == page["number"]) + 1
                rec = {"page": page["number"], "bbox": bbox, "text": clean_extraction(ocr_text),
                       "text_markup": clean_extraction(ocr_text), "size": 10.0, "font": "ocr",
                       "flags": 0, "coordinate_precision": "region", "kind": "text", "role": "body",
                       "ocr": True,
                       "evidence_id": f"p{page['number']:03d}-o{ocr_seq:02d}",
                       "reading_index": len(blocks) + 1,
                       "locator": f"page {page['number']}, bbox {bbox} (OCR region)"}
                blocks.append(rec)
                ocr_pages.append(page["number"])
            else:
                uncertainty.append({"kind": "no_text_layer", "item": f"page {page['number']}",
                                    "detail": "no usable text layer and no successful OCR",
                                    "resolution": "page excluded from prose flow; not described as parsed"})
                status = "partial"

    with open(work / "document.md", "w", encoding="utf-8") as f:
        f.write("# PDF reading-order extraction\n\n")
        for b in blocks:
            if b.get("role") != "body":
                continue
            anchor = f"<!-- {{#{b['evidence_id']} p{b['page']} bbox={','.join(str(v) for v in b['bbox'])}}} -->"
            text = b.get("text_markup") or b.get("text", "")
            f.write(f"{anchor}\n{text}\n\n")
    write_jsonl(work / "blocks.jsonl", blocks)
    changes.append(change("extract_text", f"Extracted {len(blocks)} line/region blocks from {len(doc)} pages."))

    # Tables
    tables, table_method = extract_tables(args.pdf)
    if table_method != "pdfplumber":
        tables = geometric_table_candidates(pages)
        table_method = "geometric-candidate" if tables else "unavailable"
        if tables:
            uncertainty.append({"kind": "table_structure_unverified", "item": f"{len(tables)} tables",
                                "detail": "pdfplumber unavailable; only geometric row/column candidates",
                                "resolution": "merged cells and cross-page continuation left not_evaluated"})
            status = "partial"
    per_page_table: dict[int, int] = {}
    for t in tables:
        seq = per_page_table.get(t["page"], 0) + 1
        per_page_table[t["page"]] = seq
        t["table_id"] = f"p{int(t['page']):03d}-t{seq:02d}"
        t["evidence_id"] = t["table_id"]
    write_json(work / "tables.json", tables)

    # Equations and figures
    equations: list[dict] = []
    figures: list[dict] = []
    paper_figures: list[dict] = []
    for page in pages:
        pno = page["number"]
        eq_seq = 0
        for line in page["lines"]:
            if line.get("role") != "body":
                continue
            if looks_like_equation(line["text"]):
                eq_seq += 1
                equations.append({
                    "evidence_id": f"p{pno:03d}-e{eq_seq:02d}",
                    "page": pno, "bbox": line["bbox"], "text": line["text"],
                    "text_markup": line["text_markup"],
                    "locator": f"page {pno}, bbox {line['bbox']}",
                    "note": "text-level extraction; semantic interpretation not attempted",
                })
            m = CAPTION_RE.match(line["text"])
            if m:
                paper_figures.append({
                    "kind": "table" if m.group(1).lower().startswith("table") or m.group(1) == "表" else "figure",
                    "page": pno, "caption": line["text"], "bbox": line["bbox"],
                })
    # crop region above each figure caption; IDs are numbered within each page
    per_page_figure: dict[int, int] = {}
    for cap in [c for c in paper_figures if c["kind"] == "figure"]:
        pno = cap["page"]
        idx = per_page_figure.get(pno, 0) + 1
        per_page_figure[pno] = idx
        p = doc[pno - 1]
        x0 = max(0, cap["bbox"][0] - 12)
        x1 = min(p.rect.width, cap["bbox"][2] + 12)
        others = [l["bbox"][3] for l in pages[pno - 1]["lines"]
                  if l["bbox"][3] <= cap["bbox"][1] and l["bbox"][1] > 0.08 * p.rect.height]
        y0 = max(0, max(others) if others else 0.08 * p.rect.height)
        y1 = cap["bbox"][1] - 2
        if y1 - y0 < 20 or x1 - x0 < 20:
            continue
        try:
            clip = fitz.Rect(x0, y0, x1, y1)
            pix = p.get_pixmap(matrix=fitz.Matrix(args.zoom, args.zoom), clip=clip, alpha=False)
            out = fig_dir / f"p{pno:03d}-f{idx:02d}.png"
            pix.save(str(out))
            figures.append({
                "figure_id": f"p{pno:03d}-f{idx:02d}", "page": pno,
                "caption": cap["caption"], "bbox": [round(float(v), 2) for v in (x0, y0, x1, y1)],
                "path": str(out.relative_to(work)).replace("\\", "/"),
                "sha256": sha256_file(out), "source_type": "pdf-crop",
            })
        except Exception:
            uncertainty.append({"kind": "figure_crop_failed", "item": cap["caption"][:60],
                                "detail": "PyMuPDF could not crop this region",
                                "resolution": "figure kept as caption-only record"})
    write_json(work / "equations.json", equations)
    write_json(work / "figures.json", figures)
    write_json(work / "paper-figures.json", paper_figures)

    # Optional pypdf cross-check: compare per-page character volume only.
    # Its reading order is deliberately NOT adopted (column order differs).
    cross_check: dict = {"method": "unavailable", "pages_compared": 0, "disagreements": []}
    if pypdf is not None:
        try:
            reader = pypdf.PdfReader(args.pdf)
            reference: dict[int, int] = {}
            for pno, ref_page in enumerate(reader.pages, 1):
                reference[pno] = len(re.sub(r"\s+", "", ref_page.extract_text() or ""))
            mine: dict[int, int] = {}
            for b in blocks:
                if b.get("ocr"):
                    continue
                mine[b["page"]] = mine.get(b["page"], 0) + len(re.sub(r"\s+", "", b["text"]))
            disagreements = []
            for pno, cnt in reference.items():
                local = mine.get(pno)
                if local and cnt and abs(local - cnt) / max(local, cnt) > 0.15:
                    disagreements.append({"page": pno, "pymupdf_chars": local, "pypdf_chars": cnt})
            cross_check = {"method": "pypdf_char_count", "pages_compared": len(reference),
                           "disagreements": disagreements}
            if disagreements:
                uncertainty.append({
                    "kind": "text_layer_disagreement", "item": "pages " + ", ".join(str(d["page"]) for d in disagreements),
                    "detail": "per-page character counts differ by >15% between PyMuPDF and pypdf",
                    "resolution": "PyMuPDF coordinates remain authoritative; verify these pages against previews",
                })
        except Exception:
            cross_check = {"method": "pypdf_failed", "pages_compared": 0, "disagreements": []}

    # Quality signals
    body_chars = sum(len(b["text"]) for b in blocks if b.get("role") == "body")
    captured = sum(len(b["text"]) for b in blocks)
    # OCR text is not part of the PDF glyph total, so it must not inflate text_capture.
    glyph_blocks = sum(len(b["text"]) for b in blocks if not b.get("ocr"))
    text_capture = round(glyph_blocks / glyph_total, 4) if glyph_total else None
    flow_share = round(body_chars / captured, 4) if captured else None
    if text_capture is not None and text_capture < 0.97:
        uncertainty.append({"kind": "text_capture_low", "item": "document",
                            "detail": f"text_capture={text_capture} below 0.97",
                            "resolution": "partial; check previews and damaged glyphs"})
        status = "partial"
    if flow_share is not None and flow_share < 0.70:
        uncertainty.append({"kind": "flow_share_low", "item": "document",
                            "detail": f"flow_share={flow_share} below 0.70",
                            "resolution": "many blocks classified as running/figure/table; verify against previews"})
        status = "partial"

    changes.append(change("extract_tables", f"{len(tables)} row/column candidates via {table_method}."))
    changes.append(change("extract_figures",
                          f"{len(figures)} cropped figures from {len(paper_figures)} captions."))
    changes.append(change("cross_check",
                          f"{cross_check['method']}; {len(cross_check['disagreements'])} page disagreements."))

    report = {
        "status": status,
        "pdf_pages": len(doc),
        "block_count": len(blocks),
        "ocr_pages": ocr_pages,
        "columns_per_page": {str(p["number"]): p["layout"] for p in pages},
        "tables": {"count": len(tables), "method": table_method},
        "equations": {"count": len(equations), "note": "text-level only"},
        "figures": {"captions": len(paper_figures), "cropped": len(figures)},
        "quality": {"text_capture": text_capture, "flow_share": flow_share},
        "cross_check": cross_check,
        "external_supplement_used": False,
        "tables_merged_cells": "not_evaluated",
        "tables_cross_page_continuation": "not_evaluated",
        "uncertainty": uncertainty,
        "changes": changes,
    }
    write_json(work / "parse_report.json", report)
    print(json.dumps({"status": status, "pages": len(doc), "blocks": len(blocks),
                      "tables": len(tables), "figures": len(figures)}, ensure_ascii=False))
    return 0 if status == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
