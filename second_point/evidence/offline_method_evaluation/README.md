# 第二研究点离线方法评价

## 工具链

默认配置使用 GCC 15.1.0 和 Clang 23.1.8。正式 CLI 用一份冻结的合法控制源码验证了双编译器退出 0、源码未变化及 AST 成功抽取。回执保存完整 `--version`、目标三元组、Clang 观察到的提交前缀、预期完整提交、实际驱动路径和二进制 SHA-256。GCC 的 `--version` 未报告 Git 提交，驱动用 SHA-256 定位。libclang 18.1.3 继续作为单独的 AST 提取依赖。 [正式配置](../../config/environment.json) · [实际 CLI 回执](formal_cli_probe.json)

Clang 23 使用 llvm.org 的 Ubuntu 包，在已忽略的 `venv/toolchains/clang-23.1.8` 中解包。驱动脚本仅为其子进程配置共享库。可用 `EDGM_CLANG23_ROOT` 指向同样布局的独立安装。复现时，从[上轮官方包回执](../known_clang_diagnostic_regression/version_recheck_2026-12-18/local_receipts.json)选择 `packages` 数组中 `series == "23"` 的四个包，按其中 SHA-256 校验后用 `dpkg-deb -x PACKAGE ROOT` 解压到同一目录。Ubuntu 24.04 缺少系统 `libz3.so.4` 时，将 Ubuntu 的 `libz3-4_4.8.12-3.1build1_amd64.deb` 解到同一目录。此次取用的依赖 SHA-256 为 `67ceb432593fe62afbaf3bd85c73d46c66fa19433a6b58326a3248162f139b19`。旧 Clang 22.1.0 配置可通过 `--config second_point/config/environment-clang22.json` 显式选用。LLVM main 只在独立的版本复核中使用。 [驱动脚本](../../tools/clang-23.1.8)

CLI 的 `ready` 表示工具链、运行时和 AST 探测可用。现有诊断分类器仍基于旧版验证，23.1.8 回执的 `diagnostic_category_profile` 明确标为 `unverified`。正式 P0 检查已具备使用新版工具链的条件，MR 诊断自动计分仍需在新版上独立校准。三例已知诊断复现只提供各自消息的版本证据，覆盖不了 27 条 MR 的诊断类别。

## MR 与诊断覆盖

27 条规则继续保留。已有规则覆盖常量表达式、数组及 VLA、函数原型和调用、聚合类型、标签和作用域、typedef、泛型选择、原子及对齐等。局部 Oracle 可核验这些族中已有具体见证的约束，语言族覆盖与个体动作是否具备见证分开。复用冻结统计，57 对源码属于 27 个固定场景。旧 500 对的扩充侧只有 5 条具有静态适用基础。 [规则边界](../../docs/MR_DIAGNOSTIC_EVIDENCE_AND_STRATEGY_REVIEW.md) · [扩充侧工程核查](../../docs/MR_CORPUS_ENGINEERING_DECISIONS.md)

| 诊断维度 | 可独立评价的条件 | UNKNOWN 或合同边界 |
| --- | --- | --- |
| 合法程序误拒 | 已证明的合法对照、真实构建和完整错误回执可共同支持误拒核验 | P0 形式合法性或实现条件未闭合时保留 UNKNOWN |
| 无应有诊断 | 已证明约束违反，并绑定实际配置和未经抑制的完整回执 | V2-10 的强制义务未证。V2-18 的 `-w` 空回执证据不足。C11 的最低一条诊断义务应与项目 error/fatal 合同分开 |
| 内容 | 消息明示、可从独立静态事实核验的类别、类型、绑定或表达式角色 | 文本未表达、未建模、或目标归因不足都应保留相应弃权 |
| 类别 | 当前版本校准过的归一化及目标绑定 | 版本未校准、解析失败、歧义或无目标绑定须保留 UNKNOWN |
| 位置 | 项目事前精确锚点和物理坐标 | 位置合同差异单独记录。合理的语义对象可以位于冻结锚点之外 |
| 冗余 | 原始流、主诊断身份及重复信息可做技术复核 | 当前无完整的自动冗余 Oracle |
| 主附注归因 | 能绑定到源码实体的附注事实可手工或局部规则核验 | 附注角色、前定义和多个候选在一般情况下仍需独立判断 |

历史 114 条的项目分类为 87 条合同相符、9 条位置合同差异、6 条内容解析或归因缺口、4 条呈现问题、8 条证据不足。这是旧版本存档统计，真实独立人工诊断标签为 0。上一轮三个不同的已知症状已做版本复现。#253780 和 #253790 是两个新提交工单，分别基于已知议题的变体。截至 2026-12-19 工单均为 Open，开发者有版本复核请求，#253780 另有抄送，两个工单目前均无开发者确认。固定复测、变体、提交工单和已确认新缺陷分别计数。 [历史复核](../../docs/MR_ARCHIVED_DIAGNOSTIC_REVIEW.md) · [人工标签状态](../mr_foundation_close/unlabeled_scoring.json) · [#253780](https://github.com/llvm/llvm-project/issues/253780) · [#253790](https://github.com/llvm/llvm-project/issues/253790)

