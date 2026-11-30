# 阶段 3：统一诊断检测、异常归档与测试反馈

基准为 `b964e8a1b81975f3907f7f40824d2906e782b13b`，开始时本地与 GitHub main 一致。
本阶段只增加适配层、检测/反馈和验证，不改写冻结的三条 MR、历史 Oracle 或阶段 0–2H 数据。
没有新 MR、原生候选审计、LLM、奖励计算、Bandit 或策略实验。

## 真实验收结果

| 数据身份 | 动作/样例 | 编译观测 | 结果与统计边界 |
|---|---:|---:|---|
| HISTORICAL_REPLAY | 398 | 原有 796 | 全部 Oracle 有效；双方各 398 NORMAL；不是新编译或新发现实验 |
| ONLINE_REAL | 10 | 新的 20 | 五族各两个不同种子的既有动作，全部生成完整反馈并 NORMAL；不是十个新输入 |
| SYNTHETIC_FIXTURE | 18 | 人工诊断输入 | 18/18 通过，其中 1 个正常控制、17 个人工异常记录；不可当真实缺陷或奖励数据 |
| HISTORICAL_PARSER_REGRESSION | 8 个旧候选、16 份原始输出 | 只读解析 | A 类解析回归；B 类独立异常检测证据 0；未确认历史缺陷 |
| COORDINATE_CALIBRATION | 1 个隔离的小程序 | 2 | 用于 GCC/Clang 坐标校准，排除正式动作统计 |

历史回放每个编译器识别 **541 个目标 error**：位域 243、typedef 74、const 聚合 224。
398 动作身份、398 份 Oracle、796 次观测和目标覆盖全部核对；与 2H 的不一致数为 0，未触发历史差异复核分支。
十个在线重复执行每个编译器各 12 个目标 error，共 20 次正式 P1 编译观测，全部正常。
真实诊断异常、真实稳定候选和确认新缺陷均为 **0**。

`test_feedback.jsonl` 共 426 条：398 历史、10 在线、18 人工。只有 10 条有效在线反馈 reward_eligible=True；
历史回放和人工夹具均不可直接用于未来在线奖励。正常反馈有数据资格，不表示已发现缺陷。
详细结果见 [replay_summary.json](../evidence/stage3/replay_summary.json)、
[online_smoke_summary.json](../evidence/stage3/online_smoke_summary.json) 和
[anomaly_index.json](../evidence/stage3/anomaly_index.json)。

## 冻结动作、MR 和 Oracle 适配

`unified_contract.py` 的 CandidateAction 沿用 2H candidate_id 作为 action_id，保留 seed、P0 身份/哈希、
MR、位置、结构族、语义上下文签名、完整候选身份、准入和来源引用。
调用前核对 P0 字节、MR、位置、上下文签名和结构族与不可变来源记录一致；不随意给历史动作重新编号。

MRRegistry 是固定三入口注册表。位域和 typedef 委托原 active_oracle 构建器/重放器，
const 委托原 const 聚合构建器/重放器。统一层不修改语言前置条件，不用诊断推导预期。
只读 OracleView 在原见证重放后提取约束、类别、独立目标身份、精确合法锚点、表达式范围和类型依赖事实。

| MR | 原 schema / 标准约束 | 合法精确锚点 |
|---|---|---|
| MR_MEMBER_BITFIELD_ADDRESSABILITY | stage2e-bitfield-v1 / 6.5.3.2p1 | 每个目标的 & 与成员 token |
| MR_TYPEDEF_INDIRECT_STRUCT_ARG | stage2a-witness-v1 / 6.5.2.2p2 | 实参 token |
| MR_MEMBER_CONST_AGGREGATE_WRITE | stage2h-const-aggregate-v1 / 6.5.16p2 | 整体赋值 LHS 与 = token |

