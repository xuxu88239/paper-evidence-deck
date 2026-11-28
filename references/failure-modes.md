# 失败模式与诚实处置

| 情况 | 识别 | 处置 |
|---|---|---|
| 加密 PDF | `doc.needs_pass` | 不解密、不猜内容；`partial` + `encrypted` |
| 无文字层扫描件 | 页字符 <20 且 OCR 未成功 | 该页不入正文流；`no_text_layer`；不说已解析 |
| 伪装 PDF / 损坏 | 打开抛异常 | `failure` + `damaged_or_not_a_pdf` |
| 栏界歧义 | 聚类阈值不满足 | 保守单栏；`layout_ambiguous` + `partial` |
| 乱码字体 | U+FFFD 占比 >0.002 或绝对数 >max(20, 总字符/2000) | 原样保留；`text_layer_damaged` + `partial` |
| 表格无法重建 | 候选不足/无 pdfplumber | 文本块 + `not_evaluated`；不合并单元格 |
| 图片型表格 | 无文本层但渲染可见 | 图保留、数据不转录；登记缺口 |
| OCR 失败 | 命令非零/输出空 | 登记页码与原因；不填值 |
| 渲染器缺失 | which 失败 | `render_report.status=not_produced`；不生成伪 PDF/PNG |
| PPTX 重建后旧预览残留 | 哈希不一致 | 删除同名旧预览并强制重渲 |
| 契约字段未知 | 发现器未命中 | 留空 + `not_reported`；不编造 |
| 外部命令超时 | subprocess timeout | 保存已有部分结果；`partial` + 失败点 |

三类失败分开写：**材料缺失**、**无法判断**、**运行失败**。不得互相冒充。
不得写“没有可读文档”这种丢失可操作信息的合并结论。