## 模型和奖励

离线 LinUCB 使用共享岭回归。对 d 维上下文初始化 A=I、b=0，得分为 xᵀθ+α√(xᵀA⁻¹x)，其中 θ=A⁻¹b。用 Cholesky 求解，观察到被选上下文的奖励 r 后更新 A←A+xxᵀ、b←b+rx。相同分数按种子随机打破平局，缺失奖励跳过更新。JSON 检查点保存矩阵、奖励向量、更新数、α 和随机数状态，读入时校验格式及正定性。 [离线实现](../../src/edgm_second/offline_bandit.py)

固定语义特征输入来自主文件 AST 的节点、枚举引用、声明作用域和兼容类型见证，可输出六个布尔字段。每个真实字段需提供可核对的见证 ID。严格 JSON Schema 限定字段、类型和见证。无效或缺失结果按已有 Provider 和缓存规则处理，缺失不会转换成 0。有效结果转换为 0/1 数值向量。缓存身份纳入输入哈希、Provider、prompt 和 Schema，独立复测请求与缓存回放分别记录。支持 Mock 及显式配置的 Chat Completions API。本轮只使用 Mock 与注入的 HTTP 测试替身。 [特征实现](../../src/edgm_second/legal_semantic_features.py) · [Provider 与缓存](../../src/edgm_second/llm_provider.py)

| 分量 | 定义及数据来源 | 取值 |
| --- | --- | --- |
| D(t) | 若独立诊断标签已确认为缺陷且其缺陷身份此前未计入，记 1。正常及重复确认记 0。独立身份来自判定材料，不能由候选消息自动生成。 | 0 或 1 |
| N(t) | 1/√(1+此前同语义签名的合格访问次数)。按签名统计新颖性。 | (0,1] |
| E(t) | 一致且合格的观测数 / 总尝试数，再乘 min(总尝试数 / 3, 1)。调用方提供隔离后的重复证据计数。 | [0,1] |
| R(t) | 0.60D+0.25N+0.15E，三项权重之和为 1。 | [0,1] |

UNKNOWN、未裁定差异、解析失败及无一致观测均记空奖励并跳过更新。合成测试覆盖初次确认 0.825、重复确认 0.225、正常 0.225 和弃权。已有线上奖励日志保留原有独立协议。

## 固定数据与离线对照

八份已存合法源码的 48 个特征逐字段与预先根据源码列出的参考值相符。8/8 次独立 Mock 重复一致，8/8 次缓存回放一致。源码参考测试的是 AST 见证及数据接口。对历史真实 LLM 的归档摘要，398 项中 389 项主响应通过输出校验，30 项独立重试中 29 项有效，其中 13 项分数与主响应相同。这些是旧合同的有效性及稳定性记录。语义正确率与真实缺陷识别准确率没有独立人工标签支持。 [固定对照结果](offline_results.json) · [旧真实响应摘要](../stage6_qwen_real/real_run_summary.json) · [旧重复记录](../stage6_qwen_real/llm_stability_analysis.json)

四组用同一份冻结特征矩阵和同一轮的完整合成潜在奖励表，种子 100–109，各 300 轮。Random 等概率选择。LinUCB 用二维基础上下文，Mock 特征组用语义块训练同一个学习器，融合组同时使用两块。模拟器预先规定奖励相关性，故指标评价学习行为及特征通道，真实缺陷收益和真实 LLM 的增量无法估计。

| 组别 | 平均模拟奖励 | 十个种子间标准差 |
| --- | ---: | ---: |
| Random | 0.5049 | 0.0222 |
| LinUCB | 0.6087 | 0.0235 |
| Mock 语义特征 | 0.6104 | 0.0240 |
| LinUCB + Mock 语义特征 | 0.6723 | 0.0182 |

同一入口在新的临时缓存上重复运行，结果 JSON 逐字节一致。未执行开放式缺陷搜索。真实案件的独立标签和动作反事实奖励缺失，无法评价真实收益、误报率、召回率及 LLM 增量。

## 运行

从仓库根目录运行，输出路径需为新文件。

```bash
PYTHONPATH=second_point/src python3 -m edgm_second.cli \
  --seed second_point/legal_relation_controls/enum_array_bound.c \
  --output second_point/evidence/formal-probe-new.json

PYTHONPATH=second_point/src python3 -m edgm_second.offline_evaluation \
  --output /tmp/edgm-offline-new.json
```

API 方式先在本地配置 `LLM_BASE_URL`、`LLM_MODEL` 与 `LLM_API_KEY`，再显式加 `--provider api`。可选 `LLM_OUTPUT_MODE=json_schema`。此路径只评价八个冻结合法输入的 AST 结构投影。可用 `--cache-dir` 保存客户端缓存供核验。将凭据留在环境中。Mock 为默认模式。

本轮运行了 LinUCB、LLM 和旧奖励模块的 68 项定向回归批次，其中包含早期五项新模块测试。新增 API 测试替身后，新模块 6 项测试通过。正式环境和双编译器源码保持的两项入口测试通过。