目标身份来自 Oracle 的独立使用关系和序号，不由实际 caret 生成。一个目标允许的两个 token 是
两个精确备选，不是 ±1 容忍。历史 Oracle 全部只读，重放器仍是有界事实/源码映射一致性检查，不是完整 C11 形式化验证器。

## 解析、坐标与精确比较

`diagnostic_parser.py` 将当前 GCC 15.1.0、Clang 22.1.0 的诊断统一为 diagnostics-v1：
编译器/版本、严重性、原文件/解析路径、行列、坐标单位、字节偏移、原消息/归一化消息、类别、
原输出引用、解析状态、规则版本和原始多行记录。error/fatal error 才进入正式比较，warning/note 仅为辅助。
缺列、无位置、不能解析的 error、重复/多条/多行消息、驱动 ICE、超时、信号崩溃与执行失败都保留。
另支持旧 EDGM 的 GCC 原生 JSON 输出，以 JSON pointer 回指原记录，明确选择 byte-column 和 origin。

类别规则版本为 `gcc15.1-clang22.1-category-v1`，确定性规则完整保存于 category_rules.json。
仅启用指定版本的三类已审查规则，unknown 不匹配任何目标；历史版本未记录时禁用当前版本类别映射。
不存在 LLM 或消息相似度放行。

