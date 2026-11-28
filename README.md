# Paper Evidence Deck — 文献解析与证据化作答

## 用途

面向科研 PDF 的文字提取、多栏阅读顺序、章节/段落候选、表格与公式结构候选、图表题注、扫描页 OCR，以及需要页码和区块证据的翻译、问答、提取与核验。普通文献解析只输出结构化结果；PPT 是任务明确要求时的可选分支。

不用于联网补充论文内容、脱离原文的写作、一般审稿或预置固定案例答案。

## 环境与依赖

平台安装目录为 `/skills/weekly-skill`；实际使用时以 `SKILL.md` 所在目录为准。必需 Python 3.10+ 与 PyMuPDF。pypdf、pdfplumber 和外部 OCR 命令为可选增强。仅 PPT 分支需要 python-pptx、Pillow、LibreOffice 或 `OFFICE_RENDERER_CMD`。

```bash
pip install pymupdf pypdf pdfplumber
# 仅 PPT：pip install python-pptx pillow
```

`PDF_OCR_COMMAND` 支持 `{input_pdf}`、`{page}`、`{output_dir}`，命令须在输出目录写 UTF-8 `.txt`。未配置 OCR 时，扫描页明确标为 `no_text_layer`。

## 最小调用

```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output
python "$SKILL_DIR/scripts/sk_entry.py" --skill-dir "$SKILL_DIR" \
  --input /input --work /app/work --output /app/output

# 查看章节与记录清单；按实际问题检索证据
python "$SKILL_DIR/scripts/search_evidence.py" --work /app/work
python "$SKILL_DIR/scripts/search_evidence.py" --work /app/work \
  --query "实际关键词" --context 2

# Agent 按 assets/answer.template.json 编写 /app/work/answer.json 后：
python "$SKILL_DIR/scripts/finalize.py" --answer /app/work/answer.json \
  --input /input --work /app/work --output /app/output
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work \
  --output /app/output --skill-dir "$SKILL_DIR"
```

输入是 `/input/case.json`、`/input/task.md` 和实际 PDF。PDF 路径优先取 `case.json` 声明，其次为 `/input/reference/paper.pdf`，最后才在 `/input` 内不区分扩展名大小写发现。多个 PDF 会记录歧义。

## 输出

`/app/output/result.json` 包含输入标识、任务答案、证据、来源、状态、不确定性、变更记录、契约字段及产物清单。`/app/output/parsed/` 保留：

- `blocks.jsonl`、`evidence-index.jsonl`：逐字行/区域及统一证据索引；
- `document.md`、`structured.md`：行级权威文本与段落阅读视图；
- `paragraphs.json`、`sections.json`：段落、章节和前置信息候选；
- `tables.json`、`tables.md`、`equations.json`：结构候选；
- `paper-figures.json`、`figures.json`：题注台账与可靠边界裁图/caption-only 记录；
- `previews/`、`figures/`、`parse_report.json`：复核材料与质量报告。

自动入口保持 `partial`，不冒充已完成任务。最终化脚本校验证据 ID、页码、逐字引文和字段类型，先写最终结果再运行 QA；只有全部必要条件通过才允许 `success`。

## 方法与创新点

1. **文本占用栏缝**：从真实行块的 x 占用与垂直共存关系识别 1–3 栏，跨栏块切带，带内先栏后 y；竞争栏界保守回退。
2. **双层结构保真**：逐字行记录与段落/章节候选分离，所有段落保留组成行证据 ID，避免重排文本取代原文。
3. **来源绑定引文**：引文必须匹配所声明的证据 ID 和页码；规范化仅处理 NFC、连字和空白，不删除数值标点。
4. **保守结构重建**：表格逐格 bbox、同栏 x 对齐几何回退、图形边界支持裁图；不可确定时保留文本/题注并标不确定。
5. **解析优先预算**：默认不执行 PPT，OCR 有单页与全局期限，解析结果和证据骨架尽早落盘。
6. **模式感知契约**：识别 JSON Schema `properties` 和字段描述符，保持字段类型，最终 QA 检查实际交付对象。

## 限制与失败处理

章节、段落、公式和图形关联是启发式候选；OCR 为整页区域级转录；不恢复 LaTeX 语义结构，不自动合并单元格或跨页续表，题注续行不自动拼接。加密、损坏、零页、无文字层、OCR 失败、U+FFFD 过多、后端冲突及预览失败分别记录。详见 `references/failure-modes.md`。

## 可选 PPT

只有任务明确要求时，按 `references/deck-spec.md` 写 `deck_spec.json`，运行 `build_deck.py` 和 `render_preview.py`，再以 `--profile deck` 运行 `qa_gate.py`。PPT 使用原生可编辑对象；渲染缺失时只报告 `not_produced`，不生成伪 PDF/PNG。

## 资源与公开链接

文本资源不超过 50 个、单文件不超过 500 KB、总计不超过 2 MB，无符号链接。`GITHUB_URL.txt` 第一行是本作品公开仓库，第二行指定 `SKILL.md`。仓库地址是否可匿名访问仍应在发布更新后复核；本地材料与公开仓库的版本一致性由发布者确认。

维护说明、最小示意输入输出及自查定义见 `references/` 与 `assets/`。本地合成回归及前后对照见 `references/validation.md`。示例仅说明接口，不是平台正式案例结果或成绩。
