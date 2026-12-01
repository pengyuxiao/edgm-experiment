# 阶段6固定15项：语义分类合同v2修正验证

基准 `46fa31fc650d4cceb36f10c7b47130e1ca4f418f`。本轮只执行原固定15项和各两份重复，已经停止。
**合同、真实小规模验证和材料交付已完成；语义可用性验收未通过。没有正式融合、先验拟合或Bandit实验。**
旧521次实验及其原始输出、失败、评分规则、审查模板均保留；新证据位于 `evidence/stage6_categories_v2/`。

## 实际结果

| 指标 | 本轮真实结果 |
|---|---|
| 逻辑主请求 / 重复请求 | 15 / 30，不换样本，不补抽 |
| HTTP尝试 / 额外固定重试 | 85 / 40；本轮与旧521次分账 |
| 有效主响应 / 有效重复 | 10/15 / 20/30；共30份完整有效回执 |
| 所有尝试的输出格式合格 | 69/85，约81.18% |
| 最终主响应 / 重复的格式合格 | 13/15 / 28/30；格式通过不等于语义/证据检查通过 |
| 首次尝试格式 / 合同通过 | 38/45 / 21/45 |
| 全部七类及优先级一致的重复 | 16/30；仅有效配对中16/16 |
| 语义检查对象一致 | 16/30；仅有效配对中16/16 |
| 无有效主/重复配对 | 14次，不能静默排除后声称总体100% |
| 草稿编码 | 原44维保留；候选one-hot提案51维，批准新增字段0，正式融合维度未冻结 |
| 真实theta_prior / Bandit | 未拟合 / 未执行 |
| 回归 | 原241项基线通过；新增15项；完整256项通过 |

统计源见 [pilot_analysis.json](../evidence/stage6_categories_v2/pilot_analysis.json)，
真实逐次请求、原始服务响应、失败及本地校验记录见 `responses/`；它们是需保存的研究回执，不是可丢弃的临时缓存。
没有测试替身进入真实结果。未发生HTTP认证、网络、超时或截断失败；全部失败为输出或本地合同检查失败。

## 先核对旧问题，而非复制辅助审查意见

逐项读取原固定15份输出、S/P0源码锚点、声明身份、依赖边及既有合法路径证明。
用原文摘录与实际节点核对后，样例2、5、7、11、15的质疑在相应投影范围内得到支持，
但这仍是执行代理的辅助分析，不是用户签署的独立人审，也不是编译器诊断缺陷证据。

规则依据为 [C11委员会草案N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)：
6.3.2.1p1和6.5.16p2区分初始化、含const成员聚合的不可修改性及整体赋值；
不可修改不等于外层类型自动const限定。6.5.3.2p1禁止位域取地址，6.5.9允许兼容指针的相等比较。
6.7.8的typedef别名规则和6.5.2.2p2的实参约束共同限定typedef MR的单一类型传播原因。
本轮不依据P1诊断推导这些规则，不生成或修改Oracle。

| 样例 | 旧问题的实际依据 | 新版主响应核查 |
|---|---|---|
| 2 `08044f419163` | n3是整体赋值；旧解释说const成员不会阻止该赋值 | 有效；明确整体赋值要求可修改左值，不再要求后续成员写入 |
| 5 `03471467da08` | n3和嵌套成员关系已足够；旧解释要求复制后的后续修改 | 不可用；拒绝文本中已移除该要求，但字段/重复键/证据闭合失败，不能算通过 |
| 7 `00d10cfd7ba6` | 两个同类型指针来自同一字段，合法相等比较不是另一个违规根因 | 不可用；拒绝文本未再提出该竞争错误，但通用语义检查应答NA而非no，不能修补后计入 |
| 11 `0128da2d09a9` | n0/n1和r0证明一次闭合值替换，没有改变控制语义的证据 | 有效；旧“改变控制流”说法消失，但新的“不改变控制语义”仍须限于所证明局部路径 |
| 15 `117ce5440cb4` | 规范记录身份不兼容是计划中的目标原因，无额外布局/限定符冲突见证 | 不可用；拒绝文本回到单一规范类型链，但重复键/额外字段使主响应仍无效 |

