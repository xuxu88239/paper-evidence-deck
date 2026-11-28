---
name: paper-evidence-deck
description: 科研 PDF 的版式感知解析、证据检索与可核验作答。用于读取科研论文并完成文字提取、翻译、问答、字段提取、表格/公式/图注结构化或材料核验，尤其适用于双栏/多栏、跨栏标题、页眉页脚、扫描页和必须回指页码与区块的任务。不用于脱离原文的论文写作、一般审稿或不需要读取文档的问答；PPT 仅在任务明确要求时生成。
---

# Paper Evidence Deck：解析优先，证据可回查

## 0. 目标与硬边界

先读取真实输入，再完成题目要求的解析、翻译、问答、提取或知识结构化。解析底座逐字保留行文本和坐标；章节、段落、表格、公式及图形关联是单独标注的结构候选，不冒充人工确认真值。

禁止：根据文件名或领域标签猜论文内容；用模型记忆或联网结果补原文；把未报告、无法判断和材料冲突混为一谈；生成预制正式案例答案；伪造预览、日志、分数或运行状态。图表与公式只做结构识别，不解释其科学含义。

## 1. 确定性入口：先留下可用的部分结果

平台通常把本 Skill 安装到 `/skills/weekly-skill`。以当前 `SKILL.md` 的真实父目录为 `SKILL_DIR`，所有脚本用绝对路径调用。

```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output
python "$SKILL_DIR/scripts/sk_entry.py" \
  --skill-dir "$SKILL_DIR" --input /input \
  --work /app/work --output /app/output
```

入口先解析 `/input/case.json` 的 `case_id` 与 `output_contract`，写出诚实的 `partial` 骨架，再读取 `task.md` 和实际 PDF。默认只做解析与结构化，**不构建 PPT、不覆盖后续任务答案**。解析子进程上限 320 秒，OCR 总上限 180 秒，给 Agent 作答留出预算。

若输入缺失或解析失败，保留 `/app/output/result.json`，读 `status_reason` 和 `uncertainty`，不要猜内容。材料缺失、无法判断、运行失败分别记录。

## 2. 读取解析产物，而非凭印象作答

`/app/work` 中：

| 文件 | 用途与权威级别 |
|---|---|
| `task.md` | 实际任务边界 |
| `blocks.jsonl` | **逐字行/区域的权威记录**：`evidence_id`、页码、bbox、角色、栏号、阅读序号 |
| `evidence-index.jsonl` | 行、表格、公式、图注的统一检索与引文校验索引 |
| `document.md` | 带行证据锚点的原版式阅读顺序文本 |
| `structured.md` | 段落阅读视图；仅为展示，逐字依据仍是行记录 |
| `paragraphs.json` | 段落候选、组成行 ID、页码与 bbox；跨行拼接不是逐字原文 |
| `sections.json` | 标题层级、章节行范围、前置作者/单位候选；启发式且未确认 |
| `tables.json`、`tables.md` | 行列与逐格文本/bbox；几何结果标 `candidate_unverified` |
| `equations.json` | 字符级公式候选、上下标标记与编号来源行；不做 LaTeX 结构还原 |
| `paper-figures.json` | 全部已识别图表题注起始行，不受裁图成功与否影响 |
| `figures.json` | 图形边界支持的裁图或 caption-only 记录、哈希与失败原因 |
| `previews/page-*.png` | 页面渲染，供版式与异常核查 |
| `parse_report.json` | 页数、栏数、质量信号、OCR、交叉校验、不确定性与变更记录 |

同一产物复制到 `/app/output/parsed/` 供最终复核。先读任务与报告，再按章节和关键词检索，避免反复读入全文：

```bash
# 无查询词：返回记录数与章节清单
python "$SKILL_DIR/scripts/search_evidence.py" --work /app/work

# 多个 --query 为 AND；可用 --regex、--page、--kind、--context、--limit
python "$SKILL_DIR/scripts/search_evidence.py" --work /app/work \
  --query "关键词" --query "另一关键词" --context 2 --limit 12
```

## 3. 版式与结构纪律

1. 栏缝由文本占用区间和低占用间隙推断，支持有充分证据的 1–3 栏；不使用固定页面中线。相互竞争的栏界回退单栏并标 `layout_ambiguous`。
2. 全宽块切分阅读带；带内先栏后 `(y, x)`。页眉页脚保留在索引中，但以 `role=running` 排除正文流。
3. 标题、作者/单位、章节、脚注和参考文献角色是保守候选。不要把 `front_matter_candidate` 当成已确认作者名单。
4. 表格优先使用 pdfplumber 单元格；几何回退限同一栏且多行 x 对齐。合并单元格和跨页续表保持 `not_evaluated`，不得擅自拼接。
5. 公式保留希腊字母、符号及 `<sup>/<sub>` 标记；`latex_structural_recovery=not_performed`。
6. 只有图像/矢量边界与题注栏位置相符才裁图；否则 caption-only，禁止按题注宽度裁出误导性长条。
7. OCR 页在最终页序中排序；成功 OCR 标 `ocr:true`、区域级坐标和未核验转录。原生小碎片保留为 `ocr_superseded`，不与整页 OCR 重复入流。

