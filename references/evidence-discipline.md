# 证据纪律（必须逐条执行）

## 证据三要素
1. `evidence_id`：稳定 ID，编号在页内独立递增。正文行 `p003-l0012`，表 `p003-t01`，图 `p003-f01`，公式 `p003-e01`，OCR 区域 `p003-o01`（标 `"ocr": true`、`coordinate_precision=region`）。每条记录都必须含 `page`、`bbox`、`locator`、`reading_index`。
2. `quote`：**原文逐字片段**，≤300 字符，连续出现；不得拼接两处原文、不得修正错别字/标点、不得把表格数字单独抽出来当短引。
3. `source_id` + `locator`：`source_id` 为 PDF 文件名；`locator` 为 `page N, bbox x0,y0,x1,y1`。

## 回查三态
- `verbatim`：引文是源文本子串。
- `normalised`：忽略标点/空白/连字后相等；跨页页眉插入句中断时，要求引文两端按顺序出现。
- `unverified`：材料里没有；必须删除或改正，不得保留。

## 确定性四态
`reported` / `inferred`（写明推理）/ `not_reported` / `conflict`。

三种“没有”互不等同：
- **未报告**：原文没提 → 值留空，`not_reported`。
- **无法判断**：加密、无文字层、OCR 失败、栏界歧义 → `partial` + uncertainty，不填值。
- **材料冲突**：两处不一致 → `conflict`，列出两处定位，不自行择一。

数值、单位、图表号与原文一致，不换算、不四舍五入；表格取值给到单元格级定位。

## 来源边界
只读 `/input` 中平台提供的材料。`external_supplement_used: false`。不联网、不用模型记忆补全论文内容。不依据错误标签补造数据。

## uncertainty 记录格式
`{"kind": "...", "item": "...", "detail": "...", "resolution": "..."}`。缺口状态不携带值，必要时 `human_confirm: true`。

常见 `kind`：
`encrypted` / `no_text_layer` / `not_a_pdf` / `damaged` / `backend_missing` / `layout_ambiguous` / `table_structure_unverified` / `figure_crop_failed` / `text_capture_low` / `flow_share_low` / `preview_not_produced` / `contract_field_unverifiable`。
