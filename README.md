# Paper Evidence Deck — 使用与方法说明

## 1. 用途与适用条件

面向玻尔 Playground「阅读01｜文献文档解析」赛题的 Skill：把科研 PDF 解析成**可回查的页级证据**，完成题目要求的解析/问答/提取/核验，并把论文组织成**可编辑学术 PPT**（原生文本、表格、图片），附带**逐页证据映射**、**讲稿备注**与**真实渲染预览**。

适用：有文字层或可 OCR 的科研 PDF；题面要求关键结论回到原文页码/区块/图表/公式。
不适用：需要联网补文献、需要解释公式科学含义、需要预制答案或提交作品。

## 2. 安装与依赖

平台把本目录安装到 `/skills/weekly-skill`。以 SKILL.md 所在目录为 `SKILL_DIR`。

必需：Python 3.10+、PyMuPDF、python-pptx。
可选：pypdf（逐页字符量交叉校验，不采用其阅读顺序）、pdfplumber（表格单元格）、Pillow、tesseract 或 `PDF_OCR_COMMAND`、LibreOffice/soffice 或 `OFFICE_RENDERER_CMD`。

本地补依赖（不要在提交文件中写 Token 或个人路径）：
```bash
pip install pymupdf pypdf python-pptx pillow
```

## 3. 调用步骤

```bash
SKILL_DIR=/skills/weekly-skill
mkdir -p /app/work /app/output

# 1) 确定性入口：侦察输入 → 解析 → 基线 PPT → 渲染 → QA → 诚实 partial 结果
python "$SKILL_DIR/scripts/sk_entry.py" --skill-dir "$SKILL_DIR" \
  --input /input --work /app/work --output /app/output

# 2) Agent 读 /app/work/document.md、blocks.jsonl、task.md，完成作答，
#    并以 assets/deck-spec.template.json 为模板改写 /app/work/deck_spec.json
#    答案与 sources[].quote 必须逐字来自 blocks.jsonl

# 3) 重编 PPT、重渲染、QA、自检
python "$SKILL_DIR/scripts/build_deck.py" --spec /app/work/deck_spec.json \
  --work /app/work --output /app/output [--template YOUR_TEMPLATE.pptx]
python "$SKILL_DIR/scripts/render_preview.py" --pptx /app/output/deck.pptx --output /app/output
python "$SKILL_DIR/scripts/qa_gate.py" --work /app/work --output /app/output --input /input
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output --skill-dir "$SKILL_DIR"
```

`sk_entry.py` 会先写出契约齐全的 `result.json`；即使后续中断也留下诚实的部分结果。最终由 Agent 把 `result.json` 的 `status` 从 `partial` 改为 `success`（仅在 QA 通过、答案有证据、人工看过预览后）。

## 4. 输入输出

**输入**：`/input/case.json`、`/input/task.md`、实际 PDF（路径从 case.json 发现或 `/input/reference/paper.pdf`）。
不得根据题目标签猜测论文内容；PDF 无预抽取答案层。

**中间产物**（`/app/work`）：`blocks.jsonl`、`document.md`、`tables.json`、`equations.json`、`figures.json`、`paper-figures.json`、`previews/page-*.png`、`parse_report.json`、`deck_spec.json`、`task.md`。

**最终产物**（`/app/output`）：`result.json`、`deck.pptx`、`slide-evidence-map.json`、`speaker-notes.md`、`embedded-figures.json`、`build_report.json`、`render_report.json`、`qa_report.json`、`selfcheck.json`、`deck.pdf`、`previews/slide-NN.png`。

## 5. 关键方法

