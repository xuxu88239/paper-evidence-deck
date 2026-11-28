# result.json 必填骨架

```json
{
  "case_id": "实际输入标识",
  "status": "success|partial|failure",
  "status_reason": "完成依据或部分完成/失败原因",
  "result": {"answer": "按实际 task.md 作答"},
  "evidence": [{
    "evidence_id": "p003-l0012",
    "page": 3,
    "bbox": [72, 180, 540, 195],
    "kind": "text|table|figure|equation",
    "quote": "与声明 ID 和页码绑定的原文短引，不超过 300 字符",
    "locator": "page 3, bbox [72, 180, 540, 195]",
    "ocr": false,
    "coordinate_precision": "line|region|cell"
  }],
  "sources": [{"kind": "pdf", "name": "paper.pdf", "pages": 8, "sha256": "实际文件哈希"}],
  "uncertainty": [{"kind": "...", "item": "...", "detail": "...", "resolution": "..."}],
  "changes": [{"at": "...Z", "action": "...", "detail": "..."}],
  "notes": [],
  "contract_fields": [],
  "contract_unresolved": [],
  "contract_output": {},
  "artifacts": ["parsed/document.md", "parsed/evidence-index.jsonl"]
}
```

所有示例值均为字段说明，不能直接复制为答案。success 要求非空答案和有效证据；未解决字段、引文失败、类型错误或解析 partial 均阻止 success。契约字段保持声明类型，不用类型错误的对象强行填空。不得写自评分、测试成绩、白板、预制正式答案、凭据或伪造日志。
