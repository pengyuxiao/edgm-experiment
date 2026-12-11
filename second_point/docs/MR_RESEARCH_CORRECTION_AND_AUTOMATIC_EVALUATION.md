# 研究方向纠偏与自动诊断评价

本轮把正常诊断的记录从人工签署中解耦，将新的三态判定接到现有 MR V2 回执接口。用 38 条冻结真实编译回执验证了处理流程，另以 9 条独立标识的人工诊断文本验证差异处理。策略审查保留所有历史编号，明确局部教学规则、待研究跨节点关系和已有实证的区别。新研究验证覆盖三个未实现候选的合法语义关系，没有生成负例或发起新的编译批次。

## EIDETIC 的机制与可复用部分

已阅读会议页所链接的 12 页 EIDETIC 作者预印本。§III-B 报告 63 条语义变异算子，按类型关系、绑定约束、转换、上下文规则组织，表 I 列举八个代表项。§III-C 的 MAB 以算子为臂，使用 Thompson Sampling 和基于代码嵌入的归档多样性反馈。§III-D 将诊断归一为严重性、源位置和类别，检测同一行类别兼容性。§IV-E 把疑似差异归并为根因并人工归约，正常样本走自动比较。预印本及其代表表无法逐项映射全部 63 个算子。当前 Git 树中有 **56 个可定位的变异器实现文件**，逐文件对应 8R 审计。论文数量是算子口径，文件数是源码口径，二者没有可证的一一映射。 [作者预印本](https://zhihaoxu1325.github.io/docs/EIDETIC_ICSME.pdf) · [会议页](https://conf.researchr.org/details/icsme-2026/icsme-2026-papers/44/Detecting-Error-Diagnostic-Defects-in-C-Compiler-via-Invalid-Program-Mutation) · [8R 实现清单](../evidence/stage8r/legacy_mutator_audit.csv)

第一研究点的 `48_compile_diff_errors_norm.py` 与 `83_compile_diff_opt_errors_norm.py` 分别用在跨编译器和优化级别对照。它们从 GCC JSON、Clang SARIF/JSON 提取诊断，通过编译器别关键字和正则归一化类别。仓库的 `same_errors_doctor()` 检查首个错误行，再检查较小行集合在较大集合中的类别交集，`unknown` 可通配，未以物理列作门槛。这一实现针对差分任务有明确用途。第二研究点复用成熟分层思路，以及仓库已完成的规范化、物理坐标运输、严格比较和显式事实核验模块。其独立 Oracle 为每个病例提供预期语义事实和位置，跨工具一致性可以作为附加观测。保留规范和项目两种判断。 [旧类别映射](../../scripts/48_compile_diff_errors_norm.py#L152) · [旧比较逻辑](../../scripts/48_compile_diff_errors_norm.py#L327) · [优化级别比较](../../scripts/83_compile_diff_opt_errors_norm.py#L314) · [第二研究点解析器](../src/edgm_second/diagnostic_parser.py)

## 策略库的取舍与实际覆盖

[统一矩阵](MR_RESEARCH_CORRECTION_MATRIX.csv) 包含 60 条历史 MR、24 条 V2 规范及 56 条可核实的 EIDETIC 源码记录。8 条已实现规则标在 24 条内部。矩阵把规范依据、实际实现、原生依赖、跨库近邻、适用限制及研究角色分开。有交叉引用的条目共享类型查询、作用域或规则族，关系机制仍以独立证明对象区分。

- 历史 V1 有 52 条曾可执行，其中 49 条固定核心配方。全 60 条中是 57 条固定核心及 3 条受限原生实现。外围载体和变量名变化不增加独立关系。固定配方继续承担回归基线，归档结果保持原样。
- V2-01 有 225 个原生声明与 24 件历史动作，V2-07 有种子绑定合法关系及 3 个真实试点，V2-08 的种子绑定证据只覆盖合法侧。V2-02 至 V2-05 尚无合格原生动作。重复扫描既有 310 个被拒位置无法解决单返回、孤立聚合和单形参等实现限制。
- **重复和过窄情况。** MR52–54 归入同一原子说明符约束族，MR55/56 共享 restrict 规则但保留不同适用前提。V2-05 是字段局部宽度规则，可做目标位宽回归。V2-06 和 V2-12 共用真实字段身份，各有尺寸和取址约束。V2-07、V2-15、V2-17 可共用常量表达式分析，但各自目标语境的义务应独立。数组运行时越界、历史源码接受和编译器扩展严重性不能直接定义强制 error。
- **标准义务缺口。** V2-10 保持待厘清，返回表达式的赋值转换语义尚不能一概提升为要求诊断的约束。若只以 error/fatal 评价，历史隔离项的扩展行为与精确位置仍需要单独核实。标准最低诊断义务继续依照 C11 §5.1.1.3。
- **有实质研究价值的后续覆盖。** 优先验证同一对象的数组重声明、同一 switch 的 case 值、跨声明线程存储，以及真实多参数原型中的单位置转换。三份固定合法教学夹具已分别证明 V2-11 同一实体的两个常量界和实际引用、V2-14 相同值在不同 switch 内合法而同一 switch 内冲突，以及 V2-22 同一实体两份写出 `_Thread_local` 的声明。抽象改变后得到不兼容界、同 switch 碰撞和说明符缺失；未物化或运行负例。当前完整源码变换仍为 8 条。 [合法夹具、类型与绑定结果](../evidence/mr_v2_correction/legal_relations.json) · [V2-01 至 V2-08 适用性证据](MR_V2_COMPREHENSIVE_RESEARCH_EVALUATION.md) · [N1570](https://www.sigbus.info/n1570)

## 自动记录与评价

新接口 `mr_v2.integration.evaluate_observation()` 在已绑定的 Oracle 和实际源字节上复用 `inspect_observation()`，把旧解析、精确比较及内容检查组合成一次自动判定。结构化输出包含 severity、category、line、column、message、物理字节位置及可验证事实。既有历史比较器和回执结构保持原样。 `eligibility.assess_automatic()` 的入场分支继续检查来源、静态证明、影响边界、封存 Oracle、合法对照和已批准的实验协议。观测分支只核对动作绑定并记录自动结果，不再进入旧的事后签署和奖励链。历史 API 留给归档重放，自动记录永远不产生真实正反馈。 [实现入口](../src/edgm_second/mr_v2/integration.py) · [三态评价](../src/edgm_second/diagnostic_evaluation.py) · [两条资格路径](../src/edgm_second/mr_v2/eligibility.py)

| 判定 | 条件与后续 |
|---|---|
| MATCH | 有效回执满足严格合同，已评价内容没有矛盾或未决事实。自动记录。标准未要求的未明示内容保留缺项。 |
| MISMATCH | 可分类、可定位的合同差异，或可归因的明确语义事实错误。合法退出却缺目标 error/fatal 也属于项目差异。记录为疑似异常，复核是否来自真实诊断问题、位置政策或恢复策略。 |
| UNKNOWN | 工具/Oracle 失败、类别未校准、坐标不明、匹配歧义、无法解释的非零退出或内容不足。自动留档，纳入可评价覆盖率；只为重要边界或方法改进抽样。 |

规范层只报告已观察到的最低诊断义务、Oracle 无该义务或 UNKNOWN。记录到 warning 即可能满足规范层；项目匹配仍只看 error/fatal。启用 `-w` 时看不到诊断不足以证明编译器违反规范。V2-06 按原冻结坐标仍是两条项目位置差异，原始记录及影子模型均保持原样。 [C11 N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)

| 数据来源 | MATCH | MISMATCH | UNKNOWN |
|---|---:|---:|---:|
| V2-07 既有真实试点回执 | 6 | 0 | 0 |
| 8 条历史配对夹具的实际回执，含双方 P0/P1 共 32 条 | 29 | 2 | 1 |
| 教学诊断文本，含内容错误、类别错误、位置偏移和缺失 | 1 | 4 | 4 |

历史夹具的两项差异均为 V2-06；一项 UNKNOWN 为 V2-08 GCC 的类型陈述。新标签单列，冻结历史结果没有改写。教学夹具 **S04** 在类别和位置都匹配时仍判内容不符；**S05** 在确认正常退出且无消息时判项目诊断缺失，标准层仍 UNKNOWN；**S06–S09** 的不确定性没有记为匹配。没有因此确认缺陷，也没有要求每条正常样本人工审核。盲审用于论文的独立准确率抽样；疑似缺陷复核用于定性真实根因，两者分开。 [逐条评价证据](../evidence/mr_v2_correction/automatic_results.json) · [可选独立盲审表](MR_V2_COMPREHENSIVE_BLIND_REVIEW_CN.md)

## 学习与论文取证

EIDETIC 的臂是 MR 或变异算子。第二研究点的动作绑定原种子、MR 版本和物理 AST 位置，上下文来自独立确定的类型、声明及使用角色。V2-01 有真实特征投影，但三件 V2-07 的回执对应三个源身份、仅 **一个**语义签名，不能用于跨 MR 的公平比较。本轮只重验一次手算参数更新与既有 D/E/R 分支，从 (x=(1,0),D=1) 得 (A=\mathrm{diag}(2,1),b=(1,0),\theta=(.5,0))，没有重复系统模拟。自动匹配是正常的可用评价观测，证据可靠性属于资格约束，结构新颖性单列，最终效果按真实独立根因评价。历史生产奖励定义未改，准备性和教学数据都隔离。 [LinUCB](../src/edgm_second/linucb.py) · [既有奖励](../src/edgm_second/joint_reward.py)

后续对照共享版本化候选池、同预算及随机种子，比较 Uniform、MR Beta-Thompson、仅 MR 特征 LinUCB、完整上下文 LinUCB。覆盖和工具成本与经确认缺陷率分列。LLM 与纯 Contextual Bandit 单独消融，使用同一数据与预算并记录新增证据、冗余、排序变化、独立核验和成本。输出超时或无法绑定时回到静态证据；模型和提示变更单独版本化。LLM 不修改 Oracle 或人工缺陷裁决，本轮没有调用。 [辅助接口](../src/edgm_second/mr_v2/advisory.py)

真正需人工参与的是高价值疑似缺陷的根因确认、论文所需的独立审查抽样，以及下一批真实实验的整体范围和预算。这些条件不阻塞现有匹配样本归档。下一份代表性真实动作集应覆盖多个已证规则和程序上下文，再比较决策方法与真实缺陷收益。

## 复现

```bash
audit=$(mktemp -d)
PYTHONPATH=second_point/src python3 second_point/scripts/build_mr_research_crosswalk.py "$audit/matrix.csv"
PYTHONPATH=second_point/src python3 second_point/scripts/verify_mr_candidate_relations.py "$audit/legal_relations.json"
PYTHONPATH=second_point/src python3 second_point/scripts/evaluate_mr_v2_correction.py "$audit/automatic_results.json"
```

上述复现只读取冻结证据或解析固定合法教材源码。[回归日志](../evidence/mr_v2_correction/regression.txt)
