---
name: paper-evidence-deck
description: 科研 PDF 证据化解析与可编辑学术 PPT 生成 Skill：按版式顺序提取正文/表格/公式/图注，建立页级证据台账，回答题目并生成带证据映射、讲稿备注与真实渲染预览的 PPTX。用于玻尔 Playground「文献文档解析」赛题。
---

# Paper Evidence Deck（文献证据化解析 → 可编辑学术 PPT）

## 0. 何时使用 / 适用边界

当任务要求“读取科研 PDF 并完成解析、翻译、问答、提取、核验或知识结构化，且关键结果必须回到原文证据”时使用本 Skill。它把**解析底座 + 证据台账 + 任务作答 + 学术 PPT 组织**串成一条可复核流水线。

**不做**：不联网检索、不用模型记忆补造数据、不把说明文字当成解析结果、不把示意图当成实验图、不把整页截图当成可编辑 PPT、不伪造渲染预览/测试成绩/运行日志、不提交作品。图表与公式按**结构元素**识别，不要求解释科学含义。

**目标产物**：`/app/output/result.json`（含全部原始 output_contract 字段与 case_id）+ 可编辑 `deck.pptx` + 真实渲染预览 + 证据/讲稿/自检材料。

---

## 1. 运行时定位（每次执行第一步，禁止跳过）

平台把 Skill 安装到 `/skills/weekly-skill`。以 **SKILL.md 所在目录**为 `SKILL_DIR`；若实际路径不同，以实际路径为准。所有脚本均位于 `SKILL_DIR/scripts/`。

```bash
SKILL_DIR=/skills/weekly-skill          # 若不同则改为 SKILL.md 的真实父目录
mkdir -p /app/work /app/output
python "$SKILL_DIR/scripts/sk_entry.py" --skill-dir "$SKILL_DIR" --input /input --work /app/work --output /app/output
```

`sk_entry.py` 是**确定性入口**，负责：侦察输入 → 解析 PDF → 生成证据台账 → 建立 result.json 骨架 → 产出 PPTX 与预览 → 运行 QA。**模型只负责两类判断**：(1) 根据 `task.md` 和解析结果作答；(2) 编写 `deck_spec.json` 的叙事、讲稿和每页证据引用。其余交给脚本，以节省 64 次模型请求 / 900 秒 / 单次 16384 tokens 的预算。

> 重要：先落骨架再细化。`sk_entry.py` 会立即写出带契约字段的 `result.json`；即使后续中断，也已留下诚实的部分结果。

---

## 2. 标准流水线

### Step 1 — 侦察输入与契约（不要假设文件名）

读取 `/input/case.json` 与 `/input/task.md`，列出 `/input` 下全部文件。确认：

- `case_id`；
- 真正的 PDF 路径（可能是 `/input/reference/paper.pdf` 或 case.json 中声明的其他路径）；
- `output_contract` 的全部字段（脚本用 12 种别名递归发现）；
- 题目要求的任务类型与证据范围。

**禁止**根据题目标签猜测论文内容；必须读取实际 PDF。PDF 没有预抽取答案层。

### Step 2 — 版式感知解析

运行（入口已自动执行，单独重跑用）：

```bash
python "$SKILL_DIR/scripts/parse_pdf.py" --pdf PDF_PATH --work /app/work
# OCR 命令由环境变量 PDF_OCR_COMMAND 自动读取，无需显式传参；未配置时扫描页只标 no_text_layer
```

产出（均在 `/app/work`）：

| 文件 | 内容 |
|---|---|
| `blocks.jsonl` | 每个可引用单元：稳定 `evidence_id`、页码、bbox、role、kind、逐字文本、locator |
| `document.md` | 按阅读顺序重排的正文，带 `<!-- {#id pN bbox=...} -->` 锚点 |
| `tables.json` | 行列结构候选、逐格原文与坐标；合并单元格/跨页续表标 `not_evaluated` |
| `equations.json` | 公式文本级转录，保留 `<sup>/<sub>` 与希腊字母，不做语义解释 |
| `figures.json` | 从 PDF 原图裁切的图、sha256、页码、图号、题注 |
| `paper-figures.json` | 全篇图/表题注独立清单（不由裁图者挑选） |
| `previews/page-*.png` | PDF 页级渲染，用于人工核对版式 |
| `parse_report.json` | 状态、栏数判定、页眉页脚、质量信号、不确定性、变更记录 |

