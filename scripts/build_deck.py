"""Build an editable academic PPTX from a page-level evidence spec.

Native text boxes, tables and pictures only; no full-page screenshots as slides.
Speaker notes go to PowerPoint notes, never into visible slide text.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    ensure_dir, read_json, read_jsonl, sha256_file, write_json, is_placeholder,
)

try:
    from pptx import Presentation  # type: ignore
    from pptx.util import Inches, Pt  # noqa: F401  # type: ignore
    from pptx.enum.text import PP_ALIGN  # noqa: F401  # type: ignore
    from pptx.oxml.ns import qn  # type: ignore
    from pptx.oxml.xmlchemy import OxmlElement  # type: ignore
except Exception:
    Presentation = None  # type: ignore
    qn = None  # type: ignore
    OxmlElement = None  # type: ignore

EA_FONT = "Microsoft YaHei"


def apply_ea_font(slide: Any) -> None:
    """Write <a:ea> for every run, including table cells, so CJK keeps its font."""
    if qn is None:
        return
    frames = []
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            frames.append(shape.text_frame)
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    frames.append(cell.text_frame)
    for tf in frames:
        for para in tf.paragraphs:
            for run in para.runs:
                try:
                    run.font.name = EA_FONT
                    rPr = run._r.get_or_add_rPr()
                    ea = rPr.find(qn("a:ea"))
                    if ea is None:
                        ea = OxmlElement("a:ea")
                        rPr.append(ea)
                    ea.set("typeface", EA_FONT)
                except Exception:
                    pass

SLIDE_W, SLIDE_H = 13.333, 7.5


def pick_layout(prs: Any, spec: dict) -> Any:
    name = spec.get("layout_name")
    if name:
        for layout in prs.slide_layouts:
            if layout.name == name:
                return layout
    return prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]


def set_title(slide: Any, title: str) -> bool:
    if slide.shapes.title is not None:
        shape = slide.shapes.title
        shape.text_frame.text = title
        return True
    box = slide.shapes.add_textbox(Inches(0.7), Inches(0.35), Inches(11.9), Inches(0.9))
    box.text_frame.text = title
    return False


def add_bullets(slide: Any, points: list[str], top: float = 1.45) -> None:
    if not points:
        return
    box = slide.shapes.add_textbox(Inches(0.8), Inches(top), Inches(7.2), Inches(4.9))
    tf = box.text_frame
    tf.word_wrap = True
    for i, p in enumerate(points):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.text = f"• {p}"
        para.level = 0


def add_native_table(slide: Any, table: dict) -> bool:
    rows = table.get("rows") or []
    if not rows or len(rows) > 14 or max(len(r) for r in rows) > 10:
        return False
    nrows, ncols = len(rows), max(len(r) for r in rows)
    shape = slide.shapes.add_table(nrows, ncols, Inches(0.8), Inches(1.5), Inches(11.7), Inches(4.6))
    tbl = shape.table
    for ri, row in enumerate(rows):
        for ci in range(ncols):
            cell = tbl.cell(ri, ci)
            cell.text = str(row[ci]) if ci < len(row) else ""
    return True


def add_figure(slide: Any, work: Path, fig: dict) -> bool:
    path = work / fig.get("path", "")
    if not path.exists():
        return False
    # Reserve right-hand column; keep the image and its caption strictly inside
    # 1.6in..6.4in so they never collide with the citation strip at 6.55in.
    pic = slide.shapes.add_picture(str(path), Inches(8.3), Inches(1.6), width=Inches(4.2))
    max_h = Inches(4.1)
    if pic.height > max_h:
        scale = max_h / pic.height
        pic.height = int(pic.height * scale)
        pic.width = int(pic.width * scale)
    caption = f"来源：原文 p{fig.get('page')} {fig.get('figure_id')} {fig.get('caption', '')}"[:220]
    box = slide.shapes.add_textbox(Inches(8.3), Inches(5.95), Inches(4.2), Inches(0.45))
    box.text_frame.text = caption
    return True


def add_citation(slide: Any, sources: list[dict]) -> None:
    if not sources:
        return
    text = "证据：" + "; ".join(
        f"{s.get('evidence_id')} (p{s.get('page')})" for s in sources
    )
    box = slide.shapes.add_textbox(Inches(0.8), Inches(6.55), Inches(11.7), Inches(0.55))
    box.text_frame.text = text[:300]


def notes_text(notes: dict) -> str:
    parts = []
    for key, label in (("transition", "过渡"), ("emphasis", "强调"), ("backup", "后备证据")):
        value = (notes or {}).get(key)
        if value:
            parts.append(f"[{label}] {value}")
    return "\n\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--template", default="")
    args = ap.parse_args()

    work, output = ensure_dir(args.work), ensure_dir(args.output)
    spec_doc = read_json(args.spec, {}) or {}
    pages = spec_doc.get("pages") if isinstance(spec_doc, dict) else spec_doc
    if not isinstance(pages, list) or not pages:
        write_json(output / "build_report.json", {"status": "failure", "reason": "empty_or_invalid_spec"})
        print(json.dumps({"status": "failure", "reason": "empty_spec"}, ensure_ascii=False))
        return 2
    if Presentation is None:
        write_json(output / "build_report.json", {"status": "failure", "reason": "python-pptx unavailable"})
        print(json.dumps({"status": "failure", "reason": "python_pptx_missing"}, ensure_ascii=False))
        return 2

    read_jsonl(work / "blocks.jsonl")
    tables = read_json(work / "tables.json", []) or []
    figures = read_json(work / "figures.json", []) or []
    table_by_id = {t.get("table_id") or t.get("evidence_id"): t for t in tables}
    fig_by_id = {f.get("figure_id"): f for f in figures}

    try:
        prs = Presentation(args.template) if args.template and Path(args.template).exists() else Presentation()
    except Exception as exc:
        write_json(output / "build_report.json", {"status": "failure", "reason": "template_open_failed",
                                                  "error_type": type(exc).__name__})
        print(json.dumps({"status": "failure", "reason": "template_open_failed"}, ensure_ascii=False))
        return 2
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)

    evidence_map: list[dict] = []
    note_lines: list[str] = ["# Speaker notes", ""]
    embedded: list[dict] = []
    for i, spec in enumerate(pages, 1):
        slide = prs.slides.add_slide(pick_layout(prs, spec))
        title = str(spec.get("claim") or spec.get("title") or "")
        set_title(slide, title)
        has_visual = False
        visual = spec.get("visual") or {}
        tid = visual.get("table_id") or spec.get("table_id")
        if not (tid and tid in table_by_id):
            add_bullets(slide, [str(p) for p in (spec.get("points") or [])])
        if tid and tid in table_by_id:
            has_visual = add_native_table(slide, table_by_id[tid]) or has_visual
        fid = visual.get("figure_id") or spec.get("figure_id")
        if fid and fid in fig_by_id:
            fig = fig_by_id[fid]
            has_visual = add_figure(slide, work, fig) or has_visual
            embedded.append({"figure_id": fid, "sha256": fig.get("sha256"), "page": fig.get("page")})
        sources = spec.get("sources") or []
        add_citation(slide, sources)
        apply_ea_font(slide)
        nt = notes_text(spec.get("notes") or {})
        if nt:
            try:
                slide.notes_slide.notes_text_frame.text = nt
            except Exception:
                pass
        note_lines += [f"## Slide {i}", title, "", nt or "(no notes)", ""]
        evidence_map.append({
            "slide": i, "role": spec.get("role"), "claim": title,
            "evidence": sources, "has_visual": has_visual,
            "seconds": spec.get("seconds"),
            "notes_chars": len(nt),
        })

    pptx_path = output / "deck.pptx"
    prs.save(str(pptx_path))
    write_json(output / "slide-evidence-map.json", evidence_map)
    (output / "speaker-notes.md").write_text("\n".join(note_lines), encoding="utf-8")
    write_json(output / "embedded-figures.json", embedded)
    write_json(output / "build_report.json", {
        "status": "success", "slides": len(pages), "pptx_sha256": sha256_file(pptx_path),
        "visual_slides": sum(1 for e in evidence_map if e["has_visual"]),
        "template_used": bool(args.template and Path(args.template).exists()),
        "placeholder_titles": [e["slide"] for e in evidence_map if is_placeholder(e["claim"] or "")],
    })
    print(json.dumps({"status": "success", "slides": len(pages), "out": str(pptx_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
