# 阶段 6：LLM 语义输入、融合上下文与冷启动先验

> 后续固定15项分类合同v2修正已完成小规模验证，详见 [分类合同v2报告](STAGE6_CATEGORY_CONTRACT_V2.md)。
> 本轮85次真实尝试，主响应10/15、重复20/30有效；整体16/30一致（仅有效配对16/16）。
> 仍有解释错误、格式/证据失败和冗余，未批准任何新增特征，未通过完整语义可用性验收。
> 没有用户签署的独立人审，也未执行正式融合、先验或Bandit；下方及旧报告属于保留的历史实验。

> 2026-12-01真实补充验收：基准 `3793914e7514247d62181452131a1b3c425e34cd`，
> 百炼Qwen累计521次真实HTTP请求；389/398份主响应和29/30份重复响应有效。
> 五项完全一致的重复为13/30。草稿48维，最终维度、真实先验与C/D两组100轮仍待用户独立审查，尚未完成阶段6。
> 最新证据与15项空白审查材料见 [真实补充报告](STAGE6_QWEN_REAL_CONTINUATION.md)。
> 以下保留补充前的初次验收记录；其中0次调用属于历史状态，原 `evidence/stage6/` 保持只读。

**本阶段仅部分完成，未通过完整真实实验验收。** 基准提交为 `3958133e6f8206b8bc5b71eb43d0dc86e761488b`，本地与远端开始时一致。
没有检测到 LLM_API_KEY/BASE_URL/MODEL，也没有项目本地配置；没有借用本工具的内部认证。
实际服务、模型、模型版本均未配置；真实 LLM 请求 **0**，真实有效响应 **0**，两个新策略均未执行真实 100 轮。
未将替身输出伪装为真实结果，未创建真实 LLM 先验或虚构 TestFeedback/Oracle。

## 当前实际结果

| 项目 | 本次结果 |
|---|---|
| 当前真实服务 / model / version | 未配置 / 未配置 / 未知 |
| 真实编译前语义输入 | 398/398；不同输入哈希398；失败0 |
| 真实 LLM 请求 / 有效响应 | 0 / 0 |
| 真实评分质量与稳定性 | 未测量，不能作语义效果结论 |
| 设计融合维度 / 实际真实融合向量 | 48 / 0 |
| 真实 theta_prior | 未拟合，null |
| C: Feature-only / D: Feature+Prior | 均未执行；不是零缺陷的已完成实验 |
| 独立测试替身 | 15个固定抽样输入；有效15；全部5项为常量，只验证管道 |
| 人工先验数学/恢复 | 通过；不作为真实LLM或缺陷证据 |
| 完整回归 | 原217 + 新21 = 238项通过 |
| 保护范围 | 13296个路径；无意外变化 |

A/B 历史参照仍为 Random 46种子/54场景/E≈77.330755/R≈15.466151，CB-only 28种子/99场景/E≈99.707107/R≈19.941421；
二者 D 均为0。本次不重跑它们的100轮，也没有 C/D 可比较结果，见 strategy_comparison.json。


## 1. 完成范围与接口

新增 LLMProvider、Chat Completions HTTP 适配器、预编译语义投影、结构化校验、版本化缓存、质量检查、固定融合、
均值损失岭先验、先验贡献分解、真实缓存冻结/运行入口和人工复核门。
阶段 5 LinUCB 数学及阶段 3/4 Oracle、检测、D/E/R 规则均复用，没有新 MR、调参或新候选空间。
只给 bandit_run 增加默认不启用的 strategy_factory/initialization/review_handler 兼容参数。
原默认零先验运行及其日志完整重放、旧 101 个快照逐字节保持，见 resume_validation.json。

## 2. 服务、协议与密钥边界

[llm_config_redacted.json](../evidence/stage6/llm_config_redacted.json) 只记录非秘密配置与密钥存在布尔量。
服务地址、模型名、模型版本声明、chat 路径、输出模式、token 参数和温度可配置，不硬编码某个实际模型或部署。
支持 `prompt_json`（默认不发送 response_format）、显式 `json_object` 和显式 `json_schema`。
没有对当前未配置服务做真实能力验证；“compatible”标签不等于结构化输出能力证明。

