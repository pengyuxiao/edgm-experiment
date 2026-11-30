# 阶段 4：AST 上下文、联合奖励与真实随机基线

基准提交为 `1d16cd281e5965ba2518648b55bcf84469c6960b`；开始时本地与远端 main 一致。
本阶段只新增模块、测试和本报告，冻结的三条 MR、阶段 3 检测器、既有文档和历史证据不改写。
旧 README/设计文档中的“尚无奖励”属于阶段 3 快照，当前状态以本报告为准。

## 实测结果

- 全池 AST 特征 **398/398**，最终 **44 维**；0 提取失败，移除 MR/结构族后仍有 218 种向量。
- 真实随机在线 **100 个不同动作 / 100 个有效反馈**；无效 0，覆盖 **46 个原始种子、54 个语义场景**。
- GCC/Clang 各 100 次 P1 观测全部 NORMAL，各识别 127 / 127 个精确目标 error；100 个 P0 双编译返回码均为 0。
- 本 100 轮共 200 次 P0 和 200 次 P1 编译，无额外稳定性复核；崩溃、超时、生成/Oracle/解析失败、额外 error 和诊断异常均为 0。
- **D 全部为 0，可信异常模式 0，确认新缺陷 0**。累计 R 完全来自 0.2×E；不能由此声称已证明缺陷发现能力。
- 原有 169 项 + 新增 23 项，**192/192 通过**；10699 个保护文件/路径核对无变化。

| 原始奖励分量 | 最小 | 最大 | 均值 | 累积 |
|---|---:|---:|---:|---:|
| defect_reward | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| exploration_reward | 0.267261242 | 1.000000000 | 0.773307549 | 77.330754945 |
| joint_reward | 0.053452248 | 0.200000000 | 0.154661510 | 15.466150989 |

MR 分布：`{"MR_MEMBER_CONST_AGGREGATE_WRITE": 36, "MR_MEMBER_BITFIELD_ADDRESSABILITY": 44, "MR_TYPEDEF_INDIRECT_STRUCT_ARG": 20}`。

结构族分布：`{"aggregate_nested": 18, "split_pointer": 27, "aggregate_direct": 18, "nested_two_addresses": 17, "typedef_callback": 20}`。

E 分布（原值→次数）：`{"1.0": 54, "0.7071067811865475": 13, "0.5773502691896258": 6, "0.5": 5, "0.4472135954999579": 5, "0.4082482904638631": 5, "0.3779644730092272": 2, "0.35355339059327373": 2, "0.3333333333333333": 2, "0.31622776601683794": 2, "0.30151134457776363": 1, "0.2886751345948129": 1, "0.2773500981126146": 1, "0.2672612419124244": 1}`。

运行身份：`stage4-random-220cde16dc5c4cc186e7093ba37d4b3d`；随机种子 20261130，λ=0.8。候选池与 schema/vector SHA 见 manifest，
全部逐轮动作、原始反馈、奖励、曲线数据和独立历史均保存。


## 1. 决策前 AST 特征及证明范围

`context_features.extract(CandidateAction, runtime, source_context=None)` 读取原始 S、实际合法 P0、
S→P0 映射和编译前 `formal_scan.json`。先核对来源哈希与动作绑定，再以种类/字节范围/原文定位原操作、
原读取及参数声明，核对参数引用身份，并在 P0 找到仅替换该读取后的原计算。
字段按声明 USR 定位，地址、整体赋值或回调调用目标从实际 P0 AST 与原扫描证明交叉核对，
不按生成字段名字选址，不读取旧 P1、旧 Oracle、实际诊断、返回码、耗时或奖励。

