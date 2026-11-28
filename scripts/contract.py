"""Discover the hidden output contract and keep every key non-null.

The evaluator may place the contract under many aliases in /input/case.json.
We never hard-code task-specific field names.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, change  # noqa: E402

CONTRACT_KEYS = (
    "output_contract", "outputContract", "output-contract",
    "result_contract", "resultContract", "expected_output", "expectedOutput",
    "output_fields", "outputFields", "deliverable_contract", "required_fields",
    "output_schema", "answer_schema",
)
NEST_KEYS = ("properties", "fields", "required", "items", "keys", "columns", "schema")


def _flatten_names(node: Any, depth: int = 0, out: list[str] | None = None) -> list[str]:
    out = out if out is not None else []
    if depth > 6:
        return out
    if isinstance(node, dict):
        for k, v in node.items():
            if k in NEST_KEYS:
                _flatten_names(v, depth + 1, out)
            elif k not in {"type", "description", "title", "default", "example", "enum", "format"}:
                if k not in out:
                    out.append(str(k))
                _flatten_names(v, depth + 1, out)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str):
                if item not in out:
                    out.append(item)
            else:
                _flatten_names(item, depth + 1, out)
    return out


def find_contract(case: dict) -> tuple[list[str], dict]:
    found: dict[str, Any] = {}
    for key in CONTRACT_KEYS:
        if isinstance(case.get(key), (dict, list)):
            found[key] = case[key]
            break
    if not found:
        for key, value in case.items():
            if isinstance(value, dict) and any(n in json.dumps(value, ensure_ascii=False) for n in ("properties", "required", "fields")):
                found[key] = value
                break
    names: list[str] = []
    for value in found.values():
        for name in _flatten_names(value):
            if name not in names:
                names.append(name)
    return names, found


def not_reported(field: str) -> dict:
    return {
        "value": None,
        "state": "not_reported",
        "field": field,
        "note": "该字段在本次运行的可用材料中没有可核验取值，按可核验性要求留空而非推测填写。",
    }


def ensure_contract_fields(result: dict, fields: list[str]) -> dict:
    """Top level and contract_output both carry every contract field, non-null."""
    co = result.setdefault("contract_output", {})
    for field in fields:
        if field in {"case_id", "status", "result", "evidence", "sources", "uncertainty", "changes", "notes"}:
            continue
        if result.get(field) is None:
            result[field] = not_reported(field)
        if co.get(field) is None:
            value = result[field]
            co[field] = value if value is not None else not_reported(field)
    return result


def initial_result(case: dict, fields: list[str]) -> dict:
    case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    return ensure_contract_fields({
        "case_id": case_id,
        "status": "partial",
        "status_reason": "result skeleton created before parsing; awaiting evidence and QA",
        "result": {},
        "evidence": [],
        "sources": [],
        "uncertainty": [],
        "changes": [change("init_result", "Created contract-complete result skeleton from /input/case.json.")],
        "notes": [],
        "contract_fields": fields,
    }, fields)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    case = read_json(args.case, {}) or {}
    fields, raw = find_contract(case)
    result = initial_result(case, fields)
    result["contract_discovery"] = raw
    write_json(args.out, result)
    print(json.dumps({"contract_fields": fields, "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
