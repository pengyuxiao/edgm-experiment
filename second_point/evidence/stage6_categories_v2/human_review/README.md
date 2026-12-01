# 新版分类合同：固定15项独立审查材料

本次仅45个逻辑请求。旧521次证据未覆盖，新增结论不是独立人审。每项并列源码、实际节点/依赖边、旧输出、新主响应和两份重复。

[输出合同](../output_schema.json)、[提示词](../prompt_template.txt)、[统计与冗余分析](../pilot_analysis.json)、[编码提案](../encoding_proposal.json)。

[执行代理的原文核对与残留问题](../executor_prose_inspection.json)单独标记，不能当成人工签署。样例14仍有原始计算锚点误称，其他若干解释存在范围或阶段措辞疑虑。

| 样例 | 结构族 | 对照材料 | 新主响应 | 人审 |
|---|---|---|---|---|
| 1 | aggregate_direct | [07ceed974b37](01_07ceed974b37f4bdc0b088ba0bcaef7c2102acec4a7b533e4e720b4613cded1a.md) | VALID | 待独立审查 |
| 2 | aggregate_direct | [08044f419163](02_08044f419163c2104edd5fb26d16f085db538c9abb0ee1a0c8dcb6a1449839ed.md) | VALID | 待独立审查 |
| 3 | aggregate_direct | [08f4f93ccc43](03_08f4f93ccc43f3783d59606c505b9059de0bb76f9e2d631bcfa2d9692bb15d99.md) | VALID | 待独立审查 |
| 4 | aggregate_nested | [0265d3f203a4](04_0265d3f203a4182959cb2fa8bfd1e1d803af4bf460e63bebb8a33fcbbfe9309e.md) | VALID | 待独立审查 |
| 5 | aggregate_nested | [03471467da08](05_03471467da088a5466a9316b4f20c9f463befe31c7468e2fc4f8ebe591213fb9.md) | INVALID_OUTPUT | 待独立审查 |
| 6 | aggregate_nested | [0499b6dc8615](06_0499b6dc8615ee66812e09d3dd6228f8bb59fbc54dc1e9f389470e8ff15835f2.md) | INVALID_OUTPUT | 待独立审查 |
| 7 | nested_two_addresses | [00d10cfd7ba6](07_00d10cfd7ba6025b99c6a5239aa7a090e58b6764ca6014d8ce90186d1b1bfc64.md) | INVALID_OUTPUT | 待独立审查 |
| 8 | nested_two_addresses | [07fefbc734be](08_07fefbc734bef77eff2f4d1a4bbc0af0f4e1a63f3d67bd776fc78e03395a26f5.md) | INVALID_OUTPUT | 待独立审查 |
| 9 | nested_two_addresses | [08e2ceb62d22](09_08e2ceb62d222c7d87b2824fa0019e0bd6ff595bb9371c32b1d3e67854c6b2b8.md) | VALID | 待独立审查 |
| 10 | split_pointer | [007ddc3e61cc](10_007ddc3e61cc2be74c495551aef441cdf706f5435939f71dc844d261cc45547f.md) | VALID | 待独立审查 |
| 11 | split_pointer | [0128da2d09a9](11_0128da2d09a9456cad84cd6dd31f79745182336c195a56cedc08448239d63f00.md) | VALID | 待独立审查 |
| 12 | split_pointer | [034f0d940390](12_034f0d9403904602ba428ad9421b99aaad0194fa1aa9c61181ec20d76f0a9ce2.md) | VALID | 待独立审查 |
| 13 | typedef_callback | [048566dac5fc](13_048566dac5fcde36e8c1d7e70ae6171fad8b91a1be164bbd47a21d2f779ce457.md) | VALID | 待独立审查 |
| 14 | typedef_callback | [0a0f311254df](14_0a0f311254df97c2473d8802783845ab3ba22d536c733787d9eb66a1fa498133.md) | VALID | 待独立审查 |
| 15 | typedef_callback | [117ce5440cb4](15_117ce5440cb4484ae83d7e15fa56c3e5f62c39e405f0a96042a1ad0ffb8b3eb1.md) | INVALID_OUTPUT | 待独立审查 |

请核查自由文本及理由，不要仅因为分类与输入规则一致就认可语义能力。固定前提、严格校验和常量输出本身会提高一致率。未知不是低分。源码链接和SHA在各样例source_trace内，节点只是一份哈希绑定的既有AST投影，未宣称重新完成全程序分析。

independent_review.template.json 中 reviewer为空、reviewed=false，逐项结论留空。辅助分析、执行代理的解释检查和用户本人独立审查是不同证据。本模板不授予任何正式特征冻结、先验拟合或在线奖励资格。
