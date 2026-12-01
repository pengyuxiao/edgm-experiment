# 阶段6：百炼 Qwen 真实补充实验

2026-12-01，续跑基准 `3793914e7514247d62181452131a1b3c425e34cd`。
**真实评分与固定重复测试已完成，阶段6仍停在独立语义审查门，未通过完整验收。**
原 `evidence/stage6/` 保持只读；本次证据全部位于 `evidence/stage6_qwen_real/`。

| 项目 | 实际结果 |
|---|---|
| 服务 / 返回模型 / 版本指纹 | 百炼 / qwen-plus / 未报告 |
| 五族冒烟 | 5个样本有效；7次HTTP尝试，包含2次固定重试 |
| 原始候选 / 有效主响应 | 398 / 389；9个固定重试后不可用 |
| 主评分HTTP尝试 | 482，包含冒烟，不重复计数 |
| 固定重复 | 15项各两次，共30份；29份有效；39次HTTP尝试 |
| 真实HTTP调用总数 / 有效响应总数 | 521 / 418（389主响应+29重复） |
| 五项分数完全一致的重复 | 13/30；仅有效重复中13/29 |
| 草稿维度 / 最终维度 | 48 / 未冻结，须独立审查决定保留字段 |
| 同一有效池AST / 草稿融合不同向量 | 214 / 234 |
| 相同AST但LLM不同 | 12个向量组，涉及184个动作 |
| 真实 theta_prior | 未拟合，null |
| C: Feature-only / D: Feature+Prior | 均未执行，实际在线动作各0；不是已完成的零收益实验 |
| 完整回归 | 241项通过；补充前238项基线通过 |

总账见 [real_run_summary.json](../evidence/stage6_qwen_real/real_run_summary.json)，
逐次失败、原始响应和真实请求正文见 `real_llm/cache/`。
这里的回执是本次明确要求保存、冻结并复用的科研响应证据，不是可丢弃的临时缓存；不包含认证头。
主响应始终取首次通过本地校验的完整结果，重复请求不替换它。

## 协议、配置和凭据

