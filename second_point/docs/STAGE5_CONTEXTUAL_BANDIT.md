# 阶段 5：共享 LinUCB 式 Contextual Bandit

基准为 `9f8c22724b309c9eabadceb7e39e721c9c15bacd`，开始时本地和 GitHub main 一致。
本阶段复用冻结的三 MR、五结构族、398 动作、144 规范化签名及 ast-context-v1 的 44 维特征。
仅新增策略、专用编排/审计及测试，按要求补充 README；没有改写阶段 3/4 执行器、诊断器、奖励规则或 Random 数据。

## 实测验收结果

- 全部 100 个不同动作真实在线完成，100 条有效反馈，100 次模型更新，无效 0。
- GCC、Clang 各 100 次 P1 观测均 NORMAL，各精确识别 140 / 140 个目标 error；100 个 P0 双编译均返回 0。
- D 全为 0，b、θ 在全部前缀中保持零；A 实际累计 100 个 xxᵀ。无额外 error、诊断异常、崩溃、超时或 Oracle/解析失败。
- 模型/全部分数与并列决策重放、独立批量矩阵公式核对、实际零编译恢复通过；原 192 项加 25 项，共 **217/217 测试通过**。
- 11949 个保护路径核对无意外变化（仅 README 是预期修改）。

| 指标 | 阶段 4 Random | 阶段 5 Bandit |
|---|---:|---:|
| 尝试动作 | 100 | 100 |
| 有效反馈 | 100 | 100 |
| 原始种子 | 46 | 28 |
| 语义场景 | 54 | 99 |
| 可信异常模式 | 0 | 0 |
| 确认新缺陷 | 0 | 0 |
| 累计 D | 0.000000000 | 0.000000000 |
| 累计 E | 77.330754945 | 99.707106781 |
| 累计 R | 15.466150989 | 19.941421356 |

本次 Bandit 的语义覆盖较高，但种子覆盖较低。原函数角色分布：`{"random": {"main": 47, "ordinary": 53}, "bandit": {"main": 7, "ordinary": 93}}`。
这只是本次选择分布，不证明一般因果关系或缺陷触发规律。D 均为零，R 的差异完全来自 E，不能由此声称缺陷发现率改善。

Bandit MR 分布：`{"MR_TYPEDEF_INDIRECT_STRUCT_ARG": 14, "MR_MEMBER_BITFIELD_ADDRESSABILITY": 39, "MR_MEMBER_CONST_AGGREGATE_WRITE": 47}`。

Bandit 结构族分布：`{"typedef_callback": 14, "nested_two_addresses": 18, "aggregate_nested": 23, "split_pointer": 21, "aggregate_direct": 24}`。

最终 A 的 trace=739.079101562500，距单位矩阵的 Frobenius 距离=364.994787053546；
完整 44×44 矩阵及 b/θ 见 final_model.json。独立矩阵批量公式最大舍入差 0，线性方程残差 0。
运行身份 `stage5-bandit-707eb4a1541145a7b0bc90bc31e0bb91`，λ=0.8、κ=1、正则化=1、种子=20261130。上述数值不是调优结果。


## 1. 共享参数、数学计算与边界

`linucb.SharedLinearModel` 每次运行只有一个 A、b，全部候选共享 θ，不是三 MR 的 MAB，
也不是 398 个独立参数臂。维度从 schema 取得，单元测试覆盖 1、2、7、44 维，实际运行固定 44 维。
初始 A=I、b=0；没有用历史全池诊断或阶段 4 正常结果预热。数字先验参数接口已预留，实际 CLI 不启用先验，未调用 LLM。

计算为 θ=solve(A,b)、D_hat=xᵀθ、U=√(xᵀsolve(A,x))；Score=λ(D_hat+κU)+(1−λ)E。
本次 λ=0.8、κ=1.0、正则化=1，固定种子 20261130，未搜索或调优。
D_hat 不截断，不作概率转换；它是线性收益估计，不是校准后的缺陷概率，也没有理论缺陷率保证。
分数可能大于 1，并不是最终奖励或概率。