**证据 ID 规则**：正文行 `p003-l0012`，表格 `p003-t01`，图 `p003-f01`，公式 `p003-e01`；OCR 行加 `"ocr": true`。每条证据必须含 `page`、`bbox`、`kind`、`text`、`locator`。

**解析纪律（必须遵守）**：

1. 栏缝从窄块左边界聚类推断，不使用固定页面中线；歧义时保守回退单栏并置 `status=partial` + uncertainty `layout_ambiguous`。
2. 阅读顺序采用“全宽块切带 → 带内先栏后 y”；页眉页脚用位置 + 跨页重复率识别，保留在 `blocks.jsonl` 但不进正文流。
3. 表格只称“行列结构候选”；`merged_cells`、`cross_page_continuation` 一律 `not_evaluated`，不擅自合并、不跨页拼接。
4. 公式只做字符级保真；未做 LaTeX 结构还原必须在 `uncertainty` 中写明。
5. `quote` 必须是 `blocks.jsonl` 中连续出现的逐字片段，≤300 字符；不得拼接、改写、修正错别字或标点。
6. 质量信号 `text_capture < 0.97` 或 `flow_share < 0.70` 时降为 `partial` 并登记原因，不得假装“已完整解析”。

### Step 3 — 证据化作答（模型判断，脚本校验）

依据 `document.md`、`blocks.jsonl` 与题目作答。规则：

- 每条关键结论至少一条 `evidence`；值取自证据台账，不凭印象取整，不换算单位。
- 区分三种“没有”：**未报告**（原文没提）、**无法判断**（残缺/加密/扫描无文字层）、**材料冲突**（两处不一致）。三者都不等于“答案是 X”。
- `certainty` 用四态：`reported` / `inferred`（写出推理）/ `not_reported` / `conflict`。
- 找不到证据就留空并写 `not_reported`，禁止用常识填空。
- 用 `$SKILL_DIR/scripts/evidence.py` 的 `verify_quote()` 回查：`verbatim` / `normalised` / `unverified`；`unverified` 必须修正或删除。
- 输出契约字段通过 `contract.py` 发现；未知字段只进 `contract_extras`，契约键必须全部存在且非 null，无依据字段写 `{"value": null, "state": "not_reported", ...}`。契约键同时写在顶层与 `contract_output` 下，以兼容两种评测器。

### Step 4 — 组织可编辑学术 PPT（模型写 spec，脚本构建）

模型编写 `/app/work/deck_spec.json`（模板见 `assets/deck-spec.template.json`），每页字段：

```json
{"page":1,"role":"opening|question|method|evidence|synthesis|limitation",
 "claim":"一句可证的事实性结论（action title，≥10字）",
 "points":["要点1","要点2"],
 "sources":[{"evidence_id":"p003-l0012","page":3,"quote":"原文逐字短引"}],
 "layout":"title|bullets|table|figure|two-column",
 "seconds":45,
 "notes":{"transition":"...","emphasis":"...","backup":"..."},
 "visual":{"figure_id":"p004-f01"}}
```

顶层还可写 `confirmation: {outline_confirmed, style_confirmed, confirm_evidence}`，其中 `confirm_evidence` 为 ≥8 字的复核说明。**脚本自动生成的基线把两个布尔值设为 `false`**（机器产出不等于已确认）；只有 Agent 实际复核叙事与版式后才改为 `true`，否则 Q24 保持 WARN。

叙事纪律：

- 每页只承载**一个可证主张**；标题、要点、数字、单位、图号、讲稿补证都要能回指证据。
- 优先依据 Discussion/Conclusion 中作者自己的贡献与限定，而不是照抄摘要顺序。
- 区分相关性与因果、样本内验证与外部推广、实验图与示意图；引用他人研究必须标作者/引文。
- 无法回指原文的句子删除或标为未决。
- 讲稿三段式：`transition`（如何进入本页）、`emphasis`（口头解释与为何重要）、`backup`（被追问时的额外证据/限制）；**不得复制可见要点，不得创造新结论**。每页讲稿 60–200 字。
- 论文里已有的图必须优先上片；确需自绘时登记 `source_type=self-made` + 理由 ≥8 字，并在页内标“来源：自绘”。

