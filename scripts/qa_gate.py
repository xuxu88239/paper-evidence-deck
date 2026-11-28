"""Machine-checkable QA gates for the deck + evidence result."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    bbox_valid, is_banned_phrase, is_generic_title, is_placeholder,
    read_json, read_jsonl, write_json,
)
from evidence import verify_quote  # noqa: E402

FORBIDDEN_NAME = re.compile(r"(token|credential|password|secret|\.env$|__pycache__|\.pyc$)", re.I)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--input", default="")
    args = ap.parse_args()
    work, output = Path(args.work), Path(args.output)
    result = read_json(output / "result.json", {}) or {}
    blocks = read_jsonl(work / "blocks.jsonl")
    spec = read_json(work / "deck_spec.json", {}) or {}
    pages = spec.get("pages") if isinstance(spec, dict) else spec
    pages = pages if isinstance(pages, list) else []
    evmap = read_json(output / "slide-evidence-map.json", []) or []
    build = read_json(output / "build_report.json", {}) or {}
    render = read_json(output / "render_report.json", {}) or {}
    parse = read_json(work / "parse_report.json", {}) or {}
    checks: list[dict] = []

    def add(gid: str, ok: bool, detail: str, level: str = "FAIL") -> None:
        checks.append({"id": gid, "level": "PASS" if ok else level, "detail": detail})

    add("Q01", bool(result), "result.json exists and parses")
    case = read_json(Path(args.input) / "case.json", {}) or {} if args.input else {}
    case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    add("Q02", (not case_id) or result.get("case_id") == case_id,
        f"case_id={result.get('case_id')} expected={case_id}")
    add("Q03", result.get("status") in {"success", "partial", "failure"},
        f"status={result.get('status')}")
    fields = result.get("contract_fields") or []
    missing = [f for f in fields if result.get(f) is None]
    add("Q04", not missing, f"contract fields present: {len(fields) - len(missing)}/{len(fields)}; missing={missing}")
    add("Q05", (result.get("status") == "success") or bool(result.get("uncertainty")),
        "uncertainty recorded when not success", "WARN")

    evidence = result.get("evidence") or []
    ids = [e.get("evidence_id") for e in evidence if isinstance(e, dict)]
    add("Q06", len(ids) == len(set(ids)) and all(ids), f"evidence ids unique and non-empty: {len(ids)}")
    bad_page = [e for e in evidence if not isinstance(e.get("page"), int) or e.get("page", 0) < 1]
    if parse.get("pdf_pages"):
        bad_page += [e for e in evidence if isinstance(e.get("page"), int) and e["page"] > parse["pdf_pages"]]
    add("Q07", not bad_page, f"evidence page numbers valid; bad={len(bad_page)}")
    bad_bbox = [e for e in evidence if e.get("bbox") is not None and not bbox_valid(e["bbox"])]
    add("Q08", not bad_bbox, f"bbox valid; bad={len(bad_bbox)}")
    bad_quote = [e for e in evidence if not str(e.get("quote") or "").strip() or len(str(e.get("quote"))) > 300]
    add("Q09", not bad_quote, f"quotes non-empty and <=300 chars; bad={len(bad_quote)}")
    if blocks:
        unverified = []
        for e in evidence:
            state = verify_quote(str(e.get("quote") or ""), blocks).get("state")
            if state == "unverified":
                unverified.append(e.get("evidence_id"))
        add("Q10", not unverified, f"quotes verifiable against blocks; unverified={unverified}")

    add("Q11", bool(pages) and build.get("slides") == len(pages),
        f"slides={build.get('slides')} spec_pages={len(pages)}")
    add("Q12", len(evmap) == len(pages), f"evidence map rows={len(evmap)} pages={len(pages)}")
    empty_notes = [e.get("slide") for e in evmap if not e.get("notes_chars")]
    add("Q13", not empty_notes, f"slides with empty notes={empty_notes}")
    short_notes = [e.get("slide") for e in evmap if 0 < (e.get("notes_chars") or 0) < 60]
    add("Q14", not short_notes, f"slides with notes under 60 chars={short_notes}", "WARN")
    titles = [e.get("claim") or "" for e in evmap]
    placeholders = [i + 1 for i, t in enumerate(titles) if is_placeholder(t)]
    add("Q15", not placeholders, f"placeholder titles at slides={placeholders}")
    generic = [i + 1 for i, t in enumerate(titles) if is_generic_title(t)]
    add("Q16", not generic, f"generic/short action titles at slides={generic}", "WARN")
    visual = sum(1 for e in evmap if e.get("has_visual"))
    add("Q17", not pages or visual / len(pages) >= 0.5,
        f"visual slides={visual}/{len(pages)} (>=50% expected)", "WARN")
    run = best = 0
    for e in evmap:
        run = 0 if e.get("has_visual") else run + 1
        best = max(best, run)
    add("Q18", best < 3, f"longest run of non-visual slides={best}", "WARN")

    embedded = read_json(output / "embedded-figures.json", []) or []
    spec_pages = spec.get("pages") if isinstance(spec, dict) else (spec if isinstance(spec, list) else [])
    wants_figure = any((p.get("visual") or {}).get("figure_id") or p.get("figure_id") for p in spec_pages if isinstance(p, dict))
    add("Q19", bool(embedded) or not wants_figure, "figure ledger present when figures are used", "WARN")
    add("Q20", render.get("status") == "passed" and bool(render.get("previews")),
        f"render status={render.get('status')} previews={len(render.get('previews') or [])}", "WARN")
    if build.get("pptx_sha256") and render.get("source_pptx_sha256"):
        add("Q21", build["pptx_sha256"] == render["source_pptx_sha256"],
            "previews rendered from the current PPTX hash")

    add("Q22", bool(result.get("changes")), "change records present", "WARN")
    bad_files = [p.name for p in output.rglob("*") if p.is_file() and FORBIDDEN_NAME.search(p.name)]
    add("Q23", not bad_files, f"forbidden/credential-like files in output={bad_files}")

    confirmation = spec.get("confirmation", {}) if isinstance(spec, dict) else {}
    confirmed = (bool(confirmation.get("outline_confirmed")) and
                 bool(confirmation.get("style_confirmed")) and
                 len(str(confirmation.get("confirm_evidence") or "")) >= 8)
    add("Q24", confirmed, "outline/style confirmation with >=8 char evidence note", "WARN")
    banned = [i + 1 for i, p in enumerate(spec_pages) if isinstance(p, dict) and
              (is_banned_phrase(str(p.get("claim") or "")) or
               any(is_banned_phrase(str(x)) for x in (p.get("points") or [])))]
    add("Q25", not banned, f"banned filler phrases at slides={banned}", "WARN")
    seconds = sum(int(p.get("seconds") or 0) for p in spec_pages if isinstance(p, dict))
    add("Q26", seconds <= 600, f"total planned seconds={seconds} (<=600)", "WARN")

    fails = [c for c in checks if c["level"] == "FAIL"]
    report = {"checks": checks,
              "fail": len(fails),
              "warn": sum(1 for c in checks if c["level"] == "WARN"),
              "pass": sum(1 for c in checks if c["level"] == "PASS")}
    write_json(output / "qa_report.json", report)
    print(json.dumps({"pass": report["pass"], "warn": report["warn"], "fail": report["fail"]}, ensure_ascii=False))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
