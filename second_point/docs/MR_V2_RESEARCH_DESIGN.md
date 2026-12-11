# 第二研究点新版 MR 体系设计

论文目标是检测真实的 C 编译器 error diagnostic defects。C11 语义覆盖用于衡量输入机会，编译器诊断差异用于筛出待核实事件，最终效果按独立确认的新缺陷根因、发现时间和成本评价。正常的 error、仅违反项目位置合同、警告策略差异、历史公开问题与人工夹具分别记录。保留 Contextual Bandit 的位置及策略联合选择、LLM 辅助分析和独立 Oracle。

本轮形成 **24 个带唯一版本编号的设计候选**，其中 **8 个局部规则模块**完成成对验证，15 个仅有规范，1 个仍需厘清标准诊断义务。**新版正式执行资格为 0**。24 个编号用于管理设计责任，其中一些包含须独立验证的多个模式，不能把编号数量当作精确独立机制数。历史 V1 的 60 条规范、52 条具有历史执行资格的路径、其中 49 条固定核心实现及原始证据均保留。10,325 个历史不同测试源码未带来经过确认的新诊断缺陷。固定核心限制了已观察到的语义变化，现有对照不能确定零结果的唯一原因。 [新版规范](MR_V2_SPECIFICATION_MATRIX.csv) · [新旧对应](MR_V2_LEGACY_CROSSWALK.csv) · [8R 实现与结果](STAGE8R_MUTATOR_AND_DIAGNOSTIC_CROSS_AUDIT.md) · [历史结果与证据范围](STAGE11_METHOD_VALIDITY_AND_RESEARCH_DECISION.md)

## 文献与本项目采用的设计

读取项目内原始与修订版两份《蜕变策略》工作簿及用户列出的 8R、规范修订、9B 收尾、阶段 10、合法语料和论文方案。查看了第一研究点实际变异器和 8R 的逐实现审计。通过工作区、Git 文件历史与可读的本地资料目录查找，未找到《变异策略1125.xlsx》及《C 编译器 Error Diagnostic Defect 的非法程序生成与变异策略：文献调研与可实施方案.pdf》。第一研究点部分以源码和已存 8R 分析为依据。以下条目归因于对应论文，本文的规则拆分、独立证明和实验资格是项目设计。缺失调研报告内的推导建议未用于此稿。

