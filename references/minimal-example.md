# 最小示例（示意，不是正式案例结果）

## 输入示意
`/input/case.json`：
```json
{
  "case_id": "demo-001",
  "task": "总结本文方法并给出页码证据",
  "output_contract": {
    "properties": {
      "answer": {"type": "string"},
      "page": {"type": "integer"}
    }
  }
}
```
`/input/reference/paper.pdf`：任意含文字层的两页 PDF。

## 调用
```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output
python "$SKILL_DIR/scripts/sk_entry.py" --skill-dir "$SKILL_DIR" \
  --input /input --work /app/work --output /app/output
# 模型读取 /app/work/document.md 与 blocks.jsonl，作答并改写 /app/work/deck_spec.json
python "$SKILL_DIR/scripts/build_deck.py" --spec /app/work/deck_spec.json \
  --work /app/work --output /app/output
python "$SKILL_DIR/scripts/render_preview.py" --pptx /app/output/deck.pptx --output /app/output
python "$SKILL_DIR/scripts/qa_gate.py" --work /app/work --output /app/output --input /input
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output --skill-dir "$SKILL_DIR"
```

## 输出示意（字段形态，不代表真实论文）
```json
{
  "case_id": "demo-001",
  "status": "success",
  "answer": "示例答案文本（必须由实际 PDF 证据支持）",
  "page": 3,
  "contract_output": {"answer": "...", "page": 3},
  "result": {"answer": "...", "page": 3},
  "evidence": [{
    "evidence_id": "p003-l0012", "page": 3, "bbox": [72, 180, 540, 195],
    "quote": "示例原文短引（必须在 PDF 中逐字存在）",
    "locator": "page 3, bbox [72, 180, 540, 195]"
  }],
  "uncertainty": [],
  "changes": [{"at": "...Z", "action": "parse_pdf", "detail": "..."}]
}
```
PPTX 为可编辑原生对象；`previews/slide-01.png` 必须来自该 PPTX 的真实渲染。若渲染器不可用，预览为空并在 `render_report.json` 说明原因。