回调的值路径核验包括实参 typedef 链、形参记录身份、私有回调对象初始化所引用的函数声明、
该对象的唯一使用、当前成员调用、单一纯成员返回及其参数引用。共享记录类型和实际跨函数值传递分别保留为原始事实。
结构体包含边的深度与原操作所在 CompoundStmt 深度分开。完整运行时语义路径长度没有统一证明，
明确保存为 null 并排除出向量，不能用 AST 深度、字节距离或目标数量冒充。
双地址仍指向同一对象；两次相同整体复制可能存在冗余写，原始事实保存 `redundant_same_value_copy_count`，
不宣传为两条不可消去的值路径。原 Csmith 外壳、不同种子与复杂语义机制数量也不等价。

独立性边界是既有合法增强和三条 MR 已证明的受控子集，仍不是完整 C11、全程序无 UB、
任意函数指针/别名或全程序等价验证器。P0 的既有双编译准入、来源映射和 libclang 无 error 检查用于工程绑定；
本阶段选中的 100 个 P0 还会通过阶段 3 入口重新双编译。
特征单元测试禁止 subprocess，并拒绝读取 P1/Oracle/TestFeedback/compilation 文件；五类真实 P0 的 AST 冒烟重提取与已保存向量一致。

## 2. 固定 44 维 schema

版本 `ast-context-v1`，列顺序、每维名称/类型/来源/范围见 [feature_schema.json](../evidence/stage4/feature_schema.json)。
索引从 0 开始：

| 维度 | 内容 | 编码/上限 |
|---|---|---|
| 0–3 | 三种 MR + UNKNOWN | One-hot |
| 4–9 | 五个结构族 + UNKNOWN | One-hot |
| 10–12 | 原参数规范类型 INT、UINT、UNKNOWN | One-hot |
| 13–20 | arithmetic、bitwise、comparison、logical、return_value、function_argument、OTHER、UNKNOWN | One-hot |
| 21–23 | main、ordinary、UNKNOWN | One-hot |
| 24/25 | 原 S 操作 AST 深度/缺失位 | 32 |
| 26/27 | 原 S 内部词法块深度/缺失位 | 8；函数体不算额外块 |
| 28/29 | 原 S 参数声明的实际读取引用数量/缺失位 | 64 |
| 30/31 | 所选 P0 依赖中相关成员引用数/缺失位 | 16 |
| 32/33 | 所选记录/typedef 身份的相关 TypeRef 数/缺失位 | 32 |
| 34/35 | 标量成员/包含路径或 typedef 依赖边深度/缺失位 | 8；并非通用值流路径长度 |
| 36/37 | P0 中独立约束目标表达式数量/缺失位 | 4 |
| 38/39 | 声明与目标是否跨词法块/缺失位 | 布尔 |
| 40/41 | 原读取是否位于 if 条件/缺失位 | 布尔；不将 if 整个子树当条件 |
| 42/43 | 原读取是否位于实际调用实参范围/缺失位 | 布尔 |

数值统一 `min(raw/cap,1)`；缺失时载荷 0、缺失位 1，不能把缺失静默当真实零。
未知类别进入固定 UNKNOWN，不动态扩维。所有值有限且在 [0,1]，固定上限不利用诊断拟合。
原始 ID、哈希、源码坐标仅用于追踪。动态访问历史与静态向量分开。
`append_block` 要求显式维数和版本化扩展 schema；当前没有附加 LLM 维度、虚构分数或 API 调用。

静态质量分析先得到 48 维草案，再在首次真实基线决策前移除两个完全冗余布尔项及其缺失位：
`cross_function_value` 在本池与 typedef_callback 标签重合，`in_return` 与 return_value 操作类别重合；
两项实际 AST 事实仍保留在 raw_facts。cross_statement 为常量、cross_function_type 与值标志重合，也只存原始事实。
草案证据以 `initial_feature_*` 保存，最终向量/schema 与决策前完成时间/哈希由
[feature_predecision_boundary.json](../evidence/stage4/feature_predecision_boundary.json) 冻结，运行 manifest 再绑定这些哈希。

## 3. 全池质量结果