[15项新旧对照表](../evidence/stage6_categories_v2/comparison_table.md)逐项列出旧五分数、新类别、主响应状态和重复结果。
[完整对照JSON](../evidence/stage6_categories_v2/new_old_comparison.json)保留原输出和全部拒绝文本，
失败正文不会被人工修复，也不会被一次成功重复替换。

## 新版合同与固定词表

Prompt为 `c11-evidence-relations-prompt-v2`，输出schema为 `c11-evidence-categories-v2`，
输入投影为 `c11-evidence-projection-v2`。内容与哈希在第一次请求前写入 `request_plan.json`。
主响应规则仍是最多3次固定尝试中的首份本地有效响应；等待1/2秒；重复只用于稳定性。
固定三路并发，15个主请求一轮完成后才发起30个重复；没有按一致性筛选或事后换Prompt重跑。

| 输出字段 | 固定类别及含义 |
|---|---|
| target_constraint | `address_of_bitfield`、`aggregate_assignment_requires_modifiable_lvalue`、`incompatible_canonical_record_argument`、`unknown` |
| causal_structure | `single_declaration_use_edge`、`single_multilevel_type_chain`、`multiple_independent_causes`、`competing_causes`、`unknown` |
| use_site_relation | `single_target`、`multiple_targets_same_root`、`independent_targets`、`unknown`；与根因结构分轴记录 |
| additional_constraint_interaction | `none_supported_in_projection`、`independent_rule_supported`、`competing_rules_supported`、`unknown` |
| original_context_interaction | `single_operation_value_route`、`additional_value_control_coupling_supported`、`unknown` |
| recovery_hypothesis | `unsupported_precompile`、`downstream_check_hypothesis_supported`、`unknown`；仅审计，不数值化 |
| prior_priority | `basic_control`、`evidence_backed_interaction`、`unusually_supported_interaction`、`unknown`；按支持要求递增，不是缺陷概率 |
| semantic_checks | 11项明确命题，值为yes/no/unknown/not_applicable，按MR适用性核对 |
| 证据与解释 | evidence_node_ids、evidence_relation_ids、verified_claims、最多700字符的简短HEURISTIC解释 |

类别定义、反例和规则前提见 [提示词](../evidence/stage6_categories_v2/prompt_template.txt)、
[输出schema](../evidence/stage6_categories_v2/output_schema.json)及 [编码提案](../evidence/stage6_categories_v2/encoding_proposal.json)。
“多个真正原因”必须有各自独立见证；不能由一条链的多个节点、不同源码版本或重复目标推出。
当前15份证据没有额外规则、独立计算耦合或静态后续检查的已验证见证，相关supported类别作为保留词，当前验证器失败关闭。
不能通过在输入中随便写一份witness就开放；未来须有新版本的验证器。本轮没有实现完整C11验证器或通用因果推理器。

新投影去掉结构族标签、源码/AST深度及引用次数等数字代理，保留真实节点和边，明确S/P0合法、P1仅计划变异。
语言/MR规则前提由既有定义提供，不宣称是LLM独立发现的事实。节点是已保存且源码哈希绑定的AST投影，
未重新宣称完成全程序libclang分析、无UB证明或全程序等价证明。