GCC 默认列是显示列，Clang 文本列是字节列，不能直接相等比较。
[GCC 官方说明](https://gcc.gnu.org/onlinedocs/gcc/Diagnostic-Message-Formatting-Options.html)明确区分显示列与字节列；
[Clang 手册](https://releases.llvm.org/7.0.1/tools/clang/docs/UsersManual.html)说明文本列按字节计数。
本地固定参数校准在含 tab、é、中的同一行 & token 得到 GCC 第 24 列、Clang 第 19 列，转换后为同一字节位置。
校准原文、命令和结果保存于 coordinate_probe.*、coordinate_calibration.json。

统一比较使用解析路径身份与 **0-based 物理字节 offset**；Oracle 的物理行/字节列为 1-based。
Clang 字节列检查 UTF-8 边界，GCC 显示列显式支持 ASCII、tabstop=8 和独立校准的 é/中宽度。
未校准 Unicode/显示宽度、无源码或不可靠映射均失败关闭为 UNPARSED_DIAGNOSTIC，不推测相近位置。
不支持任意 Unicode/emoji/逻辑 #line 映射；这类限制是工具范围，不自动认定编译器缺陷。

`diagnostic_comparison.py` 构建“实际诊断→Oracle 独立目标”的精确位置/类别边。
只接受局部唯一的一对一关系；同锚点多目标或重复诊断冲突保留 ambiguity 和全部边，
一条诊断不会重复用于多个目标，也不靠顺序任意消歧。
同时保留多种原因：缺少目标、类别不符、位置不符、覆盖不足、额外 error、未解析、Oracle 无效和进程失败。
例如正确目标 error 之外再加一条同位置错误类别，也会保留 UNEXPECTED_ERROR，不能因已有覆盖而忽略额外错误。

C11 的至少一条诊断义务、项目的严格逐点 error/fatal 合同、值得复核的差异和确认缺陷是不同层次。
唯一 caret 与每点各一条 error 不是标准强制要求；位置差异/部分报告不能直接当作语言标准违规。

## 统一在线执行、复核与反馈

`unified_execution.online` 顺序为：动作/来源绑定→P0 双编译准入→原 MR 生成 P1/Oracle→持久化→
独立重放和编译前 SHA 屏障→双编译 P1→统一解析/比较→异常复核→再检查 Oracle SHA→TestFeedback。
参数保持 `-std=c11 -fsyntax-only -w -I <原 runtime>`，没有 Werror 或其他严重性修改。
生成失败与 Oracle 无效不伪造普通正常反馈，也不填 D=0/E=0。

异常采用预先固定的首次加两次复核。每次仍是相同编译器/版本/命令与完全相同 P1，保存每次原文、解析和比较。
相同三次记录最多自动到 REPRODUCIBLE_CANDIDATE；不稳定为 NOT_REPRODUCIBLE。
无法解析/unknown、Oracle 问题和进程失败归工具或未具备普通候选资格的证据，不因重复稳定就升级为普通缺陷。
真实 408 个回放/在线动作均正常，没有人为制造真实异常或额外启动缺陷搜索。

TestFeedback 的版本为 test-feedback-v1，含 run/action/seed/P0/MR/上下文身份、生成/Oracle/执行状态、
所有编译器观测、异常记录/模式签名、复现/审查状态、reward_eligible 及原因、证据引用。
合法正常在线数据和稳定、可解释的在线异常都能提供后续数据资格；资格不等于缺陷，也不等于已计算奖励。
复核状态包括 REVIEW_REQUIRED、REPRODUCIBLE_CANDIDATE、NOT_REPRODUCIBLE、TOOL_OR_ORACLE_ISSUE、
EXPECTED_COMPILER_BEHAVIOR、CONFIRMED_DEFECT。最后一种必须提供经审查的分析、分析人及证据引用；
自动执行不设置该状态，人工合成证据也不能确认为真实缺陷。未自动提交外部报告。

## 模式签名和顺序历史

模式版本 anomaly-pattern-v2 保留编译器/版本、MR、约束类别、异常原因、预期/实际类别、
消息语义、目标依赖类型及类型事实（有符号性/位宽、不同记录身份关系、const 与包含深度）。
只替换已确认声明的标识符角色与源文件路径，保留类型、限定符、操作、重复数量等诊断含义。
位置模式保留锚点角色、同/异源码、前/同/后行和是否在目标表达式内。
精确角色已足以识别位置时删除名字长度造成的距离；不把跨行字节距离当语义。
同一行非锚点位置保留相对字节差，可保守拆分模式，不声称覆盖任意重排或完全消除所有命名长度影响。

明确区分：源码重复按 P1 SHA；诊断模式按版本化签名；共同根因只能另经人工确认。
签名是初步模式去重，不是根因识别，既可能拆分同根因，也可能合并不同根因。
历史持久化强制 run_id/evidence_kind 一致，顺序追加，查询只能看到已观察的当前运行记录。
新准备的实验在观察结果前生成唯一运行命名空间；本次已保存的原始 run_id 保留，不追改历史反馈身份。
离线、在线、人工 history 文件分别建立。在线十个动作的历史从空集合开始，未读全池异常来预热。
原始模式查询与 reward_eligible_only 过滤查询分开；后者也只筛数据资格，不等于“已发现缺陷集合”。
没有实现 D(t)、E(t)、λ、κ、LLM 评分或学习策略。

## 人工夹具与历史调查

canonical synthetic/ 的 18 个输入均明确标记 SYNTHETIC_FIXTURE：正常控制、全部/部分漏报、
已知错误类别、行/列偏移、额外 error、unknown、缺列/无位置/未解析、重复、warning-only、
ICE、超时、信号崩溃、执行失败和 Oracle 篡改。17 条异常记录只在 synthetic 分组。
另保存稳定漏点、不稳定类别异常、持续未解析的三次观察，验证其复核状态不同。
签名校验覆盖重复一致、原因区分、名字/路径/布局归一化、语义类型保留、运行隔离。
这些不是实际编译器诊断，更不是未来正式学习的真实奖励数据。

只读有界历史调查检查 EDGM 文档、报告脚本、空 crashes 目录、归档格式及两个指定旧结果组各前四个元数据样例。
找到 8 个旧差分候选，有程序/快照和 16 份 GCC/Clang 原始诊断，均可用于格式解析回归（A）；
未找到本次范围内足够独立语义证据的 B 类或已确认外部缺陷记录。
历史版本与完整 argv 缺失，原程序和当时输出缺少独立原始 SHA 绑定，因此不得推断成当前版本、可重现缺陷或当前 MR Oracle。
优化等级标签单独保留，不能冒充完整参数。历史解析的当前版本类别映射关闭，数据不进入真实异常或奖励统计。
EDGM 的 compiler_error_confirmed 字段只统计 reports_error（见 scripts/93_summarize_corrected_run.py），不是开发者确认的错误诊断缺陷。
未下载编译器，未重跑历史问题；不能把未确认差分或已修复问题描述为新发现/检测失败。

## 验收与保护

基准 152 项测试全部通过（41.271 秒）；最终原 152 项加 17 项框架测试，共 **169 项通过（17.037 秒）**，见 final_all_tests.txt。
新增测试覆盖三适配器、禁止离线编译、元数据绑定、坐标与路径、错误/辅助消息、全部异常分支、
唯一匹配和歧义、签名保留语义、历史隔离、数据资格、确认门槛，以及持久化屏障和固定三次在线复核。
MR 实现、原始 50 S、第一研究点、历史 Oracle/数据和工具链/runtime 保持不变。
既有工作区 res/测试二进制删除及 backups/ 保留，不纳入提交。

输出在 `second_point/evidence/stage3/`：

- historical_replay/、replay_summary.json：398 旧动作的读取适配、精确匹配与来源引用，不复制旧 P1/原始输出。
- online/、online_smoke_summary.json：10 次真实重复，保存新 P1、Oracle、屏障、差异、完整命令和原文、反馈。
- synthetic/、synthetic_fixture_summary.json、signature_validation.json：人工输入、篡改副本及复核/签名检查。
- historical_defects/、historical_defect_index.json：16 份旧输出的解析回归和有界证据索引，非确认缺陷集。
- test_feedback.jsonl、anomaly_index.json：按身份可过滤的反馈及分组异常；不存在真实/人工混计。
- category_rules.json、coordinate_calibration.json、policy.json、online_selection_before_execution.json：版本化规则、坐标事实与预先冻结选择。
- artifact_replay.json、readonly_check.json、final_all_tests.txt、run_commands.json、implementation_manifest.json：最终审计、日志与实现清单。

复现见 [README](../README.md#阶段-3统一检测与反馈)。不覆盖既有目录；人工、历史和在线证据必须分身份使用。

## 14 项验收回答

1. 三条冻结 MR 均可经统一 CandidateAction/MRRegistry/online 入口执行，原 MR 不改写。
2. 398 个历史动作、398 个独立 Oracle、796 个编译观测全部完成离线回放。
3. 与 2H 一致，新旧检测不一致 0。
4. GCC/Clang 各 541 个目标 error 均正确识别且唯一覆盖。
5. 五族各两个，共十个真实在线动作产生完整反馈、Oracle 屏障和原文；不计为十个新输入。
6. 漏报、类别/位置、覆盖不足、额外 error、未解析和工具失败均有明确分支，允许多原因并存。
7. 18 个人工夹具和 17 条人工异常全部隔离，不进入真实缺陷或奖励数据。
8. 版本化签名和历史查询/去重检查通过，只代表初步模式，不能代表共同根因。
9. 独立运行/证据身份和顺序历史防止跨运行及全池未来结果预加载；无在线学习实施。
10. 找到 A 类 8 个旧候选、16 份解析回归输出；B 类独立异常回归 0，确认历史缺陷 0，不编造正例。
11. TestFeedback 可提供后续 D/E 所需的异常模式、语义签名和数据有效性；没有奖励值或缺陷自动确认。
12. 原 152 项不回归；最终 169/169 通过，完整日志保存。
13. 保护审计检查原始种子、冻结 MR、第一研究点、历史数据及已索引的未跟踪历史文件，全部保持只读。
14. 建议进入阶段 4 的特征编码、奖励接口与随机基线开发；需保留历史证据不足、规则/坐标有界及无真实缺陷正例的限制。不能由正常率推断学习策略有效性。

完成后停止在阶段 3，不执行阶段 4。