全部 398/398 成功、0 提取失败、0 原始缺失、0 UNKNOWN，最终 44 维，15 个语义字段。
其中 17 个常量维度全部是保留的 UNKNOWN/未出现的固定操作类别或缺失指示位，保留是为明确未知与缺失合同；
不把它们当作额外的区分能力。剩余 MR=typedef 与 family=typedef_callback 的重复列属于两个完整固定 One-hot 词表，
不删除词表中的单个类别位；没有再加入由标签直接复制出的派生布尔量。
83 个原 AST 深度超过固定上限 32，其原值完整保存；其他数值字段无截断。将来如需提高上限，应另建 schema，不能改本次运行特征。

| 分组 | 动作数 | 不同向量数（移除 MR/族标签后不变） |
|---|---:|---:|
| 位域 MR | 162 | 92 |
| typedef MR | 74 | 30 |
| const 聚合 MR | 162 | 96 |
| split_pointer | 81 | 46 |
| nested_two_addresses | 81 | 46 |
| typedef_callback | 74 | 30 |
| aggregate_direct | 81 | 48 |
| aggregate_nested | 81 | 48 |

全池有 218 种向量；14 组向量有重复，重复动作超额数 180。移除全部 MR/结构族标签后仍为 218 种，
不是只靠 MR/族区分。144 个原有语义签名中，有 103 个对应一种向量、21 个两种、13 个三种、2 个四种、
4 个五种、1 个六种；差异来自原 AST 深度和声明引用等真实上下文。
本池没有同一向量横跨不同签名的情况，但这只是当前池的观察，不是未来签名无损编码保证。
原操作：比较 229、调用实参 68、按位 46、逻辑 27、返回 28；main 控制上下文 174、普通函数 224；INT 326、UINT 72。
字段全部来源、分布、截断、组内差异与相同向量动作清单见 [feature_analysis.json](../evidence/stage4/feature_analysis.json)。

## 4. D/E/R 与生产资格

规则版本 `joint-reward-v1`；本次 λ=0.8，是工程初值，未调优。

- D = I×(0.2+0.8N)：无可信异常 0；只有已见可信模式 0.2；至少一个新模式 1；一轮多个 error/新模式仍最多 1。
- E = 1/√(1+n)：n 是当前运行、该原有规范化语义签名在本轮前的有效完成次数；同签名不同动作共享次数。
- R = λD+(1−λ)E：保存原始三个分量及 λ，不加入时间、成本、吞吐或主观复杂度分数。

`preview_exploration_reward` 在编译前即可查询。先读取旧访问次数及可信模式集合，消费真实反馈后判资格与新旧，
计算奖励，再更新有效次数/可信模式；内部复现编译只属于该动作证据，不产生新学习轮。
无效反馈的 D/E/R 为 null，不是普通零奖励；保留尝试/失败原因并从本运行可选池移除。
λ=0/1 有测试，越界、NaN、Infinity、布尔等非法参数被拒绝。

生产资格要求 ONLINE_REAL、run/action/seed/P0/MR/语义签名完全绑定、成功生成、Oracle/执行有效及阶段 3 数据资格，
双方观测完整，unknown/未解析、歧义、Oracle/工具问题、崩溃/超时不能变成缺陷奖励。
正常数据仍为有效学习数据，但 I=0。可信正 D 还要求同一异常稳定三次、可接受复核状态，
并提供单独的实质语义复核依据：分析人、分析、精确模式绑定、独立证据文件及 SHA，
明确不是仅严格合同差异。当前反馈本身不足以作该复核时，保守记 `INDEPENDENT_SUBSTANTIVE_REVIEW_REQUIRED`，D=0。
不编辑 TestFeedback 的真实身份/资格字段。自动稳定不等于确认缺陷；模式签名也不等于共同根因。
特别是 caret 不同、部分逐点 error 覆盖不足，不能单凭严格合同差异获得 D，C11 并不规定本工具的唯一定位和每点一条 error。