## 4. 证据化作答

逐条阅读任务要求，答案用任务要求的语言与结构。每个关键事实、数值、表格值、翻译源句和核验结论至少绑定一条证据。

- `reported`：原文直接报告；`inferred`：写明推理链及所依据的多条证据；`not_reported`：阅读范围内未报告；`conflict`：材料内部冲突并列出双方定位。
- 无法判断时说明是扫描、损坏、加密、缺页还是证据不足，不给确定答案。
- 数值、单位、上下标、正负号、小数点和范围短线保持原样；不擅自取整或换算。
- `quote` 是证据索引中与所声明 `evidence_id`、页码绑定的逐字短引，最长 300 字符。跨行引文只能来自连续正文流；只允许 NFC、连字展开和空白差异。无关两段的头尾拼接不算证据。
- 参考页级预览核查栏序、表格归属、公式符号和 OCR；无法复核时保留不确定性。

可单独检查引文：

```bash
python "$SKILL_DIR/scripts/evidence.py" \
  --blocks /app/work/evidence-index.jsonl --mode verify \
  --evidence-id p003-l0012 --page 3 --quote "原文逐字短引"
```

## 5. 契约字段与最终化

契约只从实际 `case.json` 的已知别名中读取；JSON Schema 以 `properties` 为准，描述符列表读取 `name/key/field/id`。不得把 `$schema`、`required`、`additionalProperties` 或嵌套属性名变成额外顶层答案字段。

每个契约字段同时存在于顶层和 `contract_output`，并保持声明类型。缺失值用类型相容的空值，并列入 `contract_unresolved`； unresolved 字段阻止 `success`。不要为追求非 null 而编造数值。

复制 `assets/answer.template.json` 为 `/app/work/answer.json` 并填写：

- `result`：完整任务答案，不使用自动解析摘要代替；
- `contract_output`：所有声明字段；同名键也可放在 `result` 中由最终化脚本同步；
- `evidence`：上述可回查证据；
- `uncertainty`、`notes`：新增边界与人工接管位置。

然后运行：

```bash
python "$SKILL_DIR/scripts/finalize.py" \
  --answer /app/work/answer.json --input /input \
  --work /app/work --output /app/output
python "$SKILL_DIR/scripts/selfcheck.py" \
  --work /app/work --output /app/output --skill-dir "$SKILL_DIR"
```

最终化脚本先写最终 `result.json`，再运行 QA；QA 后不再改写答案。只有答案非空、证据通过来源绑定、契约无未解决/类型错误、解析报告为 success 时才写 `status=success`。否则保留 `partial` 和具体原因。修复 FAIL 后重跑；不要把 WARN 或自检查数当作正确性分数。

## 6. 最终输出

`/app/output/result.json` 至少含：`case_id`、`status`、`status_reason`、`result`、`evidence`、`sources`、`uncertainty`、`changes`、`notes`、`contract_fields`、`contract_output`、`contract_unresolved` 和 `artifacts`。`status` 只用 `success|partial|failure`。

解析结果位于 `/app/output/parsed/`，并附 `qa_report.json`、`selfcheck.json`。这些是实际运行产物，不是正式案例的预制答案。

## 7. 可选 Office/PPT 能力

仅当 `task.md` 明确要求幻灯片或可编辑 Office 产物时，依据 `references/deck-spec.md` 编写 `deck_spec.json`，再运行 `build_deck.py`、`render_preview.py`，最后以 `--profile deck` 运行 QA。预览必须来自当前 PPTX 哈希；无 Office 渲染器就写 `not_produced`，不得生成伪预览。普通文献解析任务不执行此分支。

## 8. 依赖与已声明限制

必需：Python 3.10+、PyMuPDF。可选：pypdf（字符量交叉校验）、pdfplumber（表格）、外部 `PDF_OCR_COMMAND`。仅 PPT 分支需要 python-pptx、Pillow 与 LibreOffice/`OFFICE_RENDERER_CMD`。

当前限制：OCR 是整页区域级结果；章节、段落、题注续行、图形关联和公式识别是启发式候选；不重建合并单元格、不自动续接跨页表格、不做 LaTeX 结构恢复。所有限制进入报告，不能静默省略。

最小接口示例见 `references/minimal-example.md`；异常矩阵见 `references/failure-modes.md`；QA 定义见 `references/qa-gates.md`。
