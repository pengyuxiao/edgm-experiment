# 独立盲审填写说明

仅向审核员提供 `blind_review.csv`、同目录下表内路径指向的完整原始源码副本，以及 WG14 N1570。CSV 可用 Excel 或 LibreOffice 打开，编码为 UTF-8 BOM。表内摘录用于定位，证据以完整源码和原始诊断为准。

1. 为自己保留一份 CSV 副本，使用研究者分配的审核员编号。先核对表中命令、物理位置和提问指向的对象，再依 C11 规则推导。
2. 在 label 填一项：CORRECT（明确陈述且有证支持）、INCORRECT（明确陈述而被证据反驳）、UNKNOWN（证据或语义无法核实）、NOT_EXPRESSED（未陈述被问事实）。
3. 在 rationale 写明依据，在 reviewer 填审核员编号。disagreement 和 notes 可选，用于事后记录分歧或需要补证的事项。人工复核前无需查阅任何汇总、开发者标签、自动结果或历史比较状态。
4. 其余列为冻结证据字段。请保持原列名及字段内容，保存为 UTF-8 CSV。每位审核员提交独立副本；分歧保留两份原始判断，由第三方按规则裁定或保持 UNKNOWN。两个编译器的记录可共享原始源码，审核时分别判断消息，统计时按源码聚类。

在项目根目录执行以下命令。工具仅汇总已签署且有依据的条目；未填写的条目保留待审核。

```sh
PYTHONPATH=second_point/src python3 second_point/scripts/stage13_holdout.py score /path/to/reviewed.csv
```
