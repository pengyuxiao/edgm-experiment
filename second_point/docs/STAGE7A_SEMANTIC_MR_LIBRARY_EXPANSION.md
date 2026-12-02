# 阶段7A：语义蜕变策略库扩展验收

基准：`14e4e030020e028e0369f57c5ac743fa14ce962a`。设计清单唯一来源为用户的《蜕变策略.xlsx》，字节快照及哈希保存在 [source_workbook.xlsx](../evidence/stage7a/source_workbook.xlsx) 和 [design_inventory.json](../evidence/stage7a/design_inventory.json)。本阶段处理结束；未进入阶段7B或正式大规模缺陷检测。

## 结果与状态口径

全部60条均有可核验状态：MR01—03关联已有实现、标准依据和历史证据，未重新开发；MR04—60共57条均实现了受限语义结构识别、合法增强、源码变换和独立见证。57条分别运行最小样例与真实种子增强样例：

| 新MR最终状态 | 数量 | 含义 |
|---|---:|---|
| 严格验证通过 | 49 | 两种样例、两个编译器均满足目标类别和预先声明的精确锚点合同 |
| 目标拒绝成立、精确位置待复核 | 5 | MR14、41、45、55、56；保留真实位置差异，未放宽锚点 |
| 固定 error-only 合同限制 | 3 | MR23、34、46；语言约束成立，但编译器扩展接受或仅警告，不能计为双编译器通过 |

54条新MR得到双编译器目标拒绝，49条完整通过当前严格验证。更新表中的“完成”仅对3条复用及49条严格通过填写完成，其余8条保留实现完成与验收未通过的区别。不能将57条已写代码等同57条全部验收通过。

逐条编号、原始名称/变换/预期错误、C11条款、证明范围、运行目录与未通过原因见 [60条注册表](../evidence/stage7a/mr_registry.json)、[可读表](../evidence/stage7a/registry_table.md)、[更新Excel](../evidence/stage7a/蜕变策略_阶段7A更新.xlsx)。Excel保留原A—E列内容及顺序，更新F列完成情况并增加状态、验证、原因列；原用户文件未改动。

## 实现与证明边界

`stage7_recipes.py`为每个编号保存独立变换、合法对照、约束类别、条款、值传递模型及证明说明；共享的`stage7_mr.py`负责结构匹配、AST身份、影响闭合、源码映射与Oracle重放。不是将所有策略替换成一种通用语法错误。

识别器是**封闭语义片段的受限AST识别器**：核验完整片段语法、无宏替换、独有名字空间、实际libclang声明身份/类型/引用、外部引用闭合、原始插入/替换位置和文件哈希。任意更名的合法前缀可以识别；不依赖固定字段名字，但也不宣称已支持任意原生C程序中的通用候选提取。`general_native_candidate_extraction=false`。库可在这些已证明片段上复用，扩大任意源码形态仍需独立前置条件工作。

P0准入使用真实双编译器返回0记录，绑定P0哈希及源码未变状态；独立合法对照也通过双编译器。Oracle依靠P0的AST、固定语言规则和受限片段推导P1违反的约束，先写`Oracle.json`和`precompile_barrier.json`，随后统一执行器才编译P1。见证包含声明身份、全部目标、条款、S/P0/P1哈希、精确source_map及影响范围。禁止编译器调用的单元测试验证构造和重放不读取P1诊断。

该模型不证明任意C11程序的整体等价性、并发行为或全程序无未定义行为。取原种子的不可修改`int`形参读取，在原位置求值一次，通过已审计的值保持片段返回；证明限于有定义、单线程执行。未知源码编辑、宏、外部引用、类型或位置变化均拒绝。合法控制与负例覆盖界限，但不构成完整C11形式化验证器。

`MRRegistry(include_stage7a=True)`显式启用新增57项；默认注册表仍为旧3项。CandidateAction和统一执行器使用现有合同，新增诊断分类通过显式规则集启用，旧解析默认行为不变。`STAGE7A_VALIDATION`证据不具备真实缺陷奖励资格。

## 真实增强与语义依赖

未反复扫描50个种子等待原生候选；直接复用既有安全插入位置枚举，为57条分别生成真实增强P0。实验使用两个原始种子：`seed_0002_1430124932.c`与`seed_0004_1594631173.c`，保留原文件只读。每个MR一个最小样例、一个真实增强样例，合计114个最终选定动作。

每次增强只插入受限片段并替换一个实际原始读取，保存精确S→P0映射、实际AST依赖图及`original_computation_link.json`。后者核验原S运算节点的源码范围/节点种类在P0中的对应节点，并确认增强调用是其AST后代，避免仅凭文本声称接入计算路径。

真实增强的原始读取中43项为`argc`，14项为`p_9`，均接入原始二元运算；其中入口参数条件路径较简单，不能视作复杂核心算法依赖。逐项聚合见[source_adaptation_statistics.json](../evidence/stage7a/source_adaptation_statistics.json)。真实样例包含1/2级调用/类型传播，单元测试覆盖第3级并拒绝未证明深度。部分策略通过运行时对象、指针或函数路径传递原值；另一些约束只能通过`sizeof`、泛型选择或类型界限建立编译期类型到值关系，原输入仍由片段返回。每条`recipe.flow`明确区分这些关系。不能将未求值表达式宣传成运行时数据流，也不把局部片段、代码长度或重复目标数量宣传为深层复杂性。这里只验证两份原始种子的有限适配，未证明跨翻译单元、多种原生结构或广泛语义多样性。

## 编译器、诊断和位置合同

环境记录见 [environment.json](../evidence/stage7a/environment.json)：GCC15.1.0、Clang22.1.0、libclang18.1.3；使用现有runtime及`-std=c11 -fsyntax-only -w`。仅error/fatal，不使用Werror、pedantic或±1容忍。

