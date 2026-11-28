# result.json 输出契约

## 顶层信封（固定）
```json
{
  "case_id": "...",
  "status": "success|partial|failure",
  "status_reason": "...",
  "result": {},
  "evidence": [],
  "sources": [],
  "uncertainty": [],
  "changes": [],
  "notes": [],
  "contract_fields": [],
  "contract_output": {}
}
```

## 契约字段发现
别名（递归深度 ≤6）：
`output_contract / outputContract / output-contract / result_contract / resultContract / expected_output / expectedOutput / output_fields / outputFields / deliverable_contract / required_fields / output_schema / answer_schema`。

从 `properties / fields / required / items / keys / columns / schema` 中抽字段名。每个契约字段必须：
- 在**顶层**存在且非 null；
- 在 `contract_output` 下也存在且非 null；
- 无依据时写 `{"value": null, "state": "not_reported", "field": "...", "note": "..."}`。

未知字段只进 `contract_extras`，不得映射到猜测的语义。

语义匹配顺序（靠前先命中，避免 `provenance` 抢走 `provenance_and_changes`）：
`provenance_and_changes` → `provenance` → `evidence_and_sources` → `evidence` → `sources` → `uncertainty` → `changes` → `answer/result/summary`。
字段类型必须符合契约声明（string/integer/array/object），类型不符会被判“未产出”。

## evidence 条目
```json
{"evidence_id":"p003-l0012","page":3,"bbox":[72,180,540,195],
 "kind":"text","role":"body","quote":"原文逐字短引",
 "locator":"page 3, bbox [72, 180, 540, 195]",
 "ocr":false,"coordinate_precision":"line"}
```

## uncertainty 条目
```json
{"kind":"layout_ambiguous","item":"page 4","detail":"...","resolution":"..."}
```

## changes 条目
```json
{"at":"2026-...Z","action":"parse_pdf","detail":"..."}
```

## 禁写内容
不写测试成绩、自评分数、whiteboard、正式案例答案、伪造运行日志、Token/凭据、个人绝对路径。

## 交付文件（/app/output）
`result.json`、`deck.pptx`、`slide-evidence-map.json`、`speaker-notes.md`、`embedded-figures.json`、`build_report.json`、`render_report.json`、`qa_report.json`、`selfcheck.json`、`deck.pdf`、`previews/slide-NN.png`。