协议参考已实际查阅的 [OpenAI 官方 Structured Outputs 文档](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat)：
JSON 模式与 schema 模式的保证不同，仍需本地格式/事实检查。这份文档不是任意第三方服务的能力证明。
具体服务/model 仍须先按其官方文档选择参数；不支持参数的 HTTP400 不会自动改协议掩盖失败。
配置示例见 `.env.example`；实际 `.env` 与本地配置被 second_point/.gitignore 排除。

密钥只在请求内构造认证头，从不进入请求回执/缓存身份/日志。原始错误只记分类，不保存认证头。
响应中的精确密钥和 Bearer 串也脱敏。跨地址重定向拒绝，避免认证头转发。
预先固定最多 3 次同输入重试，间隔 1、2 秒：429/5xx/网络/超时/无效输出可重试，认证或其他4xx不重试。
首次通过完整本地校验的主响应被选定；拒绝/截断/缺失/null 留存为失败或不可用，不按诊断结果重试或重写 Prompt。
温度默认0也不保证远端确定性。测试替身种类为 LLM_TEST_DOUBLE，注入 transport 必须使用该种类。
实际模型返回名称及可得版本指纹在回执中保存；未知版本明确为未报告，不能假造。

## 3. 398 个真实编译前输入

[llm_input_manifest.json](../evidence/stage6/llm_input_manifest.json) 包含 398/398 成功输入及源/证明 SHA，失败 0。
构造器只读取合法 P0、原始 S、增强来源映射、既有 Stage4 AST 投影与 formal_scan 编译前闭合证明。
源字节及全部已有锚点原文被重新核对，声明身份/源图均绑定不变 P0 哈希；本次没有重新解析全部 398 个完整 AST，
也不声称实现了完整 C11/值流/无 UB 验证器。单元测试覆盖五族并禁止 P1、Oracle、诊断/奖励/模型结果读取和编译器调用。

输入含原 S 操作、P0 替换后的原计算、字段声明、目标使用、初始化读取/对象/纯回调、
typedef 声明身份路径或记录包含关系、已有 AST 客观事实、MR 固定 C11 条款及预定属性修改。
身份投影节点明确标注只有已存 AST 声明身份、没有虚构新的源码 extent。
局部插入片段直接来自已经验证的 S→P0 编辑，不发送整个 Csmith 大程序。
不包含动作是否被选择、真实错误、已知 D、缺陷确认或后续编译结果。
代码、注释、字符串都在数据消息内，系统 Prompt 明确视其为待分析数据，不能执行其中的自然语言指令。

规范化仅为 canonical JSON，保持真实源码/USR/关系；没有仅按 MR 或结构族合并。
本池有 398 个不同输入哈希。完全相同投影可共享同键缓存；未做未经证明的跨种子等价折叠。

## 4. 输出、评分与可审查性

[scoring_rubric.json](../evidence/stage6/scoring_rubric.json) 和 [prompt_template.txt](../evidence/stage6/prompt_template.txt)
在请求前定义五项 0–4 等级及负例：

| 字段 | 评价对象 | 不允许的替代量 |
|---|---|---|
| constraint_interaction | 目标规则与其他兼容性/限定符/表达式约束的实际关系 | 字段/错误数量 |
| diagnostic_attribution_complexity | 声明属性变化与目标使用之间的归因路径、竞争原因 | 源码距离 |
| semantic_context_interaction | 新闭合值通路与原计算的实际交互 | Csmith 外壳、AST 深度 |
| diagnostic_recovery_complexity | 有具体依赖支持的后续检查/恢复假设 | 假定实际级联诊断 |
| prior_priority | 基于上述证据的启发式兴趣 | 缺陷概率、真实奖励 |

[llm_output_schema.json](../evidence/stage6/llm_output_schema.json) 要求全部字段，禁止未知键、重复 JSON 键、
非整数等级/布尔冒充整数、越界、NaN/Infinity、未知节点/关系及不相符的确定事实。
null 是明确不可判断状态；固定共同 complete-case 规则将任意缺失评分动作同时排除出 C/D，而不是填0。
输出必须给 evidence_node_ids、evidence_relation_ids 和精确 verified_claims；后者只可引用输入内事实及其准确值。
reasoning_summary 强制标注 HEURISTIC，不接受“已确认缺陷”等未经证实的断言。