构建：

```bash
python "$SKILL_DIR/scripts/build_deck.py" --spec /app/work/deck_spec.json --work /app/work --output /app/output --template OPTIONAL_TEMPLATE.pptx
```

产出：`/app/output/deck.pptx`（原生文本框/表格/图片，非整页 PNG）、`/app/output/slide-evidence-map.json`、`/app/output/speaker-notes.md`、`/app/output/figures.json`。讲稿写入 PPT 原生备注，不放进页面文本框。

### Step 5 — 真实渲染预览（不可用就如实报告）

```bash
python "$SKILL_DIR/scripts/render_preview.py" --pptx /app/output/deck.pptx --output /app/output
```

引擎优先级：`OFFICE_RENDERER_CMD` 模板 → `soffice`/`libreoffice`；生成 PDF 后由 PyMuPDF 逐页转 PNG。PyMuPDF **不能**把 PPTX 转成 PDF，因此没有 Office 渲染器时不会有 `deck.pdf`，也不生成任何伪预览。产出 `/app/output/previews/slide-NN.png` 与 `deck.pdf`，并写 `render_report.json`（含源 PPTX 的 sha256）。

**渲染纪律**：渲染前删除同名旧文件；预览必须来自当前 PPTX 哈希；重建后旧预览立即失效。渲染器不存在时写 `status=not_produced` + 具体原因，**绝不生成伪 PDF/PNG，也不留下 render-pending 假终态**。自动检查通过后仍标 `visual_review: required`，只有实际看过才可改为已复核。

### Step 6 — QA 与落盘

```bash
python "$SKILL_DIR/scripts/qa_gate.py" --work /app/work --output /app/output
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output --skill-dir "$SKILL_DIR"
```

QA 覆盖 Q01–Q26：契约字段完整、case_id 一致、证据唯一性与页码/bbox 合法、引文 verbatim、页数与 spec 一致、备注完整、无占位符与空话、action title、图片台账、图页含来源标注、预览与 PPTX 哈希匹配、不确定性/变更记录非空、`confirmation` 确认门、总时长预算。`selfcheck.json` 额外给出**可测审计**（引文/数字/锚点样本量、覆盖率、QA 计数），`correctness.measured=false`——不写自评分。FAIL 项必须修复并重跑；渲染不可用时把 `status` 降为 `partial` 并写明原因。

最终 `/app/output/result.json` 必须包含：`case_id`、`status`、`status_reason`、`result`（作答内容）、`evidence`、`sources`、`uncertainty`、`changes`、`notes`、`contract_fields`、`contract_output`，以及全部 `output_contract` 字段（顶层 + `contract_output` 双写）。`status` 只用 `success|partial|failure`。

---

## 3. 依赖、安装与降级

| 依赖 | 用途 | 缺失时行为 |
|---|---|---|
| Python 3.10+ | 全部脚本 | 必需 |
| PyMuPDF (`pymupdf`) | PDF 文本/坐标/裁图/页预览 | 必需；无则 `failure` 并写明 |
| pypdf | 逐页字符量交叉校验（只比数量，绝不采用其阅读顺序） | 可选；缺失时 `parse_report.json.cross_check.method=unavailable` |
| pdfplumber | 表格单元格 | 可选，退化为行列结构候选，标 `not_evaluated` |
| python-pptx | 可编辑 PPTX | 必需；无则只交 JSON/MD 并降 `partial` |
| Pillow | 预览尺寸检查 | 可选 |
| tesseract / `PDF_OCR_COMMAND` | 扫描件 OCR | 可选；无则标 `no_text_layer`，不冒充已解析 |
| LibreOffice / `OFFICE_RENDERER_CMD` | PPTX→PDF 真实渲染 | 可选；无则 `render_report.status=not_produced` |

