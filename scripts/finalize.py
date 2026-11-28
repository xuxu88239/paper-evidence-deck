"""Finalize an Agent answer, bind evidence, write result, then run final QA."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import change, read_json, read_jsonl, write_json  # noqa: E402
from contract import ensure_contract_fields, validate_contract  # noqa: E402
from evidence import verify_quote  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--answer", required=True, help="UTF-8 JSON answer payload; see assets/answer.template.json")
    ap.add_argument("--input", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    work, output = Path(args.work), Path(args.output)
    try:
        with open(args.answer, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("answer payload root must be an object")
    except Exception as exc:
        print(json.dumps({"status": "failure", "reason": "invalid_answer_json",
                          "detail": f"{type(exc).__name__}: {str(exc)[:500]}"}, ensure_ascii=False))
        return 2
    result = read_json(output / "result.json", {}) or {}
    if not result:
        print(json.dumps({"status": "failure", "reason": "run_sk_entry_first"}, ensure_ascii=False))
        return 2
    fields = result.get("contract_fields") or []
    specs = (result.get("contract_discovery") or {}).get("field_specs") or {}
    if "result" in payload:
        result["result"] = payload["result"]
    if isinstance(payload.get("evidence"), list):
        result["evidence"] = payload["evidence"]
    for key in ("notes", "uncertainty"):
        if isinstance(payload.get(key), list):
            result.setdefault(key, []).extend(payload[key])
    answer_contract = payload.get("contract_output") if isinstance(payload.get("contract_output"), dict) else {}
    result.setdefault("contract_output", {}).update(answer_contract)
    provided = set(answer_contract)
    answer_object = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    for field in fields:
        if field in payload:
            result[field] = payload[field]
            result["contract_output"][field] = payload[field]
            provided.add(field)
        elif field in answer_object:
            result[field] = answer_object[field]
            result["contract_output"][field] = answer_object[field]
            provided.add(field)
        elif field in answer_contract:
            result[field] = answer_contract[field]
    result["contract_unresolved"] = [f for f in result.get("contract_unresolved", fields) if f not in provided]
    result = ensure_contract_fields(result, fields, specs)

    records = read_jsonl(work / "evidence-index.jsonl") or read_jsonl(work / "blocks.jsonl")
    invalid: list[dict] = []
    evidence = result.get("evidence") if isinstance(result.get("evidence"), list) else []
    for item in evidence:
        if not isinstance(item, dict):
            invalid.append({"evidence_id": None, "reason": "evidence_item_not_object"})
            continue
        check = verify_quote(str(item.get("quote") or ""), records,
                             str(item.get("evidence_id") or ""), item.get("page"))
        item["verification"] = check
        if check.get("state") == "unverified":
            invalid.append({"evidence_id": item.get("evidence_id"),
                            "reason": check.get("reason"), "matched": check.get("matched")})
    parse = read_json(work / "parse_report.json", {}) or {}
    type_issues = validate_contract(result)
    reasons: list[str] = []
    if "result" not in payload or not payload.get("result"):
        reasons.append("non-empty result answer missing")
    if not evidence:
        reasons.append("evidence missing")
    if invalid:
        reasons.append("one or more evidence quotes failed source-bound verification")
    if result.get("contract_unresolved"):
        reasons.append("unresolved contract fields: " + ", ".join(result["contract_unresolved"]))
    if type_issues:
        reasons.append("contract type validation failed")
    if parse.get("status") != "success":
        reasons.append(f"parse status is {parse.get('status') or 'missing'}")
    requested = payload.get("status")
    if requested == "failure":
        result["status"] = "failure"
        result["status_reason"] = str(payload.get("status_reason") or "Agent reported task failure")
    elif reasons:
        result["status"] = "partial"
        result["status_reason"] = "; ".join(reasons)
    else:
        result["status"] = "success"
        result["status_reason"] = "task answer and source-bound evidence passed final validation"
    if invalid:
        result["uncertainty"].append({"kind": "evidence_unverified", "item": "result.evidence",
                                      "detail": invalid, "resolution": "status not success; correct or remove unsupported evidence"})
    result["changes"].append(change("finalize", f"Finalized answer payload; evidence failures={len(invalid)}; status={result['status']}."))
    # The delivered object is now final. QA runs afterwards and never mutates it.
    write_json(output / "result.json", result)
    qa_path = output / "qa_report.json"
    if qa_path.exists():
        qa_path.unlink()
    qa_script = Path(__file__).resolve().parent / "qa_gate.py"
    proc = subprocess.run([sys.executable, str(qa_script), "--work", str(work),
                           "--output", str(output), "--input", args.input, "--profile", "parse"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    qa = read_json(qa_path, {}) if proc.returncode in (0, 1) else None
    if not qa:
        print(json.dumps({"status": result["status"], "qa": "failed_to_execute",
                          "stdout": proc.stdout[-1000:], "stderr": proc.stderr[-1000:]}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": result["status"], "qa_fail": qa.get("fail"),
                      "qa_warn": qa.get("warn"), "evidence_invalid": invalid}, ensure_ascii=False))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