当前环境无 NumPy，项目也无已声明的数值依赖；用标准库 Cholesky 加前后代入求解，不显式求逆，
没有安装或升级依赖。每个评分阶段检查 A 维度、有限值、对称性与正定性，更新的新 A/b 验证后才替换旧值。
U 用 `||L⁻¹x||₂` 计算，避免相消造成负方差，不靠虚构零分数掩盖求解失败。
模型错误明确抛出并停止，λ/κ 拒绝越界、NaN/Infinity、布尔或错误类型。
矩阵重放的 1e−11 浮点核对仅用于批量求和与逐轮求和的舍入差，**诊断仍为零坐标容忍**。

E 直接复用阶段 4 `preview_exploration_reward`：E=1/√(1+n)，不另训练模型。
策略内 `PrefixExploration` 只镜像本运行已经完成的有效 RewardRecord；每次消费核对旧计数与 E，
新决策还与实际 RewardHistory 的预览核对。离线重放也从空前缀开始，不能用完整最终计数为早期轮次评分。

## 2. 选择与真实反馈更新

`LinUCB` 实现既有 choose/snapshot/observe 协议。choose 对未尝试的全部可用候选计算实际分数，
选精确最大值；并列使用候选池顺序中的并列清单和固定 RNG 均匀选择，只有真正并列时推进随机数。
没有先随机选中再补记分数；每轮保存全候选评分的 canonical SHA、候选顺序 SHA、完整并列集合、
随机状态前后摘要及选中动作的 D_hat/U/E/Score 分解。结合冻结向量与前模型可重放全部候选分数。

有效反馈更新 A+=xxᵀ、b+=D*x。**E、R 不进入线性目标**，D=0 仍更新 A。
无效反馈 D/E/R 必须为 null，不更新 A/b，也不增加有效语义次数；仍记为已尝试/已消费，防止反复失败。
同一 TestFeedback 的身份由 run_id/action_id 及 journal 中的文件 SHA 绑定；重复消费、跨 run 或人工身份进入生产模型均拒绝。
动作内部的稳定性复核只形成一个反馈，不增加学习轮数或更新次数。

原阶段 4 的 Random 循环只有通用选择与奖励导出，不能直接持久化完整 Bandit 模型/分数前缀；
因此新增 `bandit_run` 编排，复用 CandidateAction、原 online、RewardHistory、atomic/canonical、原导出与失败记录函数，
保持旧 Random 源码和选择序列不变。特征只读取原冻结 schema/vector 文件，不重新提取、扩维或拟合。

时间顺序是：评分与旧模型快照→BEGIN 决策落盘→实际 P0 双编译→原 MR 生成 P1/Oracle→
Oracle 持久化与独立重放→真实 GCC/Clang→阶段 4 资格/D/E/R→COMPLETE 提交→模型更新与快照→下一轮。
Oracle 定义不读取实际诊断；stage3.online 未改写，传 history=None，避免另一个异常历史先行影响新颖性。
生产反馈继续保守审查：稳定并不自动可信或确认为 bug，位置/逐点覆盖合同差异没有额外实质语义证据时不获 D。
崩溃、超时、unknown/解析失败、Oracle 或工具问题不伪造成普通零缺陷反馈。

## 3. 模型状态、一致性和恢复

[contextual_bandit/manifest.json](../evidence/stage5/contextual_bandit/manifest.json) 绑定独立 UUID run_id、输入 SHA、
44 维 schema、λ/κ/正则化/种子和零初始模型。与 Random、人工环境完全分开。
models/state_000.json 是真正的单位 A 和零 b、空访问/消费历史。每个完成前缀另存完整快照；
包含 A/b/θ、更新次数、schema/向量身份、消费动作、访问次数、可信模式、RNG 状态和 journal 完成事件 tip。

RewardHistory 的不可变 COMPLETE 是唯一提交点；模型和 model_updates 是该事件前缀的可验证派生缓存。
恢复从单位模型按 BEGIN/COMPLETE 顺序重算评分、并列选择和更新；旧快照存在时逐字节核对，缺失时可重建。
落盘反馈尚未消费时只消费一次；奖励已提交而模型未存时按日志更新一次；模型已存但导出未完成时也不会多更新。
不把缓存直接当作可信初始模型。落后但与某个有效前缀一致的导出可以恢复，损坏/超前快照或损坏 journal 失败关闭。
已有执行目录却无反馈时保留证据，按原中断协议记录 null 奖励，不默默重复执行。
写入沿用 fsync/原子替换，驱动文件锁限制单写者。