服务和模型仍为原百炼 `qwen-plus`，端点、温度0、max_tokens=2048及非思考设置未更换。
继续使用[官方JSON Object协议](https://www.alibabacloud.com/help/en/model-studio/qwen-structured-output)与显式输出schema提示；
JSON Object不保证唯一键、字段及语义契约，因此本地严格检查必须保留。模型后端版本仍未报告。

## 自动检查结果及尚未解决的问题

85次尝试中30次有效，55次被拒绝：

| 首个拒绝原因 | 次数 |
|---|---:|
| 目标/版本映射证据不完整 | 14 |
| 输出字段不符 | 8 |
| JSON重复键 | 8 |
| 因果/使用点关系不符 | 21 |
| 语义检查适用性应答不符 | 3 |
| 引用边端点未全部引用 | 1 |

逐次细分见 `failure_semantic_details.json`。其中21次全是把两个使用点写成 `single_target`，
不是把单一链判成多个独立根因；3次全是应答 `not_applicable` 而合同要求 `no`，
不是模型肯定了“控制语义已改变”或“版本路径是竞争原因”。错误码只表示首先失败的检查，不能当完整语义结论。
本次保持预先固定规则，没有因这一结果改成允许NA或手工归并标签；该适用性合同的可用性需要后续审视。

比格式和枚举更重要的残留问题见 [执行代理的原文核对](../evidence/stage6_categories_v2/executor_prose_inspection.json)：

- **样例14仍将原始 `BINARY_OPERATOR` 锚点 `p_32.f0 & p_33` 称为“the call”**，混淆了原始计算与增强回调。
- 样例1的解释箭头串不是已有依赖边的字面序列，不能把源代码推导路径升级为已保存图事实。
- 样例10的“no extra violations”、样例11的控制语义措辞需要限定证明范围；不能扩张为全程序保证。
- 样例13未在解释中明确说类型不兼容只发生于计划中的typedef重定向，存在版本措辞歧义。

这些都是辅助发现或待复核疑虑，不是用户独立认可/拒绝记录。结构化字段通过不保证自由解释正确；
本轮不声称五类问题全部解决，不声称新合同全面优于旧版。

## 数值编码与冗余结论

保留原44维AST。无序类别只允许固定one-hot，不按类别序号解释复杂度。
额外交互4词、原始关系3词的候选提案可形成44+7=51维，编码函数只作未冻结练习；没有生成正式融合向量。
prior_priority只在以后获准拟合时单独使用：basic/evidence-backed/unusually-supported的支持等级对应0/0.5/1，unknown为null，不能补零。
未增加LLM Score权重或主要超参数。旧四项0–4主观复杂度不再进入本轮输出；diagnostic_recovery_complexity已移除。

10个有效主响应中，额外交互、原始路径关系、恢复假设、优先级全为常量。
目标约束由MR one-hot重建；传播形式由本闭合样本范围的MR/类型证据重建；使用点关系由AST目标数重建。
对全部已知类别，AST44加恒定的投影边界前提可以复现这些输出，未观察到独立新增语义信息。
这只是本15项、当前封闭增强族的冗余演示，不是对任意C程序的定理，也不推断未知类别具有语义价值。

因此批准新增字段为0，**不能为保持48或51维而加入常量、冗余或未知噪声**。
正式融合维度仍未冻结；本轮没有声称已构建可用于在线实验的LLM独立贡献。
16/16条件一致率受固定前提、常量类别及失效配对影响；与旧五项分数13/30的指标定义不同，不能直接当作稳定性改进证据。
没有独立测试集、完整人审或真实在线反馈来证明语义泛化和缺陷检测收益。

## 交付、保护与停止位置

[新版15项审查材料](../evidence/stage6_categories_v2/human_review/README.md)并列S原始计算、P0源码、实际节点/依赖边、
旧输出、新主响应、两次重复及全部拒绝尝试。可自动验证事实、辅助问题与仍需人工判断的内容分开标识。
`independent_review.template.json` 的reviewer为空、reviewed=false，结论和理由留空，未伪造SUPPORTED_HEURISTIC。
模板不授予正式冻结或缺陷奖励资格。

复用原HTTP适配器、请求重试、脱敏、缓存、源码/证明检查与精确事实校验；新增可选合同接口。
默认旧接口、旧Prompt/schema及缓存键保持兼容；回归中禁止网络重读旧15项回执。
新45份回执恢复检查也禁止提供器调用，命中45，新增HTTP为0，见 `cache_replay_validation.json`。
完整测试、旧文件/种子/环境哈希保护及凭据检查见 `all_tests.txt`、`readonly_check.json`、`credential_scan.json`。

```bash
PYTHONPATH=second_point/src python3 second_point/scripts/run_stage6_categories_v2.py
PYTHONPATH=second_point/src python3 -m edgm_second.llm_category_review --root second_point/evidence/stage6_categories_v2
```

重运行复用相同合同下的已保存回执，失败也不会偷偷增加第四次尝试。原521次证据不改写。
本次已在固定15项验证之后停止：不全量重评398，不冻结、不拟合、不运行100轮，不放宽奖励，不改编译器、MR、Oracle、D/E/R或LinUCB，不进入阶段7。
