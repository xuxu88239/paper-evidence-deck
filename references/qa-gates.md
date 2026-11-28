# QA 门禁（qa_gate.py 实现）

FAIL 必须修复；WARN 记录原因后由 Agent 决定是否修。修复后从改过的 PPTX 重新渲染，不复用旧图。

| ID | 判据 | 级别 |
|---|---|---|
| Q01 | result.json 存在且可解析 | FAIL |
| Q02 | case_id 与 /input/case.json 一致 | FAIL |
| Q03 | status ∈ {success,partial,failure} | FAIL |
| Q04 | 全部契约字段存在且非 null | FAIL |
| Q05 | 非 success 时 uncertainty 非空 | WARN |
| Q06 | evidence_id 唯一且非空 | FAIL |
| Q07 | evidence.page 为合法正整数且不越界 | FAIL |
| Q08 | bbox 四数合法 | FAIL |
| Q09 | quote 非空且 ≤300 字 | FAIL |
| Q10 | quote 可由 blocks 回查（verbatim/normalised） | FAIL |
| Q11 | PPTX 页数 == spec 页数 | FAIL |
| Q12 | slide-evidence-map 行数 == spec 页数 | FAIL |
| Q13 | 每页讲稿非空 | FAIL |
| Q14 | 每页讲稿 ≥60 字 | WARN |
| Q15 | 无占位符（lorem/TODO/待补充/{{ 等） | FAIL |
| Q16 | action title 非章节名且 ≥10 字 | WARN |
| Q17 | 视觉页比例 ≥50% | WARN |
| Q18 | 最长连续非视觉页 <3 | WARN |
| Q19 | 使用图时 embedded-figures.json 存在且记录原图 sha256 | WARN |
| Q20 | 真实渲染通过且预览非空 | WARN |
| Q21 | 预览来自当前 PPTX 哈希 | FAIL（有两者时） |
| Q22 | change records 非空 | WARN |
| Q23 | 输出目录无凭据类/缓存类文件 | FAIL |
| Q24 | outline/style 由 Agent 实际复核通过（脚本基线恒为 false）且 confirm_evidence ≥8 字 | WARN |
| Q25 | 无“综上所述/极大地/显著提升”等空话 | WARN |
| Q26 | 计划总秒数 ≤600 | WARN |

分级处理：high 全修；medium 修掉不显著扩大工作量的；low 记录可不修。连续一轮无新缺陷即停，不无限打磨。
