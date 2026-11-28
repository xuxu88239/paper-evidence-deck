# result.json 必填骨架

```json
{
  "case_id": "非空字符串",
  "status": "success|partial|failure",
  "status_reason": "失败或部分完成的原因",
  "result": "题目要求的答案/结构化字段（每个结论带证据）",
  "evidence": [
    {
      "evidence_id": "p003-l0012",
      "page": 3,
      "bbox": [72, 180, 540, 195],
      "kind": "text|table|figure|equation",
      "quote": "原文逐字短引，<=300字符",
      "locator": "page 3, bbox [...]",
      "ocr": false,
      "coordinate_precision": "line|region"
    }
  ],
  "sources": [{"kind": "pdf", "name": "paper.pdf", "pages": 8}],
  "uncertainty": [{"kind": "...", "item": "...", "detail": "...", "resolution": "..."}],
  "changes": [{"at": "...Z", "action": "...", "detail": "..."}],
  "notes": [],
  "contract_fields": [],
  "contract_output": {}
}
```

- `status=success` 时 evidence 不得为空；`failure` 时不得声称完成。
- 契约键必须全部存在且非 null；无依据时值为 `not_reported` 对象。
- 不写自评分、测试成绩、whiteboard、正式案例答案或伪造日志。
