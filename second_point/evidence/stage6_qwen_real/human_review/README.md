# 阶段6真实响应：15项固定抽样独立审查

当前未通过人审，不拟合先验、不冻结候选池、不启动C/D实验。请先阅读 [原定评分规则](../scoring_rubric.json) 和 [质量分析](../llm_feature_analysis.json)。

评分顺序：constraint_interaction, diagnostic_attribution_complexity, semantic_context_interaction, diagnostic_recovery_complexity, prior_priority。每族按action_id排序取前三项，未按模型结果挑选。

| 序号 | 结构族 | 材料 | 五项模型分数 | 人审 |
|---|---|---|---|---|
| 1 | aggregate_direct | [07ceed974b37](01_07ceed974b37f4bdc0b088ba0bcaef7c2102acec4a7b533e4e720b4613cded1a.md) | 2 / 3 / 2 / 1 / 3 | 待独立审查 |
| 2 | aggregate_direct | [08044f419163](02_08044f419163c2104edd5fb26d16f085db538c9abb0ee1a0c8dcb6a1449839ed.md) | 2 / 2 / 2 / 1 / 3 | 待独立审查 |
| 3 | aggregate_direct | [08f4f93ccc43](03_08f4f93ccc43f3783d59606c505b9059de0bb76f9e2d631bcfa2d9692bb15d99.md) | 2 / 2 / 1 / 0 / 2 | 待独立审查 |
| 4 | aggregate_nested | [0265d3f203a4](04_0265d3f203a4182959cb2fa8bfd1e1d803af4bf460e63bebb8a33fcbbfe9309e.md) | 2 / 2 / 2 / 0 / 3 | 待独立审查 |
| 5 | aggregate_nested | [03471467da08](05_03471467da088a5466a9316b4f20c9f463befe31c7468e2fc4f8ebe591213fb9.md) | 2 / 3 / 2 / 1 / 3 | 待独立审查 |
| 6 | aggregate_nested | [0499b6dc8615](06_0499b6dc8615ee66812e09d3dd6228f8bb59fbc54dc1e9f389470e8ff15835f2.md) | 2 / 2 / 2 / 1 / 3 | 待独立审查 |
| 7 | nested_two_addresses | [00d10cfd7ba6](07_00d10cfd7ba6025b99c6a5239aa7a090e58b6764ca6014d8ce90186d1b1bfc64.md) | 2 / 3 / 2 / 1 / 3 | 待独立审查 |
| 8 | nested_two_addresses | [07fefbc734be](08_07fefbc734bef77eff2f4d1a4bbc0af0f4e1a63f3d67bd776fc78e03395a26f5.md) | 2 / 2 / 2 / 1 / 3 | 待独立审查 |
| 9 | nested_two_addresses | [08e2ceb62d22](09_08e2ceb62d222c7d87b2824fa0019e0bd6ff595bb9371c32b1d3e67854c6b2b8.md) | 2 / 2 / 2 / 1 / 3 | 待独立审查 |
| 10 | split_pointer | [007ddc3e61cc](10_007ddc3e61cc2be74c495551aef441cdf706f5435939f71dc844d261cc45547f.md) | 2 / 2 / 2 / 0 / 2 | 待独立审查 |
| 11 | split_pointer | [0128da2d09a9](11_0128da2d09a9456cad84cd6dd31f79745182336c195a56cedc08448239d63f00.md) | 2 / 2 / 2 / 1 / 3 | 待独立审查 |
| 12 | split_pointer | [034f0d940390](12_034f0d9403904602ba428ad9421b99aaad0194fa1aa9c61181ec20d76f0a9ce2.md) | 2 / 2 / 2 / 0 / 3 | 待独立审查 |
| 13 | typedef_callback | [048566dac5fc](13_048566dac5fcde36e8c1d7e70ae6171fad8b91a1be164bbd47a21d2f779ce457.md) | 3 / 3 / 2 / 1 / 3 | 待独立审查 |
| 14 | typedef_callback | [0a0f311254df](14_0a0f311254df97c2473d8802783845ab3ba22d536c733787d9eb66a1fa498133.md) | 3 / 3 / 2 / 1 / 3 | 待独立审查 |
| 15 | typedef_callback | [117ce5440cb4](15_117ce5440cb4484ae83d7e15fa56c3e5f62c39e405f0a96042a1ad0ffb8b3eb1.md) | 3 / 3 / 2 / 1 / 3 | 待独立审查 |

请复制 semantic_review.template.json 为 semantic_review.json，由你本人填写 reviewer、每项 analysis 和 verdict。仅确实支持的启发式解释可标 SUPPORTED_HEURISTIC；如不支持或无法判断，请直接记录，不要为通过门控而更改结论。全部15项支持且审查完成后才可设 reviewed=true。

included_fields 必须由审查人明确选择，候选字段按以下固定顺序：constraint_interaction, diagnostic_attribution_complexity, semantic_context_interaction, diagnostic_recovery_complexity。常量或与AST精确重复的字段不能保留；相关性本身不证明语义独立。空列表故意不能通过冻结。

此表不预填任何认可结论。优先级不进入融合向量；最终维度为44+获准字段数。若有不支持结论，先记录实质问题，当前合同拒绝冻结。
