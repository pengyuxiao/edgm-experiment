# MR V2 独立规则入口

24 条规则各有一个 Python 模块。V2-01 至 V2-08 保留现有受限源码规则。V2-09 至 V2-24 只有规范与可执行的合法 AST 回归，其中 V2-10 的标准诊断义务仍待厘清。完整实现仍为 **8 条**。每条规则的名称、所需语义事实、拒绝条件、标准条款及模块路径以 [24 条 MR Excel 汇总表](MR_V2_RULE_WORKBOOK.xlsx) 为索引。原 [规范表](MR_V2_SPECIFICATION_MATRIX.csv) 和 [研究对照矩阵](MR_RESEARCH_CORRECTION_MATRIX.csv) 继续提供完整研究依据。

```text
second_point/
  src/edgm_second/mr_v2/
    v2_01_subscript.py ... v2_08_generic_match.py
    v2_09_call_arity.py ... v2_24_atomic_specifier.py
    rule_cli.py       # 命令行输入输出与固定回归
    native.py         # 公共源码、AST 与单规则见证
    integration.py    # Oracle 序列化及已有回执评价
    registry.py       # 旧批量调用兼容索引
  tests/mr_v2/
    test_v2_01_subscript.py ... test_v2_08_generic_match.py
    test_rule_commands.py
  docs/
    MR_V2_RULE_WORKBOOK.xlsx
```

## 输入、输出与回归

从仓库根目录运行。无参数时打印该规则的全部规范。指定 `--fixture` 时，已实现规则按原 Oracle 重放固定 P0/P1 及两款编译器的已保存回执，依赖原始归档路径和已绑定的驱动身份。规范规则用本模块中的合法 C11 源码及事先指定的 AST 角色做回归。两种模式都由 libclang 做静态分析，均不启动 GCC 或 Clang 编译进程。规范规则的回归只确认合法 AST 形状，尚无源码变换或负例 Oracle。

```bash
PYTHONPATH=second_point/src python3 -m edgm_second.mr_v2.v2_01_subscript --fixture
PYTHONPATH=second_point/src python3 -m edgm_second.mr_v2.v2_09_call_arity --fixture
```

已实现规则另外支持 `--source`、`--offset`、`--output`。输入为单个合法 C 源文件、目标节点的物理字节偏移（从 0 起算）、一个未存在的变体输出路径。合格时写出该变体，并在 stdout 输出独立 Oracle 的 JSON。证据不足时以 `UNKNOWN` 和原因退出，未创建变体。V2-05 另需 `--target-model` 提供既有格式的目标身份和位宽事实。使用有界 runtime include 路径时，可通过 `--runtime-header-sha256` 绑定头文件。每次显式处理一个已知位置。

## 复用与实际精简

第一研究点使用独立入口，把定位和变换交给各策略。它的 AST 与重写工具展示了按主文件和字节区间处理源码的做法。第二研究点复用已有 `ast_extract`、`active_enrichment.apply_edits()` 与公共类型规则。源码编辑附带原始文本匹配和映射，便于追溯 Oracle。 [第一研究点独立脚本](../../scripts/42_mutate_array_to_pointer_keep_subscript_adv.py) · [第一研究点字节重写](../../src/edgm/ast/rewrite.py) · [共享 AST](../src/edgm_second/ast_extract.py)

历史差分脚本的 GCC/Clang 归一化、关键字映射和 severity 过滤供流程对照。其比较以行及类别集合为主，并允许 unknown 通配。独立入口继续调用第二研究点既有的解析器、归一化和精确物理坐标比较。两点的历史解析代码和结果记录原样保留。没有新增解析器、容忍范围或归一化规则。 [历史差分](../../scripts/48_compile_diff_errors_norm.py#L152) · [现有解析](../src/edgm_second/diagnostic_parser.py) · [精确比较](../src/edgm_second/diagnostic_comparison.py)

- 源节点类型、位置角色和策略函数移入各规则模块。V2-01 的数组见证适配也移回自己的模块。兼容索引从这八个模块的本地声明派生，省掉第二份手写分派表。
- 规则命令直接把本地入口交给共用规划函数。固定回归及单动作规划无需事后人工签署，现有静态拒绝条件继续有效。
- 旧回执接口与新版自动评价共用一次绑定和解析。新接口避免先做旧比较再重复比较。正常 `MATCH` 自动记录，`MISMATCH` 归入疑似异常，`UNKNOWN` 留档。独立专家只用于疑似缺陷确认和论文抽样。历史资格文件和归档 API 保留，以便重放。 [Oracle 入口](../src/edgm_second/mr_v2/integration.py) · [自动评价](../src/edgm_second/diagnostic_evaluation.py)

## 本轮验证与实际限制

24 条独立回归入口均通过。八条已实现规则的 16 条负例历史诊断仍为 13 个 `MATCH`、2 个 V2-06 位置 `MISMATCH`、1 个 V2-08 内容 `UNKNOWN`。16 条规范模块的合法 AST 回归全部通过。单位置命令另用已有 V2-02 固定样本核对变体字节并验证不会覆盖已有文件。本轮未编译新 P1 或运行自主搜索。 [完整回归日志](../evidence/mr_v2_independent_rules/regression.txt)

尚需解决的是 V2-02 至 V2-05 的有代表性原生适用性，V2-06 位置合同的后续研究，V2-08 新合法结构与现有编辑器的差距，以及 16 条规范中确有研究价值的独立实现。当前 Excel 工作簿可用 `openpyxl` 通过 [导出脚本](../scripts/build_mr_v2_rule_workbook.py) 重新生成。历史数据、第一研究点、生产奖励和已有工作区改动保持原样。