单元测试分别在上述提交点注入真实进程中断，用小型真实 C 控制程序检查恢复；
实际 100 轮完成后还在禁止 online 入口的条件下重跑恢复，对模型、journal、奖励、计数和派生文件核对 SHA，
见 [resume_validation.json](../evidence/stage5/resume_validation.json)。
曾在生产仍运行时尝试离线审计，读到了不同时间点的 journal 与最终导出，不能据此认定模型损坏；
该开发日志保留为 live_audit_attempt.txt，审计现用锁明确拒绝活动运行，最终验收在闭合运行上进行。

## 4. 独立人工学习验证

[synthetic_bandit/summary.json](../evidence/stage5/synthetic_bandit/summary.json) 的身份为 SYNTHETIC_BANDIT_ENVIRONMENT，
不构造或伪造真实 Oracle/TestFeedback，不调用 GCC/Clang；其状态从未加载进生产模型。
3 维正交上下文、每方向 8 个候选，固定 18 轮；隐藏规则只通过被选动作的反馈提供，
一方向产生一个模式（首次 D=1，重复 D=0.2），其他方向为 0。模型接收正 D 后相关 θ/预测改变，
仍覆盖三种未知方向；另一个全零环境中 b 保持零而 A/不确定性继续变化，三方向也均被探索。

另用固定的双分支因果控制：相同 x、相同历史，仅上一轮 D 在 0 和 1 之间不同，
后续选择从新方向变为相关方向。该控制固定 κ=0 用于隔离收益项，不是参数搜索或生产设置；主人工轨迹和生产均用 κ=1。
测试也验证不同 E/R、相同 x/D 产生相同 A/b，正收益可向其他相似动作共享，重复同方向的不确定性下降。
这些结果只证明算法响应受控反馈，不证明真实缺陷发现能力，也未要求或宣称人工 Bandit 胜过 Random。

## 5. 真实 100 轮工程结果与 Random 对照

[contextual_bandit/summary.json](../evidence/stage5/contextual_bandit/summary.json) 保存完整分布；
[model_updates.jsonl](../evidence/stage5/contextual_bandit/model_updates.jsonl) 每轮记录是否更新、原因、前后模型引用/SHA、
实际 D/E/R、更新次数和 b/θ 零状态。
[decisions.jsonl](../evidence/stage5/contextual_bandit/decisions.jsonl) 保存编译前分数与模型引用，
[test_feedback.jsonl](../evidence/stage5/contextual_bandit/test_feedback.jsonl)、
[rewards.jsonl](../evidence/stage5/contextual_bandit/rewards.jsonl)、
[final_history.json](../evidence/stage5/contextual_bandit/final_history.json) 可按动作/轮次关联。
每轮 execution 下保留新 P1、独立 Oracle、编译前屏障、P0 准入、diff、真实命令/返回码和完整 stdout/stderr。
没有复制旧 P0，使用可核验的历史路径/哈希引用。

最终完整 A/b/θ 在 [final_model.json](../evidence/stage5/contextual_bandit/final_model.json)，并非只给更新次数。
[model_replay.json](../evidence/stage5/model_replay.json) 还记录 A 对角线/trace/离单位矩阵距离、
独立批量 A=I+Σxxᵀ、b=ΣDx 核对误差、线性方程残差及固定探针的不确定性前后值。
全候选评分摘要、并列随机序列及所有模型前缀在此均重放通过。

实际 D 全为零时，b 和 θ 始终零，Score=0.8U+0.2E；有效负反馈真实改变 A 与不确定性。
当前模型未得到正缺陷反馈，不能说已经学到编译器缺陷触发规律。
生产仍保持 GCC 15.1.0、Clang 22.1.0、libclang 18.1.3，`-std=c11 -fsyntax-only -w -I <原 runtime>`，
只有 error/fatal、精确物理字节锚点，无 Werror、±1 容忍或 unknown 通配。

