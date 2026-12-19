# Qwen3.7-Plus 冻结面板特征复测

## 首批失败归因

直接检查首批 `/tmp/legal-feature-real-qwen37.json`，使用冻结清单中的源码参考重计 11 次 Schema 合格调用的 66 个字段。10 个参考为真的字段全答 `true`，56 个参考为假的字段全答 `null`，没有 `false`，也没有参考为真但弃权的字段。首批结果支持“未报告关系缺失”的行为描述。它不能证明某个提示词措辞导致了该行为。首批合格回答中有一项不受静态证据支持的类型陈述，来自 `unsigned_switch.c` 的嵌套 switch 见证。

其余 5 次调用只保存了 `INVALID_SCHEMA`，对应的原始响应、失败字段和 Token 用量无法恢复。旧模型收到的是正向见证列表，缺少源码、逐字段定义和“面板范围已完成扫描”的合同说明。历史档案见 [首批汇总](../qwen37_real_feature_audit/verified_summary.json)。

## 六项特征与事前证据

全部是文件级存在性问题，有定义域的合法 C11 文件均可问。初始 Prompt 没有逐条定义。当前 Schema 为每项提供严格定义，与系统提示一起发送。当前输入带冻结源码、原 SHA-256 和现有 libclang 见证的节点种类、字节偏移及可得属性，评分参考清单不随请求发送。

| 字段 | 严格含义 | 源码对照与 AST 依据 | 面板内可由 AST 确定 |
| --- | --- | --- | --- |
| `enum_array_bound` | 变量声明符的数组界表达式引用枚举常量 | `enum_array_bound.c` 与 `enum_shared_bound.c`，枚举声明绑定、VAR_DECL、声明符括号范围 | 是 |
| `enum_static_assert` | 静态断言使用枚举常量 | `enum_assert.c`，枚举声明绑定、STATIC_ASSERT 祖先 | 是 |
| `enum_case` | case 标签的表达式引用枚举常量 | `enum_case.c`，枚举声明绑定、CASE_STMT 标签子树 | 是 |
| `enum_initializer` | 变量初始化器使用枚举常量 | `enum_initializer.c`，枚举声明绑定、VAR_DECL 的初始化器部分 | 是 |
| `nested_switch` | 一个 switch 的 AST 祖先中存在另一个 switch | `unsigned_switch.c`，内外 SWITCH_STMT 及外层字节偏移。`switch_boundaries.c` 是独立 switch 的反例 | 是 |
| `same_scope_compatible_typedef` | 同一作用域中的同名 typedef 重声明具有相同 canonical 底层类型 | `typedef_redeclaration.c`，TYPEDEF_DECL、作用域身份、前次声明及 canonical 类型 | 是 |

六项都允许 `present`、`absent`、`unknown`、`not_applicable`。前两者分别对应 `true` 和 `false`。未出现指支持范围内的完整投影未发现关系。遇到证据不完整、源代码情况与投影不一致或含义未决时用 `unknown`。需超出问题定义域才用 `not_applicable`。八份冻结文件均在定义域内，缺少某种语法节点时仍可回答存在性。三个见证属性可各自为空。例如嵌套 switch 没有 typedef/枚举绑定偏移，不能补写一个类型或偏移。

六项都已有确定性基线。真实模型在本面板提供的是结构化证据转述与核验能力的测量。它不能证明 LLM 能补充静态分析遗漏的语义依赖。若独立评价高层价值，可另对静态分析弃权的上下文关系预设源码级参考，并测定模型能否提供可验证的新证据。现有复测未引入这种任务，也不评价缺陷发现。

## 请求、证据和固定口径

百炼文档列出 Qwen3.7-Plus 系列支持严格 JSON Schema，具体快照支持设定 `enable_thinking=false`。复测通过兼容 Chat Completions 发送 `response_format.type=json_schema`、`strict=true`、`enable_thinking=false`，无自动回退及重试。云端能否接受本次 Schema 需由真实回执验证。 [结构化输出](https://www.alibabacloud.com/help/en/model-studio/qwen-structured-output/) · [思考模式与快照](https://docs.modelstudio.console.alibabacloud.com/en/model-studio/deep-thinking)

本地分别核对 JSON、必要字段、枚举、属性类型及证据绑定。真值需要与该字段关联的见证，未知或不存在的见证、重复见证、错误属性各有单独记录。Schema 失败保留首个可定位字段路径和失败原因，非法 JSON 保留根路径。JSON 及 JSONL 只写本机，文件权限为 0600。它们记录脱敏响应、返回模型 ID、服务端用量、可得的缓存及推理细分、耗时和 HTTP 异常回执。不要提交原始运行文件或凭据。每次最多 16 次请求。已存在的输出或日志路径不会覆盖。只有 STARTED 的日志项可能已发出请求。

| 指标 | 首批真实值 | 整改后真实值 |
| --- | --- | --- |
| Schema 通过 | 11/16 | 待复测 |
| 字段回答覆盖 | 10/96 | 待复测 |
| 已回答字段准确率 | 10/10 | 待复测 |
| 全部字段正确覆盖 | 10/96 | 待复测 |
| UNKNOWN | 56/66 合格字段，56/96 全部字段；另有 30 个字段不可评价 | 待复测 |
| 重复一致 | 可比较样本 3/8，一致 3/3 | 待复测 |
| 不受证据支持的属性陈述 | 1/31，跨全部已表达类型、绑定和作用域属性 | 待复测 |
| 特征准入 | 0/16 | 待复测 |
| Token 和实际扣费 | 旧程序未存档 | 等待服务用量及账号账单 |

回答覆盖只计明确存在或不存在。Schema 失败造成的不可用字段单列；不适用和未知单列。新报告另列请求级证据问题。准入要求返回模型身份符合、六项均正确且证据绑定检查通过。合法六维向量实际接入了 7 维和 8 维 LinUCB 离线接口。未知、不适用或缺见证均无法准入。模型没有更新，接口测试不提供真实策略价值证据。

本轮运行了新版 CLI 的无 API 路径，8 份冻结源码哈希及 AST 投影均通过，AST 和 Mock 各为 48/48。Mock 只用于确定性对照。测试中的传输替身只检查协议、取证和失败路径。当前进程无 API 配置，本轮未付费调用。扣费需结合账单及对应请求时间和用量。价格表中的地域、分档、缓存、折扣和免费额度均可能改变实付金额。 [百炼价格及计费](https://www.alibabacloud.com/help/zh/model-studio/model-pricing)

## WSL 复测命令

在已导出 `LLM_API_KEY` 的同一个 WSL 终端中执行。命令只指定公开配置，保留原始两批结果的独立身份。

```bash
cd /home/pyx/edgm-experiment
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1 \
LLM_MODEL=qwen3.7-plus-2026-05-26 \
LLM_OUTPUT_MODE=json_schema LLM_ENABLE_THINKING=false \
PYTHONPATH=second_point/src python3 -m edgm_second.real_feature_audit \
  --provider api --output /tmp/legal-feature-real-qwen37-retest.json
```

结果中的 `baseline` 和 `real_summary.metrics` 分别保存首批分母和复测指标。Token 用量见 `real_summary.token_usage`。原始请求回执与中断状态见同名 `.requests.jsonl`。
