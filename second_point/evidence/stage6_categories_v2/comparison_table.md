# 固定15项新旧对照

旧分数依次为四项复杂度及prior_priority；新版是类别，不作数值升降比较。失败主响应不可被重复结果替代。

| # | 样例 | 旧五项分数 | 新主响应及类别 | 重复有效数 | 核对重点 |
|---|---|---|---|---|---|
| 1 | [07ceed974b37](human_review/01_07ceed974b37f4bdc0b088ba0bcaef7c2102acec4a7b533e4e720b4613cded1a.md) | 2/3/2/1/3 | aggregate_assignment_requires_modifiable_lvalue; single_multilevel_type_chain; single_target | 2/2 | INFERRED_PATH_NOT_LITERAL_STORED_EDGE_SEQUENCE |
| 2 | [08044f419163](human_review/02_08044f419163c2104edd5fb26d16f085db538c9abb0ee1a0c8dcb6a1449839ed.md) | 2/2/2/1/3 | aggregate_assignment_requires_modifiable_lvalue; single_multilevel_type_chain; single_target | 2/2 | NO_ADDITIONAL_ISSUE_IDENTIFIED_IN_THIS_LIMITED_EXECUTOR_PASS |
| 3 | [08f4f93ccc43](human_review/03_08f4f93ccc43f3783d59606c505b9059de0bb76f9e2d631bcfa2d9692bb15d99.md) | 2/2/1/0/2 | aggregate_assignment_requires_modifiable_lvalue; single_multilevel_type_chain; single_target | 0/2 | NO_ADDITIONAL_ISSUE_IDENTIFIED_IN_THIS_LIMITED_EXECUTOR_PASS |
| 4 | [0265d3f203a4](human_review/04_0265d3f203a4182959cb2fa8bfd1e1d803af4bf460e63bebb8a33fcbbfe9309e.md) | 2/2/2/0/3 | aggregate_assignment_requires_modifiable_lvalue; single_multilevel_type_chain; single_target | 2/2 | NO_ADDITIONAL_ISSUE_IDENTIFIED_IN_THIS_LIMITED_EXECUTOR_PASS |
| 5 | [03471467da08](human_review/05_03471467da088a5466a9316b4f20c9f463befe31c7468e2fc4f8ebe591213fb9.md) | 2/3/2/1/3 | 不可用，保留全部拒绝尝试 | 0/2 | NO_USABLE_PRIMARY |
| 6 | [0499b6dc8615](human_review/06_0499b6dc8615ee66812e09d3dd6228f8bb59fbc54dc1e9f389470e8ff15835f2.md) | 2/2/2/1/3 | 不可用，保留全部拒绝尝试 | 2/2 | NO_USABLE_PRIMARY |
| 7 | [00d10cfd7ba6](human_review/07_00d10cfd7ba6025b99c6a5239aa7a090e58b6764ca6014d8ce90186d1b1bfc64.md) | 2/3/2/1/3 | 不可用，保留全部拒绝尝试 | 1/2 | NO_USABLE_PRIMARY |
| 8 | [07fefbc734be](human_review/08_07fefbc734bef77eff2f4d1a4bbc0af0f4e1a63f3d67bd776fc78e03395a26f5.md) | 2/2/2/1/3 | 不可用，保留全部拒绝尝试 | 0/2 | NO_USABLE_PRIMARY |
| 9 | [08e2ceb62d22](human_review/09_08e2ceb62d222c7d87b2824fa0019e0bd6ff595bb9371c32b1d3e67854c6b2b8.md) | 2/2/2/1/3 | address_of_bitfield; single_declaration_use_edge; multiple_targets_same_root | 0/2 | NO_ADDITIONAL_ISSUE_IDENTIFIED_IN_THIS_LIMITED_EXECUTOR_PASS |
| 10 | [007ddc3e61cc](human_review/10_007ddc3e61cc2be74c495551aef441cdf706f5435939f71dc844d261cc45547f.md) | 2/2/2/0/2 | address_of_bitfield; single_declaration_use_edge; single_target | 2/2 | SCOPE_WORDING_REQUIRES_REVIEW |
| 11 | [0128da2d09a9](human_review/11_0128da2d09a9456cad84cd6dd31f79745182336c195a56cedc08448239d63f00.md) | 2/2/2/1/3 | address_of_bitfield; single_declaration_use_edge; single_target | 2/2 | BOUNDED_CONTROL_STATEMENT_REQUIRES_REVIEW |
| 12 | [034f0d940390](human_review/12_034f0d9403904602ba428ad9421b99aaad0194fa1aa9c61181ec20d76f0a9ce2.md) | 2/2/2/0/3 | address_of_bitfield; single_declaration_use_edge; single_target | 2/2 | NO_ADDITIONAL_ISSUE_IDENTIFIED_IN_THIS_LIMITED_EXECUTOR_PASS |
| 13 | [048566dac5fc](human_review/13_048566dac5fcde36e8c1d7e70ae6171fad8b91a1be164bbd47a21d2f779ce457.md) | 3/3/2/1/3 | incompatible_canonical_record_argument; single_multilevel_type_chain; single_target | 2/2 | PLANNED_MUTATION_PHASE_WORDING_REQUIRES_REVIEW |
| 14 | [0a0f311254df](human_review/14_0a0f311254df97c2473d8802783845ab3ba22d536c733787d9eb66a1fa498133.md) | 3/3/2/1/3 | incompatible_canonical_record_argument; single_multilevel_type_chain; single_target | 2/2 | SOURCE_ANCHOR_MISMATCH |
| 15 | [117ce5440cb4](human_review/15_117ce5440cb4484ae83d7e15fa56c3e5f62c39e405f0a96042a1ad0ffb8b3eb1.md) | 3/3/2/1/3 | 不可用，保留全部拒绝尝试 | 1/2 | NO_USABLE_PRIMARY |
