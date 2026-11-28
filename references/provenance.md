# 开放作品借鉴与改造记录

本 Skill 在自研流水线上，吸收了以下 GitHub 公开作品的**可核验规则思路**；未复制其正式案例答案、测试成绩或运行日志。

| 来源仓库（公开） | 借鉴点 | 在本 Skill 中的改造 |
|---|---|---|
| `Lbwstudy/bohrium-skills` | 五轴可测审计；引文三态回查；契约 12 别名发现；三类失败分开；U+FFFD 降级阈值 | `selfcheck.py` 的 `audit`（只报样本量，`correctness.measured=false`）；`evidence.py` 的 verbatim/normalised/unverified；`contract.py`；`failure-modes.md` |
| `12345432133/bohr-scientific-pdf-evidence-reader` | 稳定 ID `p003-l0012`；双栏 left/right/cross_mid 判据；OCR 命令模板 | `parse_pdf.py` 的 evidence_id、`page_layout()`、`run_ocr()` |
| `Ayin1999/pdf-layout-reader-skill` | 左边界聚类推栏缝；带内阅读顺序；页眉页脚跨页重复率；`<sup>/<sub>` 保真；`text_capture`/`flow_share` 双信号 | `parse_pdf.py` 的 `page_layout`、`order_page`、`classify_running`、`extract_lines` 与 `parse_report.json.quality` |
| `CFZWzsc/bohr-p4-product-arena-08-3027d350` | 证据三要素；契约键顶层双写；先落骨架再填；渲染不可用写 `not_produced` | `references/evidence-discipline.md`；`contract.py.ensure_contract_fields`；`sk_entry.py` 早落 `result.json`；`render_preview.py` 诚实失败 |
| `bestwishCT/bohrium-weekly-contest-4-skills`（09-学术 PPT/01、02-文献阅读/01） | `source_index → deck_spec → 原生 PPTX → 真渲染`；讲稿三段式；每页一个可证主张；表格只称候选 | `build_deck.py`、`references/deck-spec.md`、`build_deck.py` 的备注写入与表格候选规则 |
| `WJLGraph/universal-ppt-skills` | G1–G15 机器门禁；论文原图优先与 sha256 台账；action title；禁语扫描；确认门；东亚字体 `<a:ea>` | `qa_gate.py` Q11–Q26；`embedded-figures.json`；`common.py.is_generic_title/is_banned_phrase`；`build_deck.py.apply_ea_font` |
| `ablikimeli/paper2ppt-skill` | 外部调用 timeout/fallback；连字与 UTF-8 抽取；渲染修到干净为止 | `run_ocr` / `render_preview` 的 timeout 与降级；`clean_extraction()` 连字展开 |

## 二次改造（相对初版）
1. 新增 Q24 确认门、Q25 空话扫描、Q26 时长预算门禁。
2. 新增 `<a:ea>` 东亚字体写入，避免中文在 PowerPoint 回退宋体。
3. 新增可测审计块（引文/数字/锚点样本量），显式 `correctness.measured=false`，不写自评分。
4. 新增契约语义匹配顺序说明，防止 `provenance` 抢先命中 `provenance_and_changes`。
5. 表格页跳过可见要点框，避免与原生表格重叠。

所有改造均在本地合成 PDF（非平台正式案例）上做了语法与流程自检；未产出或声称任何正式案例成绩。
