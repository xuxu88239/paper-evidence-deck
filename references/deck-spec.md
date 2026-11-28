# deck_spec.json 编写规范

## 顶层
```json
{"confirmation": {"outline_confirmed": false, "style_confirmed": false,
                  "confirm_evidence": "待 Agent 复核后填写"},
 "pages": [ { ... } ]}
```
页序即 PPT 页序。`confirmation` 的两个布尔值在脚本基线中恒为 `false`（机器产出不等于已确认）；只有 Agent 实际复核叙事与版式后才改为 `true`，`confirm_evidence` 写 ≥8 字复核依据（Q24）。每页字段：

| 字段 | 含义 | 约束 |
|---|---|---|
| `page` | 页码（从 1） | 连续 |
| `role` | opening/question/method/evidence/synthesis/limitation | 叙事角色 |
| `claim` | 本页唯一可证主张 | action title，≥10 字，非“研究背景/方法/结果”等章节名 |
| `points` | 可见要点 | 每条必须能回指证据 |
| `sources` | `[{evidence_id,page,quote}]` | quote 逐字来自 blocks |
| `layout` | title/bullets/table/figure/two-column | 影响原生对象 |
| `seconds` | 汇报秒数 | 总和与预算一致 |
| `notes` | `{transition,emphasis,backup}` | 讲稿三段式，60–200 字 |
| `visual` | `{figure_id}` 或 `{table_id}` | 优先用论文原图 |

## 叙事纪律
- 先建立“问题 → 方法选择 → 关键证据 → 边界”链；优先依据 Discussion/Conclusion 作者自述贡献与限定。
- 每页只一个主张；标题、要点、数字、单位、图号、讲稿补证都要能回指。
- 区分相关性与因果、样本内验证与外部推广、实验图与示意图；引用他人研究标作者/引文。
- 无法回指的句子删除或标未决；不得凭印象取整。
- 论文有图必须上片；自绘图登记 `source_type=self-made` + ≥8 字理由并标“来源：自绘”。

## 讲稿三段式
- `transition`：如何从上页进入本页。
- `emphasis`：口头解释与为何重要。
- `backup`：被追问时的额外源证据/限制。
不得复制可见要点，不得创造新结论。讲稿进 PPT 原生备注，不进页面文本框。

## 可编辑性
- 原生文本框、原生表格、嵌入图片；禁止整页 PNG 当幻灯片。
- 中文需写 `<a:ea>` 东亚字体（脚本已处理）；改文字用 `run.text`，不要整体覆盖 `text_frame.text` 后丢样式。
- 形状不得越界（13.333×7.5 in，容差 0.03 in）；颜色不用 8 位 alpha。

## 模板
`assets/deck-spec.template.json` 为最小可复制骨架；平台若提供既有模板 PPTX，传给 `build_deck.py --template` 以复用 master/layout。