生产消费前再调用原 `checked_oracle` 纯重放，核对 Oracle/P1 SHA；日志绑定原始 stderr、编译记录与编译前 Oracle 屏障字节。
这是可审查、保守的奖励资格规则，不声称自动判定所有 C11 错误诊断缺陷；正 D 需要独立语义审查入口，
当前真实数据没有这样的正例。

## 5. 历史隔离与恢复

`RewardHistory` 单独管理本 run 的 attempted/succeeded/consumed、有效语义访问、可信模式、失败与 pending。
不预加载阶段 2H/3 异常，调用 `online(..., history=None)`，避免阶段 3 先写模式再判新颖性。
HISTORICAL_REPLAY、SYNTHETIC_FIXTURE 等在生产消费入口直接拒绝；另一个 run 的真实反馈也拒绝。
人工正奖励仅经显式 `REWARD_LOGIC_FIXTURE` harness 测试，永不写入本次 production history/曲线。

BEGIN 在编译前持久化动作/决策/旧计数/预览；COMPLETE 先算奖励再形成事件、之后更新状态。
日志带序号、前哈希、事件哈希，临时写入、fsync、原子替换，驱动用文件锁限制单写者。
恢复会核对 run/规则、全部已引用反馈及证据字节，并重新计算奖励/统计。
重复消费/重复动作被拒绝；已完成动作不重编译；有落盘反馈但未消费时只消费一次；
执行目录已存在却没有反馈时记录 INTERRUPTED_EXECUTION、null 奖励，不默默重跑。
损坏日志/证据失败关闭，不截去损坏尾部冒充成功恢复。派生 JSONL/summary 可由完整日志重建。
测试覆盖以上中断点及配置/运行身份变化、前历史判新颖性与重复复现不加次数。
实际 100 动作日志也进行了恢复验证：未调用 online 编译入口，journal、决策、反馈、奖励、历史及曲线 SHA 全部不变，
见 [production_resume_validation.json](../evidence/stage4/production_resume_validation.json)。

## 6. 无学习的真实 Random 闭环

固定种子 20261130；从原序完整 398 动作集合均匀无放回选择。
每轮从未尝试清单 `rng.randrange(len(available))`，概率依次为 1/398、1/397……；
不按 AST、E、历史诊断或模型收益排序，不降格为仅选 MR 的固定臂。
`SelectionStrategy` 暴露 choose/snapshot/observe；Random.observe 是空操作。
驱动支持 `--pool` 接收后续相同 CandidateAction 合同的新池，不把 398 写死为算法臂数。
本次仍使用冻结池，没有生成新的候选空间。

每轮先存决策及历史状态，再调用未改写的阶段 3 online，重新验证 P0、生成正式 P1/独立 Oracle、
持久化及纯重放 Oracle、运行实际 GCC/Clang、获取 TestFeedback，随后计算奖励并更新历史。
所有阶段保持 GCC 15.1.0、Clang 22.1.0、libclang 18.1.3，`-std=c11 -fsyntax-only -w -I <原 runtime>`，
只比较 error/fatal，精确物理字节锚点，不加 Werror、±1 容忍、unknown 通配或诊断反推 Oracle。

本次是既有输入的 100 次真实在线工程重复，不是 100 个新输入，也不是正式未知缺陷搜索或策略优劣对比。
原始种子覆盖、分布、真实奖励统计见首节和
[random_baseline/summary.json](../evidence/stage4/random_baseline/summary.json)。
每轮 P1、Oracle、diff、P0 准入、完整命令、原始输出和结构化反馈在 round_NNN/execution；不复制已有 P0，按原路径与 SHA 引用。
[decisions.jsonl](../evidence/stage4/random_baseline/decisions.jsonl)、[test_feedback.jsonl](../evidence/stage4/random_baseline/test_feedback.jsonl)、
[rewards.jsonl](../evidence/stage4/random_baseline/rewards.jsonl)、[final_history.json](../evidence/stage4/random_baseline/final_history.json)
与 journal 可逐轮关联。[curves.jsonl](../evidence/stage4/random_baseline/curves.jsonl) 保存原始及累积 D/E/R 曲线数据，
累积 R 不是论文最终核心指标。浮点值保留计算原值，未用人工正例填充真实曲线。