Oracle的每个语义目标保存有限、精确的源码token起点集合。比较逐一核对类别和精确行列；集合在P1编译之前生成，不根据实测诊断扩充。C11不规定唯一诊断列，因此不匹配仅为待复核位置差异，不认定语言标准违规。

最终分类器`stage7a-c11-category-v3`从原始消息独立分类；unknown不能自动通过。通用“不是整数常量表达式”仅在精确字节位置落于P0 AST推导的位域宽度或case角色时细分，规则不读取MR编号或Oracle预期类别。分类器重放仅重新解释保存的stderr，不改原Oracle/目标。完整源码重放证书及随后哈希核验的分类重放分别保存在`source_replay_certificate.json`和`classifier_final_replay.log`。

5条精确位置差异：

| MR | 观察到的位置 | 当前处理 |
|---|---|---|
| MR14 | 两编译器指向关联case标签，预置目标为switch表达式 | 保留精确原始位置，待复核 |
| MR41 | GCC指向上游register声明；Clang指向取地址处 | 同上 |
| MR45 | Clang指向上游VLA typedef的界限；GCC指向对象初始化 | 同上 |
| MR55、MR56 | GCC指向上游typedef声明起始；Clang指向restrict使用处 | 同上 |

3条error-only限制：

- MR23：C11泛型关联要求完整对象类型；两编译器在本模式接受不完整关联。追加3种固定源码控制也均返回0。GCC和Clang官方实现记录说明后续标准把此特性作为旧模式扩展引入，诊断可为警告；`-w`下不能据此宣称漏报真实bug。
- MR34：枚举值超出本环境int表示范围，两编译器在固定参数下接受。不能改用字面量溢出等第二种错误强行取得拒绝。
- MR46：变长数组记录成员为C11约束违反，GCC文档明确允许GNU扩展；本实验GCC接受、Clang拒绝。保留不对称结果，不变更研究严重性合同。

逐条准确行列、类别、返回码及原始stderr在各case的`execution/`和[全部重放记录](../evidence/stage7a/all_attempts_replay.json)。异常候选见[归档](../evidence/stage7a/diagnostic_anomaly_candidates.json)，均未认定真实缺陷；没有伪造人工语义复核或缺陷奖励。

## 尝试历史与失败保留

共119个尝试目录，118个完成独立Oracle/CandidateAction，最终选择114个。早期MR06最小样例因匿名形参没有稳定声明USR被拒绝，修正为选择包围编辑位置的稳定具名声明后独立r2成功；原拒绝保留。

MR21初版int泛型控制使重复兼容关联同时产生多重匹配，改用double控制及default值保持路径，消除不必要第二原因。MR33初版非法数组类型造成Clang后续下标错误，改用类型界限到值的合法P0路径消除级联。两者r1与r2分目录，旧recipe定义仍可重放；不覆盖原Oracle或删除不利诊断。

早期case_summary的异常字段读取位置错误已修正；最终判定来自完整TestFeedback及独立重放，旧摘要不回写。并行libclang重放因ctypes开销中断改为顺序运行；一次报告聚合字段名错误修复后重跑。这些工程日志均保留，不能计作编译器崩溃。

## 测试、只读和复现

原基线256项通过；新增22项测试涵盖57项AST识别/Oracle、预编译屏障、合法及拒绝边界、位宽/数组界限/原子类型、精确位置分类、源映射篡改、旧注册表隔离、真实种子原运算链接及历史recipe重放。三批完整回归分别272、274、277项通过，最终 **278项通过（143.819秒）**，见[最终日志](../evidence/stage7a/final_all_tests.txt)。没有以实现镜像测试替代真实编译证据。

[只读核验](../evidence/stage7a/readonly_check.json)检查原tracked文件、50个原始种子、工具链/runtime及历史解压证据；只允许README与三个统一接口文件的本阶段修改。第一研究点、旧三MR、历史证据及LLM/Bandit/奖励模块保持只读。用户已有删除/未跟踪文件保留。凭据核验另见`credential_scan.json`，真实.env不跟踪、不上传；本阶段LLM请求0、Bandit轮数0、确认缺陷0。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m unittest discover -s second_point/tests -v
# 已有证据重放，无P1编译；更改任何绑定源码会拒绝
python3 -m edgm_second.stage7_audit --reuse-source-replay
# 新实验需独立revision；原始用户Excel应仍位于second_point/蜕变策略.xlsx
python3 -m edgm_second.stage7_run --numbers 4:20 --kind minimal --revision new_validation
python3 -m edgm_second.stage7_run --numbers 4:20 --kind enriched --revision new_validation
```

现有r1/r2目录不可覆盖。正式使用范围先保留49条严格通过策略；5条位置合同与3条扩展严重性问题不通过本轮强行解决。后续可在独立任务中扩大原生识别和依赖多样性；本阶段停止。

## 标准及扩展依据

每条具体约束和受限证明见60条注册表。标准使用[WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)，包括泛型6.5.1.1、类型/声明6.7及其子条款等；不以编译器是否拒绝替代标准判断。

MR23的扩展依据为[GCC N3260实现说明](https://gcc.gnu.org/pipermail/gcc-patches/2024-June/654270.html)及[Clang N3409实现记录](https://lists.llvm.org/pipermail/cfe-commits/Week-of-Mon-20250303/681905.html)。MR34警告级扩展参见[Clang22.1诊断文档](https://releases.llvm.org/22.1.0/tools/clang/docs/DiagnosticsReference.html)；MR46参见[GCC变长数组扩展文档](https://gcc.gnu.org/onlinedocs/gcc/Variable-Length.html)。官方文档用于解释实测接受行为，未添加研究合同之外的编译选项。