[random_comparison.json](../evidence/stage5/random_comparison.json) 只读引用阶段 4 已有 100 轮，不重新运行同一 Random 工程实验；
[comparison_curves.jsonl](../evidence/stage5/comparison_curves.jsonl) 同时给出逐轮 D/E/R、累计值、种子和语义覆盖。
覆盖或 E/R 更高，只描述本次探索行为差异；不声称真实缺陷率提高、统计显著、Bandit 优于 Random 或 LLM/联合奖励必要。
这是单次固定已知工程池对照，100 轮不是正式论文预算、统计充分性或新的未知缺陷发现实验。

## 6. 测试、只读保护和复现

基准原 192 项全部通过；最终原 192 + 新增 25 项，共 **217 项通过**。
见 [baseline_all_tests.txt](../evidence/stage5/baseline_all_tests.txt)、[final_all_tests.txt](../evidence/stage5/final_all_tests.txt)。
覆盖初始化/手算/多次更新/零反馈/共享收益/不确定性、参数与非有限输入、先验接口、并列和无放回、
人工数据隔离、无未来文件读取、原 Random 序列、实际恢复与损坏状态、审计锁。
人工数学结果及依赖核对另见 model_validation.json、dependency_check.json。
回归测试的小程序控制与正式 100 轮和人工学习环境分开统计。

[readonly_check.json](../evidence/stage5/readonly_check.json) 核对 11,949 个保护路径，
仅 README 是明确预期修改，其他变化为 0。第一研究点、50 个 S、冻结 MR、阶段 3 检测器、
阶段 4 特征/规则/Random 及全部受控历史证据和已索引历史文件、归档原文、工具链/runtime 均保持不变。
用户原有 res/测试二进制删除与 backups/ 保留，锁、缓存、临时文件和无关二进制不提交。
实现清单与补丁见 implementation_manifest.json、implementation.diff；实际命令/退出码见 run_commands.json。

实际复现命令已补入 [README](../README.md#阶段-5共享-linucb受控学习与真实在线更新)。
准备固定 S/runtime/工具链和历史归档后，从仓库根运行，使用新输出根：

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m edgm_second.bandit_evaluation --phase setup --root second_point/evidence/stage5_reproduction
python3 -m edgm_second.synthetic_bandit second_point/evidence/stage5_reproduction/synthetic_bandit
python3 -m edgm_second.bandit_run --root second_point/evidence/stage5_reproduction/contextual_bandit --budget 100 --seed 20261130 --weight 0.8 --kappa 1.0
python3 -m edgm_second.bandit_evaluation --phase audit --root second_point/evidence/stage5_reproduction
python3 -m edgm_second.bandit_evaluation --phase compare --root second_point/evidence/stage5_reproduction
python3 -m unittest discover -s second_point/tests -v
```

相同设置重跑执行入口可恢复；不能变更已冻结输入或规则后继续同一运行。
人工控制不用于选择生产参数，比较模块在运行之后读取 Random，不参与策略决策。

## 7. 验收与下一阶段条件

已实现真正共享上下文参数、44 维输入、显式 D_hat/U/E/Score、仅 D 更新 b、零 D 更新 A、
无效排除、人工正反馈改变预测/决策、独立零初始生产运行、100 个真实不同动作、完整矩阵/事件恢复和原 192 项回归。
种子/场景/族、实际奖励、最终矩阵及 Random 差异见首节及对应 JSON，保护审计无意外变化。

工程上具备进入阶段 6 的接口条件：固定维数扩展接口、schema 驱动模型、可替换数字先验初始化、
真实反馈保持不变的更新协议与可核验运行日志。但缺少真实可信缺陷正例，不能推断模型具备实际缺陷发现收益；
阶段 6 仍需要另行授权，正式研究应使用隔离的新候选空间及独立语义审查证据。
本次未实现 LLM 特征/API/先验拟合、动态 λ、超参数搜索、新 MR、原生适用性审计或正式大规模缺陷对比。
阶段 5 完成后停止。
