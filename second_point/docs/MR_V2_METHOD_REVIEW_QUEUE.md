# MR V2 独立人工裁决清单

以下记录等待独立研究者确认。请逐件给出标准条款、影响范围、实际诊断对象、具体理由及审核身份。局部静态核对与自动结果已独立保存。

| 待审对象 | 合法与负例 | 需要裁决的问题 |
|---|---|---|
| V2-01 · f6788fd960cf467aae35 | [P0](../evidence/stage9a5/actions/f6788fd960cf467aae35/P0.c) · [P1](../evidence/stage9a5/actions/f6788fd960cf467aae35/P1.c) · [冻结 Oracle](../evidence/stage9a5/actions/f6788fd960cf467aae35/Oracle.json) · [原始回执](../evidence/stage9a5/actions/f6788fd960cf467aae35/receipts.json) | §6.5.2.1p1。检查最后一级下标、父运算及额外错误恢复。核对共享根因及是否还有未覆盖的引用 |
| V2-01 · b8df246b735acc693c79 | [P0](../evidence/stage9a5/actions/b8df246b735acc693c79/P0.c) · [P1](../evidence/stage9a5/actions/b8df246b735acc693c79/P1.c) · [冻结 Oracle](../evidence/stage9a5/actions/b8df246b735acc693c79/Oracle.json) · [原始回执](../evidence/stage9a5/actions/b8df246b735acc693c79/receipts.json) | 最后一级下标处于复合赋值。区分根约束与复合赋值的依赖性错误，核对独立影响闭合 |
| V2-01 · 7b190bb7bce663e8a96d | [P0](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/P0.c) · [P1](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/P1.c) · [冻结 Oracle](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/Oracle.json) · [原始回执](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/receipts.json) | 两个目标共享数组声明。检查调用方语义与恢复附带诊断，说明哪些位置可归到同一根因 |
| V2-06 · 项目精确位置 | [合法源码](../evidence/stage9c/MR37/control.c) · [变体](../evidence/mr_v2_integration/V2-06.c) · [坐标与原始消息](../evidence/mr_v2_native_eligibility/v2_06_location_review.json) | §6.5.3.4p1。独立判断运算符、完整操作数起点和字段位置的语义角色，决定影子模型能否申请新协议。旧结果保留 |
| V2-08 · 内容 UNKNOWN | [合法源码](../evidence/stage9c/MR22/control.c) · [变体](../evidence/mr_v2_integration/V2-08.c) · [实际回执](../evidence/mr_v2_integration/observations.json) | §6.5.1.1p2。验证两种类型拼写的标准等价与原消息所陈述的具体事实，维持旧自动结论 |

审阅三条原生动作若都通过，也需另行批准正式候选池、冻结特征和预算。三个补充程序需要独立判断合法结构的研究价值，并在任何 P1 比较之前冻结新评价目标。 [逐动作证据](../evidence/mr_v2_method/native_header_probes.json) · [补充见证](../evidence/mr_v2_method/augmentation_results.json)