自动校验只能核对格式、身份、显式事实及认识状态标记，不能可靠判定任意自然语言语义是否正确。
因此真实冻结还需要固定抽样的人工作文义审查：每族按 action_id 固定前三个，共15个，
提供 reviewer/分析、缓存 SHA、输入与响应索引 SHA 和支持性结论。当前没有真实响应，所以也没有伪造这份人审。
这不是自动缺陷确认器。

额外稳定性检查对每族同样固定三个候选各重复两次；正式向量始终来自第一份有效主响应，重复结果只分析稳定性。
真实分布/组内差异/常量/AST 相关与重复信息目前均为 **未测量**，不是“已证明没有问题”。
替身15个输入的固定分数全部是常量，只测试管道，不能证明高层特征有额外语义信息。

## 5. 融合与真实缓存冻结

设计完整 schema 为 44+4=**48维**，原44维逐项不变，四项等级除以4；prior_priority 不进入向量。
摘要、证据、ID/哈希都不作数值输入。目前真实融合向量 **0**，根目录 fused_feature_vectors.jsonl 留空，
[fused_feature_schema.json](../evidence/stage6/fused_feature_schema.json) 是待真实审查的设计版本，不代表已获得398条真实融合结果。

真实质量检查先分析分布、同 MR/族变化、常量、与 AST 每维的 Pearson/完全重复、融合区分度及同 AST 不同 LLM 情况。
若某项恒定或与 AST 完全重复，冻结拒绝保留该项；人审可事先固定 included_fields 子集，产生相应的新 schema/实际维数，
不能每轮动态改变，也不能仅为了48维保留无意义字段。替身常量不用于判定真实特征删留。

真实完整输出、固定人审与共同可用池≥100满足后，llm_frozen.freeze 才建立只读 bundle：
原输入、Prompt、schema、主/重复响应缓存、评分质量、人审、共同池、融合向量、一次拟合先验均按 SHA 绑定。
缓存身份覆盖输入、服务/model/版本声明、Prompt/schema 及推理设置；回执再绑定实际返回的模型版本信息。
恢复只读取同一冻结响应，任何缓存/矩阵/事件变更失败关闭，不重新请求 LLM 或重新拟合先验。
C、D 使用同一共同池及融合向量；若共同池少于历史398，A/B只可作为不同池历史背景，不能直接作公平四组优劣比较。

## 6. 先验数学与反馈修正

目标 p=prior_priority/4 是启发式标签，不是真实 D 或概率。
固定正则化1：B=I+mean(xxᵀ)、c=mean(px)、theta_prior=solve(B,c)，复用阶段5 Cholesky。
保存拟合动作/引用、B/c、theta_prior、MSE、初始预测和方程残差。
当前根目录 [prior_model.json](../evidence/stage6/prior_model.json) 明确 NOT_FITTED，theta_prior=null。
仅 test_double/ 与 controlled_validation/ 有具名人工先验，禁止用于真实初始化。

C 初始化 A=I、b=0；D 初始化 A=I、b=theta_prior，访问/消费/可信模式均为空。
没有把398个启发式评分当成已执行动作，也不写入任何伪造的 RewardHistory COMPLETE。
后续只以有效真实 D 更新 A+=xxᵀ、b+=D*x，Score 仍为 0.8*(D_hat+1.0*U)+0.2*E。
没有 LLM 第四项、独立权重、成本项或动态 λ；先验只初始化一次。

对固定探针保存 prior=xᵀsolve(A,theta_prior)、feedback=xᵀsolve(A,b−theta_prior)、总预测和不确定性。
探针在冻结时取共同池顺序前五个，不根据结果选点。
人工验证证明连续零反馈压低已观察方向的先验预测，正反馈可修正偏好，未观察正交方向可保留先验；
没有固定冷启动结束阈值，也不宣称所有方向必然单调衰减。
[prior_validation.json](../evidence/stage6/prior_validation.json) 给出控制结果，原始曲线在 controlled_validation/，
根目录 prior_contribution_curves.jsonl 没有伪造真实轨迹。
池内预编译先验拟合不等于跨池泛化，正式预实验仍须另定校准池/正式池协议。

## 7. 人工复核与暂停接口

审查发现，原阶段5默认流程会把有数据资格但尚无独立语义证据的稳定异常提交为 D=0；
正常零奖励与待复核零奖励在 qualification_notes 有区别，但立即消费可能影响未来学习。
旧奖励规则和旧历史不重算。

