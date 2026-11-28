"""Deterministic entry point: discover inputs, parse, build baseline deck, render, QA.

Leaves a contract-complete, honest partial result early so the model can refine
task-specific answers and the deck spec within the Harbor budget.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import change, read_json, read_jsonl, write_json  # noqa: E402
from contract import find_contract, initial_result, ensure_contract_fields  # noqa: E402

PDF_KEYS = ("pdf", "paper", "paper_path", "document", "material", "input_pdf", "reference_pdf")


def run(script: Path, args: list[str]) -> tuple[int, str]:
    cmd = [sys.executable, str(script)] + args
    try:
        # Harbor budget is 900s for the whole case; leave headroom for the model,
        # the second deck rebuild and QA instead of allowing 4 x 420s subprocesses.
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=200)
        return proc.returncode, (proc.stdout or proc.stderr or "").strip()
    except Exception as exc:
        return 2, type(exc).__name__


def find_pdf(input_dir: Path, case: dict) -> Path | None:
    for key in PDF_KEYS:
        value = case.get(key)
        if isinstance(value, str) and value:
            candidate = Path(value)
            if not candidate.is_absolute():
                candidate = input_dir / candidate
            if candidate.exists():
                return candidate
    preferred = input_dir / "reference" / "paper.pdf"
    if preferred.exists():
        return preferred
    for pattern in ("*.pdf", "**/*.pdf"):
        found = sorted(input_dir.glob(pattern))
        if found:
            return found[0]
    return None


def baseline_spec(work: Path) -> dict:
    """Evidence-backed fallback spec; the model should replace/refine it."""
    blocks = [b for b in read_jsonl(work / "blocks.jsonl") if b.get("role") == "body"]
    tables = read_json(work / "tables.json", []) or []
    figures = read_json(work / "figures.json", []) or []
    pages: list[dict] = []
    if blocks:
        first = blocks[0]
        pages.append({
            "page": 1, "role": "opening",
            "claim": f"论文起始原文：{first['text'][:120]}",
            "points": [first["text"][:180]],
            "sources": [{"evidence_id": first["evidence_id"], "page": first["page"],
                         "quote": first["text"][:200]}],
            "layout": "bullets", "seconds": 30,
            "notes": {"transition": "从题目进入原文。",
                      "emphasis": f"原文 p{first['page']} 逐字片段：{first['text'][:100]}",
                      "backup": f"定位 {first['evidence_id']}，bbox {first['bbox']}。"},
        })
    section_words = ("abstract", "introduction", "methods", "results", "discussion",
                     "conclusion", "摘要", "引言", "方法", "结果", "讨论", "结论")
    sections = [b for b in blocks if any(w in b["text"].lower()[:80] for w in section_words)]
    for b in sections[:5]:
        pages.append({
            "page": len(pages) + 1, "role": "evidence",
            "claim": b["text"][:160],
            "points": [b["text"][:180]],
            "sources": [{"evidence_id": b["evidence_id"], "page": b["page"],
                         "quote": b["text"][:200]}],
            "layout": "bullets", "seconds": 40,
            "notes": {"transition": "按原文章节顺序进入。",
                      "emphasis": f"原文 p{b['page']}：{b['text'][:100]}",
                      "backup": f"定位 {b['evidence_id']}，bbox {b['bbox']}。"},
        })
    if tables:
        t = tables[0]
        pages.append({
            "page": len(pages) + 1, "role": "evidence",
            "claim": f"表格行列结构候选：{t.get('row_count')} 行 × {t.get('column_count')} 列（p{t.get('page')}）",
            "points": ["合并单元格与跨页续表：not_evaluated"],
            "sources": [{"evidence_id": t.get("table_id") or t.get("evidence_id"),
                         "page": t.get("page"), "quote": " ".join(t.get("rows", [[""]])[0])[:200]}],
            "layout": "table", "seconds": 45,
            "visual": {"table_id": t.get("table_id") or t.get("evidence_id")},
            "notes": {"transition": "从章节文字进入表格结构。",
                      "emphasis": "表格只作行列结构候选，不声明合并单元格。",
                      "backup": f"定位 {t.get('table_id')}，页 {t.get('page')}。"},
        })
    if figures:
        f = figures[0]
        pages.append({
            "page": len(pages) + 1, "role": "evidence",
            "claim": f"原文图：{f.get('caption', '')[:140]}",
            "points": [f"图号 {f.get('figure_id')}，来源 PDF p{f.get('page')}"],
            "sources": [{"evidence_id": f.get("figure_id"), "page": f.get("page"),
                         "quote": f.get("caption", "")[:200]}],
            "layout": "figure", "seconds": 40,
            "visual": {"figure_id": f.get("figure_id")},
            "notes": {"transition": "从表格进入原文图。",
                      "emphasis": "优先使用论文原图，图像来自 PDF 裁切并记录 sha256。",
                      "backup": f"定位 {f.get('figure_id')}，页 {f.get('page')}。"},
        })
    if not pages:
        pages.append({
            "page": 1, "role": "opening", "claim": "未能从材料提取可核验正文",
            "points": ["材料缺失或无法解析，详见 parse_report.json"],
            "sources": [], "layout": "bullets", "seconds": 15,
            "notes": {"transition": "说明材料状态。", "emphasis": "未报告不是答案。",
                      "backup": "参见 uncertainty。"},
        })
    return {
        "confirmation": {
            # A machine-generated baseline is NOT a human/model confirmation.
            # Q24 stays WARN until the agent actually reviews outline and style.
            "outline_confirmed": False,
            "style_confirmed": False,
            "confirm_evidence": "基线由脚本自动生成，尚未经 Agent 按题目复核，请勿据此声明已确认",
        },
        "pages": pages,
        "generated_by": "sk_entry_baseline",
        "agent_should_refine": True,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-dir", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    skill, inp, work, output = (Path(args.skill_dir), Path(args.input),
                                Path(args.work), Path(args.output))
    work.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    scripts = skill / "scripts"

    case = read_json(inp / "case.json", {}) or {}
    fields, raw_contract = find_contract(case)
    result = initial_result(case, fields)
    result["contract_discovery"] = raw_contract
    (work / "task.md").write_text(
        (inp / "task.md").read_text(encoding="utf-8") if (inp / "task.md").exists() else "",
        encoding="utf-8")
    write_json(output / "result.json", result)

    pdf = find_pdf(inp, case)
    if pdf is None:
        result["status"] = "failure"
        result["status_reason"] = "no PDF found under /input"
        result["uncertainty"].append({"kind": "material_missing", "item": "pdf",
                                      "detail": "no PDF path declared or discovered in /input",
                                      "resolution": "cannot parse"})
        result["changes"].append(change("entry", "Stopped: no PDF input."))
        write_json(output / "result.json", ensure_contract_fields(result, fields))
        print(json.dumps({"status": "failure", "reason": "pdf_missing"}, ensure_ascii=False))
        return 2

    rc, msg = run(scripts / "parse_pdf.py", ["--pdf", str(pdf), "--work", str(work)])
    parse = read_json(work / "parse_report.json", {}) or {}
    result["sources"].append({"kind": "pdf", "name": pdf.name, "pages": parse.get("pdf_pages")})
    result["changes"].append(change("parse_pdf", msg[:240] or f"parse rc={rc}"))
    if rc == 2 or parse.get("status") == "failure":
        result["status"] = "failure"
        result["status_reason"] = f"PDF parsing failed ({parse.get('reason') or 'unknown'})"
        result["uncertainty"].append({"kind": "extraction_failed", "item": pdf.name,
                                      "detail": str(parse.get("reason") or "parser returned failure"),
                                      "resolution": "no content claimed"})
        write_json(output / "result.json", ensure_contract_fields(result, fields))
        print(json.dumps({"status": "failure", "reason": "parse_failed"}, ensure_ascii=False))
        return 2

    for u in parse.get("uncertainty") or []:
        result["uncertainty"].append(u)
    if not (work / "deck_spec.json").exists():
        write_json(work / "deck_spec.json", baseline_spec(work))

    rc_build, msg_build = run(scripts / "build_deck.py", [
        "--spec", str(work / "deck_spec.json"), "--work", str(work), "--output", str(output)])
    result["changes"].append(change("build_deck", msg_build[:240] or f"build rc={rc_build}"))
    if rc_build == 0:
        rc_render, msg_render = run(scripts / "render_preview.py", [
            "--pptx", str(output / "deck.pptx"), "--output", str(output)])
        result["changes"].append(change("render_preview", msg_render[:240] or f"render rc={rc_render}"))
        render = read_json(output / "render_report.json", {}) or {}
        if render.get("status") != "passed":
            result["uncertainty"].append({
                "kind": "preview_not_produced", "item": "deck.pptx",
                "detail": str(render.get("reason") or render.get("detail") or "renderer not available"),
                "resolution": "editable PPTX delivered; real preview unavailable in this runtime",
            })
    else:
        result["uncertainty"].append({"kind": "pptx_build_failed", "item": "deck.pptx",
                                      "detail": msg_build[:300], "resolution": "JSON/MD artifacts retained"})

    # Persist current honest state before QA so gate Q05 sees the recorded uncertainty.
    write_json(output / "result.json", ensure_contract_fields(result, fields))
    run(scripts / "qa_gate.py", ["--work", str(work), "--output", str(output), "--input", str(inp)])
    qa = read_json(output / "qa_report.json", {}) or {}

    blocks = read_jsonl(work / "blocks.jsonl")
    summary = {
        "paper_first_line": (blocks[0].get("text") if blocks else None),
        "body_blocks": sum(1 for b in blocks if b.get("role") == "body"),
        "tables": parse.get("tables", {}).get("count"),
        "figures": parse.get("figures", {}).get("cropped"),
        "equations": parse.get("equations", {}).get("count"),
        "note": "自动解析摘要；具体题目答案须由 Agent 依据证据填写。",
    }
    result["result"] = summary
    # ensure_contract_fields() already filled every contract key with a non-null
    # not_reported object, so a plain "is None" test here would be dead code.
    for k, v in summary.items():
        if k not in fields or v is None:
            continue
        current = result.get(k)
        placeholder = isinstance(current, dict) and current.get("state") == "not_reported"
        if current is None or placeholder:
            result[k] = v
            result["contract_output"][k] = v
    result["status"] = "partial"
    result["status_reason"] = ("auto pipeline finished; task-specific answer, deck spec refinement "
                               "and visual review must be completed by the agent before success")
    result["changes"].append(change("entry", "Baseline pipeline complete; awaiting agent refinement."))
    result = ensure_contract_fields(result, fields)
    write_json(output / "result.json", result)
    print(json.dumps({"status": "partial", "pdf": pdf.name, "blocks": len(blocks),
                      "qa_fail": qa.get("fail"), "qa_warn": qa.get("warn")}, ensure_ascii=False))
    # Exit 0: the pipeline itself succeeded. The honest "partial" state lives in
    # result.json; a non-zero exit would make a harness treat a normal run as a crash.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