`.env` 存在，未被Git跟踪，受 `second_point/.gitignore` 的 `.env` 规则保护。
只把配置载入进程；没有打印、记录或上传密钥、密钥哈希和真实认证头。
本地模型名与地址保持不变，原文件不修改。模型别名未绑定后端快照，不能声称远端模型版本已固定。
本轮保留配置中的北京 `dashscope.aliyuncs.com` 域名，
[官方调用示例](https://help.aliyun.com/en/model-studio/model-calling-in-sub-workspace)仍列出该地址；
[兼容说明](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope)同时介绍工作区专属域名迁移。
没有在本轮实验中切换端点，兼容性结论来自实际回执。

按[百炼官方结构化输出文档](https://www.alibabacloud.com/help/en/model-studio/qwen-structured-output)，
JSON Object只保证JSON语法，不能保证字段契约；Qwen-Plus系列支持在非思考模式使用它。
因此预先声明 `response_format={"type":"json_object"}`、`enable_thinking=false`，
并将既有完整输出schema附加到系统提示词；不假定该模型支持严格JSON Schema。
按[官方Chat Completions接口](https://www.alibabacloud.com/help/en/model-studio/qwen-api-via-openai-chat-completions)
及[思考模式说明](https://www.alibabacloud.com/help/en/model-studio/deep-thinking)，直接HTTP请求的参数置于请求体顶层。
使用本地配置的 `temperature=0`、`max_tokens=2048`、非流式接口；温度0不保证重复确定性。
这些参数已经由真实响应验证兼容，不依赖“兼容接口”的名称推断。

原 `prompt_json` 默认没有发送完整字段定义。本次只增加可选的显式字段契约/思考参数，
用 `qwen-json-object-schema-prompt-v1` 及完整非敏感配置区分缓存身份，评分等级、校验规则、奖励和MR不变。
真实配置和请求计划见 `real_request_plan.json`；配置中预请求的能力标志没有被事后改写，实测能力证据是冒烟回执。

普通沙箱DNS不可用，输入准备在发起API请求前中断，改用获准网络环境继续。
首轮冒烟后出现一次本地收集接线错误，已修正并保留 `initial_run.log`；恢复复用了全部冒烟回执。
此中断没有丢弃或重发已完成请求。事件记录见 `execution_events.json`。
冒烟5个样本实际7次HTTP尝试；早期进度把样本数写成调用数的表述已纠正，以逐次回执总账为准。

## 失败、稳定性和语义质量

521次尝试中418次获得完整有效输出，103次未通过输出校验：
`OUTPUT_FIELDS` 55次，`DUPLICATE_JSON_KEY` 16次，`UNMARKED_INTERPRETATION` 32次。
最后一类逐条检查均为摘要超过1600字符，不是已发现32处AST事实矛盾。
未记录HTTP、认证、超时、网络、拒绝或截断失败；不能将输出契约失败称为网络失败。
保留9个不可用主响应、1个不可用重复响应，不补零、不人工修补JSON、不加第四次尝试。
没有根据结果放宽字段或长度约束；后续若改善输出契约，须另立版本并保留本轮证据，不能覆盖本次失败。

四项融合特征及优先级均不是常量，未发现与AST数值列精确重复，四项LLM列之间也不完全相同。
389份有效主响应的解释文本没有逐字重复，但这不证明解释具有实质差异。
`constraint_interaction` 与既有 typedef MR/结构族 one-hot 的Pearson相关系数约0.951459，存在明显冗余疑虑。
评分范围也偏窄，完整分布、同MR/族统计和逐列相关性见
[质量分析](../evidence/stage6_qwen_real/llm_feature_analysis.json)及
[补充检查](../evidence/stage6_qwen_real/semantic_quality_addendum.json)。

13/30的五项完全一致率说明重复稳定性有限；不能把新增向量差异直接解释为新增语义信息或缺陷触发能力。
ID存在和fact_id/value相等只证明局部可检查事实一致；不能证明所引因果边支持相应复杂度等级，
也不证明自由文本的所有推测正确、程序无UB或完整C11语义正确。无效输出可能在事实检查前早退，不能替它们背书。

## 必须由用户完成的独立审查

[15项审查入口](../evidence/stage6_qwen_real/human_review/README.md)按原规则固定：每族action_id字典序前三项。
没有因失败或评分挑换样本；15份主响应均有效。
每项包含主响应、两份重复响应、完整源码/节点/关系/事实投影以及空白审查栏。
`semantic_review.template.json` 的 `reviewed=false`，审查人、结论、理由和保留字段均未代填。
请独立核查五项等级是否有具体语义依据、证据边是否相关、是否只是模板或MR类别的复述，并审视重复不稳定性。

暂停依据是本次用户要求第5、6项，以及既有 `llm_frozen.freeze()` 的独立语义审查绑定合同。
不是让LLM或本次执行代理替代独立审查。只有用户完成固定15项实质审查后，才可冻结共同完整可用池、
选择固定融合字段并拟合真实先验。若有不支持或不可判断的结论，应如实记录，当前合同拒绝冻结。
目前389条草稿融合记录仅供审查，不是正式冻结结果。
固定15项属于抽样审查，不能把它描述为389份解释全部通过逐项人工验证。

## 后续未执行项和工程比较边界

真实先验贡献、C/D两组各100轮、真实在线模型恢复及四组完整结果比较均未执行，不能报告为通过。
后续C/D须使用同一冻结完整可用池，保持 λ=0.8、κ=1.0、随机种子20261130和原奖励规则。
如出现需要实质语义复核的真实诊断异常，仍由 SemanticReviewGate 在COMPLETE前暂停，不能自动赋缺陷奖励。
本次尚未启动这两组，因而没有可声称已独立复核的新增编译器异常。

| 组 | 真实动作 | 累计D | 累计E | 累计R |
|---|---:|---:|---:|---:|
| A Random，历史只读 | 100 | 0 | 77.330754945 | 15.466150989 |
| B CB-only，历史只读 | 100 | 0 | 99.707106781 | 19.941421356 |
| C CB+LLM-Feature | 未执行 | — | — | — |
| D CB+LLM-Feature+Prior | 未执行 | — | — | — |

历史A/B使用原398候选池；本轮拟议完整可用池389。即使后续C/D完成，也须注明候选池差异，
不能直接从跨池的四组描述性结果得出LLM或先验的因果优势。

## 复现与保护检查

入口复用现有输入构造、提供器、缓存、质量分析、融合与冻结模块，只增加真实续跑接线。
主评分固定4路并发，冒烟与重复串行；重试合同仍为最多3次、等待1/2秒，首份有效主响应固定。
`cache_resume_validation.json` 在禁止调用提供器时重读428份回执，缓存命中428，新增网络请求0。
这是响应缓存恢复验证，不能冒充尚不存在的真实在线模型恢复。

13MB重复索引无损归档为确定性gzip，不重写原阶段6归档清单。新克隆先执行：

```bash
python3 second_point/tools/restore_evidence.py --manifest second_point/evidence/stage6_qwen_real/archive_manifest.json
```

恢复工具新增可选清单参数，默认行为不变；检查记录见 `archive_validation.txt`。
完整回归、只读检查和凭据检查分别见 `all_tests.txt`、`readonly_check.json`、`credential_scan.json`。
原始种子、GCC/Clang、runtime、libclang及原阶段6证据未改写；用户原有删除项和backups不纳入提交。
未增加MR、调整奖励、搜索超参数或进入阶段7。当前停在用户独立审查门。