## 7. 测试、保护与复现

基准 169 项通过；最终 192 项通过（新增 23 项），完整日志为
[baseline_all_tests.txt](../evidence/stage4/baseline_all_tests.txt)、[final_all_tests.txt](../evidence/stage4/final_all_tests.txt)。
中间一次测试仍检查已删除的 in_return 编码项，更新为保留布尔字段后通过；中间日志保留，不隐藏失败。
正 D 的正常/新/重复/多模式/无效分支由明确奖励逻辑夹具验证；实际小型在线 C 单元控制与人工正 D、正式 100 动作分开，
未将 Stage 3 人工反馈更改身份后送入生产历史。[reward_validation.json](../evidence/stage4/reward_validation.json) 记录其身份和计算值。
五族真实 P0 的 AST 冒烟、禁止诊断读取和完整驱动中断恢复也包含在测试中。

[readonly_check.json](../evidence/stage4/readonly_check.json) 核对全部初始受控路径（含原先删除项）、50 个 S、
编译器/Python/绑定/libclang/runtime、归档 JSON 的原始 SHA 和既有索引的历史文件：变化为 0。
没有安装/升级环境，第一研究点、冻结 MR、历史 Oracle/反馈保持只读。
保留用户既有 res/测试二进制删除及 backups/，不提交无关文件、锁、缓存和 worker 重复中间文件。

从仓库根运行，先按旧 README 恢复历史归档，保留固定输入/runtime/工具链路径。以下 ROOT 必须为新的空输出根；
已有本阶段根只允许相同设置的 deterministic resume，不能修改已冻结向量/schema/规则：

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
mkdir second_point/evidence/stage4_reproduction
python3 -m edgm_second.context_run batch second_point/evidence/stage4_reproduction
python3 -m edgm_second.stage4_audit seal second_point/evidence/stage4_reproduction
python3 -m edgm_second.random_baseline --root second_point/evidence/stage4_reproduction/random_baseline --budget 100 --seed 20261130 --weight 0.8
python3 -m unittest discover -s second_point/tests -v
```

当前代码直接生成最终 44 维；refine 是本次从编译前 48 维草案收敛的迁移入口，运行开始后拒绝迁移，不必在新复现中调用。
实际命令/退出码见 run_commands.json。stage4_audit audit 用本次保护快照作最终只读及全 online 证据重放，
不是会自动创建他处快照的通用初始化工具。新实验应单独保存其保护快照；不得拿本次快照冒充新实验的起点。
实现文件及补丁见 implementation_manifest.json/implementation.diff。

## 8. 验收结论与停止点

全部 398 个动作获得独立于 P1 诊断的 44 维固定向量，同一 MR/族内部存在真实上下文差异；
D 的新/重复/正常及资格保守规则、编译前 E 预览、原始 D/E/R/λ 保存、先计算后更新、运行隔离与恢复均已实现。
100 个不同动作通过真实统一入口完成，统计边界及零缺陷结果如首节所列；原 169 项保持通过，保护审计通过。

建议在工程接口层面进入阶段 5，但需要另行授权；当前没有真实缺陷正例，不能声称学会缺陷发现、
已证明联合奖励优越或 Random 与 Bandit/LLM 有统计显著差异。
后续应继续隔离工程重复池与正式新候选池，并为真实可信异常建立独立语义审查证据。
E 可直接从历史精确计算，不需要训练其预测模型；本次全部 D=0 时，联合奖励只体现探索，不能替代缺陷目标。

本阶段完成后停止：没有 LinUCB、Thompson、MAB/DQN、LLM、动态 λ 搜索、新 MR 或正式大规模对比实验。