新 C/D 入口使用 SemanticReviewGate：正常反馈可直接提交，执行/Oracle/解析无效结果保持 null；
有数据资格的实际异常若缺人工证据，则在 COMPLETE 前抛出 ReviewPending，保留 BEGIN/P1/Oracle/反馈，
模型不更新。人审绑定 run/action、原反馈 SHA、全部异常签名及独立证据文件 SHA 后恢复，
可提交有依据的候选或明确排除缺陷奖励，最终仍由原阶段4资格函数决定 D，不自动确认 bug。
实际新组未运行，没有真实异常人审实例；单元测试用隔离人工输入验证暂停/释放与篡改拒绝。

## 8. 复现命令与未完成项

实际配置见 [README](../README.md)，密钥写入本地忽略文件或环境，不在聊天或 Git 中提供。
先恢复历史数据、准备固定 S/runtime/工具链，然后新建独立输出根：

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m edgm_second.bandit_evaluation --phase setup --root second_point/evidence/stage6_reproduction
python3 -m edgm_second.llm_preparation --phase prepare --root second_point/evidence/stage6_reproduction
python3 -m edgm_second.llm_preparation --phase collect --root second_point/evidence/stage6_reproduction
```

无配置时 collect 只写“未执行”，不请求服务。配置真实服务后先检查其官方协议/能力，再运行 collect。
经固定语义审查生成 JSON 后，在 Python 中调用：

```python
from edgm_second.llm_frozen import freeze
freeze('second_point/evidence/stage6_reproduction', '/path/to/independent_semantic_review.json')
```

审查 JSON 需含 evidence_kind=REAL_LLM_SEMANTIC_REVIEW、reviewed=true、reviewer、输入/索引 SHA、
included_fields 与固定15个 samples（action_id/cache_receipt_sha256/verdict/analysis）。不要使用替身评分或虚假人审通过此门。
之后才分别执行两个独立组并恢复：

```bash
python3 -m edgm_second.llm_bandit --root second_point/evidence/stage6_reproduction --group feature_only --budget 100
python3 -m edgm_second.llm_bandit --root second_point/evidence/stage6_reproduction --group feature_and_prior --budget 100
python3 -m unittest discover -s second_point/tests -v
```

当前仍未完成：实际 provider/model/结构化能力验证、398候选真实评分/质量与重复稳定性检查、真正48维或删减后的真实融合池/先验、
两组各100轮及四组可比性分析、真实先验贡献轨迹/模型重放与真实异常复核。这些不能以人工数学通过替代。
工程上预留了接口，尚不具备宣称完成核心真实实验或进入正式新空间预实验的验收条件。

## 9. 保护、测试与停止点

基准217项通过，最终238项通过（新增21项），日志为 baseline_all_tests.txt / final_all_tests.txt。
新增覆盖输入来源禁读、五族锚点/关系、等级/缺失/NaN/重复键/假节点/事实冲突、凭据脱敏/HTTP错误/拒绝/截断、
固定重试和缓存篡改、48维原前缀与优先级隔离、mean-loss ridge尺度、先验方向修正、无效反馈、非零先验所有前缀恢复、
人工复核暂停/释放、替身不得提升为真实冻结缓存。完整旧Stage5默认100轮也在禁止编译/LLM调用时重放，文件SHA完全不变。
实际 C/D 的非零真实LLM先验恢复仍未验收，不以人工重放替代。

只允许 README、bandit_run 的默认保持兼容钩子和追加本地密钥忽略规则的 .gitignore 为预期修改；其余第一研究点、50个 S、冻结 MR/Oracle、
诊断器、阶段4特征/规则、阶段5模型/证据及工具链/runtime 的 SHA 核对不变。
开发时发现 .gitignore 更新曾覆盖原条目，已从基准恢复所有原规则，仅追加凭据忽略项；审计失败日志保留，最终审计重新通过。
原有用户删除项、backups/ 保留，不提交密钥、锁、缓存临时文件或无关二进制。
实际命令/退出码、输入构造与替身管道日志、实现 SHA/补丁均保存。
本阶段停在可验证工程部分：不扩展 MR/种子池、不搜索参数、不改奖励、不进行 LLM 微调或根据反馈改 Prompt，不自动进入下一阶段。