| 来源 | 可核实的原方法 | 本项目采用的判断 |
|---|---|---|
| CERTest | 出版方摘要描述对种子迭代施加变异配置、furthest-first 代表性选择，以及对错误恢复诊断做差分 | 借鉴同一原程序上的语义场景多样性和恢复结果分账。公开摘要未给出完整 mutator 定义，本报告未核验该清单。独立 C11 约束及项目诊断合同由本项目定义。 [IEEE](https://ieeexplore.ieee.org/abstract/document/10794601) |
| DIPROM | 对种子的 AST 实施多样性引导变异，构建对 warning 敏感的程序并差分 | 可借鉴结构多样性和控制失真来源的方法。warning 的诊断义务和标签不折算成本项目 error 正例。 [IEEE](https://ieeexplore.ieee.org/abstract/document/9566830) |
| Breaking Parsers | 依据语法进行词元或产生式变异以构造确定的语法错误 | 适合作为基础语法回归设计参照。主 MR 关注真实声明、类型、作用域和语义依赖。 [论文](https://doi.org/10.1145/3357766.3359542) |
| EMI | 对给定输入保持观测语义等价，用变体考察优化器 | 借鉴明确陈述保持条件和独立对照。合法—非法邻接属于 C11 约束转换，不能套用运行输出等价作为诊断真值。 [作者论文](https://www.cs.ucdavis.edu/~su/publications/emi.pdf) |
| CsmithEdge | 减少部分过度保守的安全包装，扩大编译器测试触及的结构 | 作为合法输入来源，把生成配置和实际语义机会单列。运行期 UB 控制与静态强制诊断各有适用前提。 [作者论文](https://www.doc.ic.ac.uk/~afd/papers/2020/ASE.pdf) |
| C4 | 小并发程序的模型可允许结果作基准，通过保持 Oracle 的扩展扩大覆盖 | 借鉴保持独立证据和补足主要生成器缺失的机制。C4 的并发运行 oracle 不能替代 C11 原子类型说明符的静态规则。 [Wiley](https://onlinelibrary.wiley.com/doi/full/10.1002/stvr.1812) |
| CCOFT | 对 C++ 做语法变异并比较前端复杂输出 | 借鉴结构与观测分离。C++ 语法及约束不可直接移作 C11 真值。 [作者版](https://haoxintu.github.io/files/tr-2022-draft.pdf) |
| A Survey of Compiler Testing | 区分测试输入构造、Oracle、执行及缺陷结果处理 | 据此分别报告结构触达、语义证明、诊断观测及确认根因，避免用前一级数量推断后一级效果。 [作者版](https://software-lab.org/publications/csur2019_compiler_testing.pdf) |

N1570 §5.1.1.3 的最低义务是对含语法或约束违反的翻译单元至少给出一条诊断。标准没有规定必须拒绝、必须为 error/fatal、每目标各一条或唯一 caret。项目继续使用 error/fatal、精确物理位置及原始诊断；类别、位置、明示内容分别输出，保留 UNKNOWN 和 NOT_EXPRESSED。仅运行期 UB、实现定义选择与 warning 差异不直接转为真实 error diagnostic defect。 [WG14 N1570](https://www.sigbus.info/n1570#5.1.1.3) · [现行诊断合同](STAGE10_UNIFIED_EXECUTION_AND_EVALUATION_READINESS.md)

## 策略选择与第一研究点的关系

- **复用真实输入驱动。** 二元变异器取得实际左右操作数、规范类型及运算符，按浮点、指针等分派，部分模式保留原操作数。记录字面量回退应单列固定载荷。转换实现区分初始化、赋值、返回和条件，最佳努力取得的函数类型和启发式子节点仅用于候选。新版独立证明该上下文的转换前提及约束性质。 [二元路径](../../src/edgm/mutators/binary_op_incompatible_adv.py#L281) · [转换路径](../../src/edgm/mutators/implicit_conv_poison_adv.py#L216)
- **复用声明到真实用点的思路。** 历史字段入口确实遍历 AST，但用记录名与成员名拼键。数组入口按词法范围、名字及二维下标计数分派，可能把改变内层界后的合法表达式当作应拒绝。新版要求 canonical 声明、原 AST 使用、合法对照、影响范围及类型推导分开证明。 [字段用点](../../src/edgm/mutators/field_delete.py#L13) · [数组入口](../../src/edgm/mutators/array_to_pointer_keep_subscript_adv.py#L397) · [公共成员查询](../src/edgm_second/aggregate_analysis.py#L106)
- **保留来源和归因。** 历史链式执行保存种子、臂、尝试与输出，链级症状无法直接归入单臂。新版要求独立的合法和违规对照、编译前冻结编辑与 Oracle、物理源码映射、根因到使用点的证据。固定配方作为回归。按对象逐项证实的原生关系单列。 [历史来源日志](../../scripts/70_multi_mutate_one.py#L46) · [既有见证重放](../src/edgm_second/stage7_mr.py#L233)

矩阵按实际约束及证明责任选入函数/类型、数组/指针、声明/作用域、聚合、表达式转换、ICE 和 C11 特性。旧 MR59 的取址和 sizeof 是两个规则，保留同一声明根因。旧 MR60 保留组合回归。泛型关联表合法性与合法表上的匹配丢失分别计；同一规则族内的类型、作用域及操作数模式也单列证明和回执。基础语法破坏、未知严重性边界和未能独立隔离的组合保留为回归或待复核，不进入首批原生主池。V2-10 保留返回转换研究问题，6.8.6.4p1 的明确约束与 p3 的语义规定须分证，不能把所有转换异常标成强制诊断。 [逐规则证明义务](MR_V2_SPECIFICATION_MATRIX.csv) · [历史映射与处置](MR_V2_LEGACY_CROSSWALK.csv)

## 正式实验的资格与学习接口

每个正式动作由原始种子、真实 AST 位置、策略版本和可复验证据绑定。流程先确定真实类别、作用域、类型和引用，然后核对主文件物理编辑范围、连带影响、合法邻接及独立预期。在目标编译结果可见前冻结源码摘要、编辑映射、相关位点、共享根因和独立预期；无充分事实则拒绝并记录原因。随后分别比较实际与 Oracle、跨厂商、跨版本及同构建优化等级的诊断。纯前端与对象文件编译分别评价。稳定差异经排除 Oracle、类别解析、位置、扩展及恢复行为解释后，再由独立研究者确认内容与根因。满足既有生产奖励资格的证据方可产生 D，历史数据和奖励公式保留。 [现行证据屏障](../src/edgm_second/unified_execution.py#L37) · [反馈资格](../src/edgm_second/joint_reward.py#L8)

LinUCB 可接收有绑定身份及签名的候选，但历史注册表、85 维编码的策略类别与出处字段、LLM 输入的策略字典均不认识 V2 编号。正式接入须先有独立版本的动作和证据适配、受控特征词表、保持公平预算的比较、候选池冻结及无效动作隔离。可独立计算的上下文包括类型/限定层、声明与引用身份、作用域、操作符、直接用点及目标数量。LLM 可以提出依赖遗漏、替代规则和复杂上下文解释，由静态证据或独立复核验证；其输出不决定 Oracle、盲审标签或真实 D。保留 Uniform、探索对照、LinUCB 与 LLM 消融的方案，效果仍以独立确认缺陷为最终指标。 [动作身份](../src/edgm_second/unified_contract.py#L13) · [7B 上下文编码](../src/edgm_second/stage7b_features.py#L13) · [LinUCB](../src/edgm_second/linucb.py#L108) · [既有 LLM 输入](../src/edgm_second/llm_inputs.py#L19) · [实施验收](MR_V2_IMPLEMENTATION_AND_VALIDATION.md)