1. **栏缝聚类**：从窄行左边界推断，不用固定中线；歧义保守单栏回退并标 partial。
2. **带内阅读顺序**：全宽块切带，带内先栏后 y；页眉页脚按位置+跨页重复率识别，保留但不进正文。
3. **表格结构候选**：pdfplumber 单元格优先；缺失时几何候选；合并单元格/跨页续表恒为 `not_evaluated`。
4. **公式字符保真**：上下标标记、希腊字母保留；不做 LaTeX 语义还原并写明。
5. **证据纪律**：ID 稳定、逐字短引、回查三态、确定性四态、三种“没有”分开写。
6. **契约发现**：12 种别名递归抽字段；契约键顶层与 `contract_output` 双写，未知字段不猜。
7. **可编辑 PPT**：原生对象；论文原图优先；讲稿三段式进备注；逐页证据映射。
8. **真渲染**：从当前 PPTX 哈希渲染；渲染器缺失写 `not_produced`，不生成伪文件。
9. **QA 门禁**：Q01–Q26 覆盖契约、证据、页数、备注、标题、视觉页、哈希、预览、凭据、确认门、空话扫描与时长预算。

## 6. 限制与异常处理

详见 `references/failure-modes.md`。要点：加密 PDF 不解密；无文字层且 OCR 失败不说“已解析”；表格不合并；图片型表格不转录数据；渲染器缺失留空预览；外部命令超时保存部分结果。三类失败（材料缺失/无法判断/运行失败）分开写。

## 7. 自查方法

```bash
python "$SKILL_DIR/scripts/qa_gate.py" --work /app/work --output /app/output --input /input
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output --skill-dir "$SKILL_DIR"
# 确定性与泄露检查（可选）
python "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output \
  --skill-dir "$SKILL_DIR" --compare /path/to/previous_result.json
```
`qa_report.json` 与 `selfcheck.json` 必须可解析；FAIL 清零后再宣称 success。视觉仍标 `visual_review: required`，只有实际看过预览才可改。

## 8. 资源限制与维护

- 文本资源 ≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接；当前远低于限制。
- 不含任何 Token/凭据；`submit` 会拒绝疑似凭据文件。
- 脚本只依赖标准库 + 显式声明的包；版本变更写进 `changes`。
- `GITHUB_URL.txt` 是题面明确要求的**正式提交材料**，必须放在提交目录根路径：第一行写本次作品所在的 GitHub 公开仓库/目录链接，第二行可选写本目录内作品文件的相对路径（当前为 `SKILL.md`）。提交前用未登录 GitHub 的浏览器窗口打开一次确认可见；缺交或链接无效则该附加项计 0 分。
- **待办：当前 `GITHUB_URL.txt` 第一行仍是占位符 `https://github.com/<your-username>/<your-repo>`，正式提交前必须替换成你自己的公开仓库/目录链接。** 本 Skill 不代为填写，也不代提交作品。
- 不代为提交作品；不编造正式案例答案、测试成绩或运行日志。

## 9. 发布到 GitHub（附加分项操作）

题面要求 `GITHUB_URL.txt` 第一行是**真实可匿名访问**的公开链接。只有仓库确实存在、且未登录也能看到本作品，附加 5 分才成立；占位符或 404 链接该项计 0 分。

本目录已初始化为 Git 仓库（默认分支 `main`），可直接推送：

```bash
# 方式 A：GitHub CLI（推荐）
gh auth login
gh repo create paper-evidence-deck --public --source=. --remote=origin --push

# 方式 B：先在 github.com/new 手动新建空白公开仓库（不要勾选初始化文件），然后
git remote add origin https://github.com/<username>/<repo>.git
git branch -M main
git push -u origin main
```

推送后用**未登录 GitHub 的浏览器窗口**打开仓库链接确认可见，再把该 URL 写入 `GITHUB_URL.txt` 第一行并重新提交；第二行保持 `SKILL.md`。若同一仓库还放了其他作品，把链接指到本作品所在目录，或在第二行写明目录/文件名。

GitHub 账号注册必须本人完成（邮箱验证、人机验证与服务条款），本 Skill 不代注册、不代提交、不写入任何 Token。

## 10. 文件索引

- `SKILL.md`：Agent 执行主指令。
- `scripts/`：解析、契约、证据、PPT、渲染、QA、自检、入口。
- `references/`：证据纪律、解析规则、deck 规范、QA 门禁、失败模式、输出契约、最小示例、开放作品借鉴记录。
- `assets/`：deck_spec 模板、result 骨架。
- `environment/resources.yaml`：资源声明。