`PDF_OCR_COMMAND` 支持占位符 `{input_pdf}`、`{page}`、`{output_dir}`；命令需把第 page 页文字写到输出目录。`OFFICE_RENDERER_CMD` 支持 `{input}`、`{output_dir}`。**任何外部命令都要设超时并捕获失败**，失败写入 `uncertainty`，不得静默跳过。

本地补依赖：`pip install pymupdf pypdf python-pptx pillow`（pdfplumber/tesseract 可选）。不得在提交文件中写入任何 Token 或个人路径。

---

## 4. 异常处理矩阵

| 情况 | 识别方式 | 处置 |
|---|---|---|
| 加密 PDF | `doc.needs_pass` | `status=partial`，uncertainty `encrypted`，不猜内容 |
| 无文字层扫描件 | 页有效字符 < 阈值 | 有 OCR 命令则 OCR 并标 `ocr:true`；否则 uncertainty `no_text_layer` |
| 伪装成 PDF 的文本 / 损坏文件 | 打开失败 / 无页面 | `status=failure`，uncertainty `not_a_pdf` / `damaged` |
| 多栏栏界歧义 | 聚类不满足阈值 | 保守单栏回退，`partial` + `layout_ambiguous` |
| 乱码 / U+FFFD 超阈 | 替换字符占比 > 0.002 或绝对数 > max(20, 总字符/2000) | 原样保留，不猜测替换，`partial` + `text_layer_damaged` |
| 表格无法重建 | 候选不足 | 输出文本块 + `merged_cells: not_evaluated`，不合并 |
| OCR 失败 | 命令非零 / 输出空 | 该页不入正文流，登记页码与原因 |
| 渲染器缺失 | which 失败 | `not_produced`，预览清单为空，PPTX 仍为有效交付 |
| 契约字段未知 | 契约发现器未命中 | 留空 + `not_reported`，不编造 |
| 模型/命令超时 | 脚本 timeout | 保存已有部分结果，降 `partial`，记录失败点 |

三类失败分开写：**材料缺失**、**无法判断**、**运行失败**，互不冒充。

---

## 5. 最小示例（示意，不是正式案例结果）

`/input/case.json`（示意）：

```json
{"case_id":"demo-001","task":"总结本文方法并给出证据",
 "output_contract":{"properties":{"answer":{"type":"string"},"page":{"type":"integer"}}}}
```

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/sk_entry.py" --skill-dir "$SKILL_DIR" --input /input --work /app/work --output /app/output
# 模型依据 /app/work/document.md 写 /app/work/deck_spec.json，然后：
python "$SKILL_DIR/scripts/build_deck.py" --spec /app/work/deck_spec.json --work /app/work --output /app/output
python "$SKILL_DIR/scripts/render_preview.py" --pptx /app/output/deck.pptx --output /app/output
python "$SKILL_DIR/scripts/qa_gate.py" --work /app/work --output /app/output
```

示意输出（**仅说明字段形态，不代表任何真实论文或测试成绩**）：

```json
{"case_id":"demo-001","status":"success",
 "result":{"answer":"作者采用双栏版式中的方法描述……","page":3},
 "evidence":[{"evidence_id":"p003-l0012","page":3,"bbox":[72,180,540,195],
              "quote":"示例原文短引（这里必须是 PDF 中逐字存在的片段）","locator":"page 3, bbox ..."}],
 "uncertainty":[],"changes":[{"at":"...","action":"parse_pdf","detail":"..."}]}
```

---

## 6. 硬性禁令

- 不用预制答案替代实际运行；不编造正式案例答案、测试成绩、运行日志或渲染文件。
- 不在回复、脚本、提交文件中输出或写入任何 Token / 凭据 / 个人绝对路径。
- 不把页眉页脚混入正文；不把 OCR 失败页说成已解析；不把结构候选说成已确认的合并单元格。
- 不把整页 PNG 当可编辑 PPT；不把 HTML/SVG 拼接当真实渲染。
- 不联网、不调用外部知识补全论文内容。
- 不替用户提交作品。

维护信息、逐项规则与完整字段定义见 `README.md` 与 `references/`。
