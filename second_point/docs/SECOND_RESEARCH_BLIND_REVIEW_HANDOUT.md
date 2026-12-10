# 导师独立盲审速查

请从[统一盲审表](../evidence/c11_corpus_and_independent_evaluation/unified_blind_review.csv)另存一份副本。表中 39 个源码语义对象关联 96 个版本／消息观测，请按 object_id 阅读一次完整源码，再按 observation_id 分别判断。两位审核者各用一份初始副本，在各自签署前不共享判断，也不查看开发者标签或自动核验结果。

1. 按 source_path 打开源码，用 source_sha256 确认身份。先从 n1570 给出的条款和源码独立识别约束、目标对象及可接受的精确位置，再阅读实际消息。公开问题可依据源码和标准判断，官方问题号与编译器之间的接受差异只作背景。 [WG14 N1570](https://www.sigbus.info/n1570)
2. 分别填写 category_label、position_label、content_label，使用 CORRECT、INCORRECT 或 UNKNOWN。若消息没有陈述所问内容，在 content_label 填 NOT_EXPRESSED。用 independent_category 记录独立确定的类别，用 independent_line_column 填物理行列及依据。有多个有依据的精确锚点时可列出各点；若无法确定，填写 UNKNOWN，并在理由中说明。位置差异和内容错误应分别判断。
3. 在 rationale 分项说明依据，在 reviewer 填实际审核身份。在各人签署后使用 disagreement 记录分歧及裁决依据，保留两份原始签署。请不要编辑源码、命令、诊断及标识字段。未审的字段继续留空。现有阶段 13 导入器适用于原表，本统一表按三维独立复核，不使用旧导入器直接评分。

[原盲审字段说明](../evidence/c11_corpus_and_independent_evaluation/UNIFIED_REVIEW_GUIDE.md) · [方法与实验方案](SECOND_RESEARCH_METHOD_AND_EXPERIMENT_PROTOCOL.md)
