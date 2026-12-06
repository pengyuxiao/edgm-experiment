# C11 语义蜕变策略规范修订

[修订工作簿](../蜕变策略_语义规范修订版.xlsx)为 MR01–MR60 逐条记录语言类别、C11 条款、合法类型形态、AST 事实、独立判断前提、邻接对照、诊断义务与实验预期、证明界限、历史状态、语义重叠、第一研究点区别、不支持结构和依据。原表工作表保留原始六列及 60 条数据值，包括原来空白的完成栏。新表另有 23 条公开案例及阅读说明。修订版重建工作簿容器，未复制源文件的作者、本地路径等办公元数据。原始《蜕变策略.xlsx》的 SHA-256 为 `0cdf8c12500058a0e9baf3f8ed5b6ecbaf561e9724594467f6d962a4febee62d`，修订前后相同。

## 文献与标准依据

| 来源 | 方法与观察对象 | 对本研究的作用 |
| --- | --- | --- |
| **CERTest**，IEEE TSE 51(2)，2025 | 公开摘要以编译器错误恢复诊断为观察对象，通过程序变异配置、多样性选择及差分观测识别问题 | 帮助区分首个独立约束错误、恢复衍生消息及相关工具失败。论文的差分发现属于其自身配置，本研究仍要求独立 C11 依据。 [IEEE Computer Society](https://www.computer.org/csdl/journal/ts/2025/02/10794601/22AQB0MY3ra) |
| **DIPROM**，IEEE TSE 48(11)，2022 | 公开摘要通过多样性引导的变异得到对警告敏感的程序，比较不同编译器的警告 | 多样性应按语义情境解释，单纯区分源码哈希不足以证明结构覆盖。论文的告警观察口径独立于本项目的 error/fatal 范围。 [IEEE 出版记录](https://ieeexplore.ieee.org/document/9566830) |
| **High-coverage metamorphic testing of concurrency support in C compilers**，STVR，2022 | 从 C 并发模型的形式化描述生成带预期的测试，再使用保持有关语义的变换扩展覆盖，并按实现观测评估 | 支持先界定可证明的语义前提、变换和 Oracle，再报告覆盖。并发运行行为与本研究前端诊断使用不同的判定对象。 [作者公开全文](https://www.doc.ic.ac.uk/~afd/papers/2022/STVR.pdf) |
| **Finding and Understanding Bugs in C Compilers**，PLDI，2011 | Csmith 生成可用于执行结果差分的 C 程序，在支持范围内排除影响比较的未定义和未指定行为 | 为合法种子及明确前置条件提供方法论依据。Csmith、CsmithEdge、变换后 P0 与 P1 分别保留自身的生成和准入证据。 [作者公开稿](https://users.cs.utah.edu/~regehr/papers/pldi11-preprint.pdf) |
| **CTHist**，Internetware，2024 | 公开摘要描述历史结构、AST 变异和对优化后结果的差分比较 | 用于理解历史知识与优化相关观测的边界。此处历史案例仅做语言规则和证据归类，不生成标签、候选或自动化搜索。 [ACM 出版记录](https://doi.org/10.1145/3671016.3671387) |

CERTest、DIPROM 和 CTHist 的整理限于可获得的出版方摘要。C4 和 Csmith 使用作者公开稿。

WG14 N1570 §5.1.1.3 对含语法规则或约束违反的预处理翻译单元或翻译单元规定至少一条诊断，未指定严重性、逐目标报错数和精确坐标。以 MR59 为例，取址和 `sizeof` 的约束分别适用。两个精确目标都是实验期望，单个诊断仍可能满足标准在翻译单元层面的最低义务。以 MR19 为例，先证明对象身份、声明位置和数组常量界，再区分同作用域的 §6.7p4 约束与 §6.2.7p2 的不兼容后果。 [WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)

GCC 测试套件用 DejaGnu 指令区分构建模式、编译选项、目标适用性及诊断期望，`dg-error` 和 `dg-warning` 分别描述测试约定。指令可指定行及目标条件，该约定不构成 C11 规定的报错位置。研究保留原有 error/fatal 范围、warning 过滤、物理字节锚点和精确比较，不引入 Werror 或 ±1 行列容忍。四类评价分别为实际诊断与独立 Oracle、跨编译器、同编译器跨优化等级、同编译器跨版本。语法检查与实际编译分开解释，优化相关证据以实际执行相应阶段为前提。 [GCC C Tests](https://gcc.gnu.org/onlinedocs/gccint/C-Tests.html) · [GCC Directives](https://gcc.gnu.org/onlinedocs/gccint/Directives.html) · [研究实施计划](SECOND_RESEARCH_IMPLEMENTATION_PLAN.md)

## 公开案例的语义与证据归类

“公开案例依据”表列出 8A 保存的 23 条记录，分别记录表观诊断类别、标准模式、语义族、条款、报告版本、原始官方来源、证据等级及已有观测。编译器报告版本与精确受影响构建是独立字段。8A 的 21 条范围内记录包括 15 条误拒和 6 条缺失或不完整错误，其中含本研究严格 C11 条件之外的模式。另两条为语言解释待定。历史准确受影响构建绑定和生产正例均为零。 [8A 知识库](STAGE8A_HISTORICAL_DIAGNOSTIC_BUG_KNOWLEDGE_BASE.md) · [证据等级](../evidence/stage8a/evidence_grades.json)

| 语义组 | 报告及适用范围 | 证据解释 |
| --- | --- | --- |
| 声明身份与数组派生 | Clang #39272 涉及嵌套 tag 的原型作用域，#39491 涉及原型数组星号界，均是 C11 可比线索 | 已存报告和症状观测支持学术分类；受影响构建来源和独立正式 Oracle 仍缺失。 [#39272](https://github.com/llvm/llvm-project/issues/39272) · [#39491](https://github.com/llvm/llvm-project/issues/39491) |
| 原子类型与表达式值类别 | 部分 C11 案例涉及原子初始化和类型转换。#179403 的原子函数结果解释待定，#60171 带 GNU 语句表达式 | 保存措施包括区分 C11 条款、扩展前提和待核语言解释，避免用共同的 “atomic” 标签消除差异。 [#179403](https://github.com/llvm/llvm-project/issues/179403) · [#60171](https://github.com/llvm/llvm-project/issues/60171) |
| 标准与扩展演化 | #207357 涉及 C23 固定底层枚举和泛型。#92847 是 C23 数组 typedef 限定相关记录 | 按对应语言模式解读。C23 或 GNU 的表观误拒不能自动归入固定 C11 合同。 [#207357](https://github.com/llvm/llvm-project/issues/207357) · [#92847](https://github.com/llvm/llvm-project/issues/92847) |
| 附加诊断与实现策略 | GCC PR111708 涉及遮蔽声明及链接冲突，C11 §6.2.2p7 涉及同一翻译单元内混合链接的未定义行为 | 上游补丁支持 GCC 策略变化。已存结果中还有先行错误，新增报错与标准最低诊断义务需单独判断。 [GCC 修复提交](https://github.com/gcc-mirror/gcc/commit/1f186f64b8602d74769af4a6250255e51227f744) |

各记录用于规则解释、对照设计的评价口径和论文背景。没有转入生产训练、奖励或新增测试标签。

## 60 条 MR 的修订边界

MR01–03 对照现有受限原生入口及历史见证。MR04–60 对照受限配方、P0 AST、合法控制字段和独立重放逻辑。当前软件只允许证明已建模的作用域、类型、位置与依赖形态。原生适用性、跨过程影响及未建模结构保留限制。共有 **3 条复用并验证、49 条严格通过、5 条目标拒绝但精确位置待复核、3 条固定 error-only 合同受限**。MR05 的 V1 和遗留 V2 历史证据分别注明。历史 NORMAL 计的是现有实验预期一致的动作。 [配方](../src/edgm_second/stage7_recipes.py) · [V1 见证与重放](../src/edgm_second/stage7_mr.py) · [7A 注册表](../evidence/stage7a/mr_registry.json) · [8B 逐项统计](../evidence/stage8b/per_mr_statistics.json) · [8R 实现审计](../evidence/stage8r/all_mr_audit.csv) · [9A-R 审计](STAGE9AR_EXISTING_ARRAY_IMPLEMENTATION_AUDIT.md)

邻接对照在同一语义边界中保持待检查用途，解除目标约束冲突，并在约定条件双端验收。工作簿的“对照要求”列同时给出已有配方控制字段或既有三条原生策略的引用。形态要求属于语义规范，历史通过状态来自原存证据。原有 60 条 MR、Oracle、LinUCB、LLM 和联合奖励均保留。10,325 个 V1 和 271 个历史 V2 实验未重新执行。

## 公共类型分析修正及验证

现有原生数组分析模块现在输出 `native-array-analysis-v2`。已存 `v1` 图与统计继续作为 9A-1 的历史证据。

| 实际修正 | 核验重点 |
| --- | --- |
| 主文件 AST 解析使用同一份已读取字节快照，SHA-256 基于这些字节。提供 `validate_cached_source` 验证解析图版本、源路径与当前 SHA-256。 | 在读取后、解析开始前用测试夹具替换磁盘文件，确认 AST 和哈希仍来自同一快照，并拒绝对当前不同源码、异路径或旧图版本的缓存。 |
| 类型层按指针到被指类型、数组到元素的顺序保留。分离 libclang 报告的限定符与 C11 生效层，数组限定沿数组传至元素，在指针对象处停止传播。 | 合法数组 typedef 的元素是 const volatile 指针，指针所指的 int 仍未限定。对照的指针数组元素指向 const int。 |
| 绑定分别保存实际声明和 canonical 声明的位置与图内身份，记录词法和语义作用域。重声明边使用 canonical 游标。 | 同名遮蔽和同一实体的重声明使用真实游标比较，不用名称匹配。 |
| 数组参数记录书写类型、canonical 函数原型参数以及可从方括号前缀推导的参数对象指针限定。 | `static restrict` 在前缀时单独记录，边界表达式内的 `sizeof(const int)` 不赋予参数指针 const。签名和参数对象分别验证。 |
| 用图模式标记区分主文件直接语法事实与运行期影响闭合。初始化中的数组行衰变保留原数组身份。 | 数组行初始化新指针可绑定回原声明。后续经该指针的访问只记录 AST 直接绑定，运行期传播标为 `NOT_COMPUTED`。 |

最小合法 C11 样例的预期在测试中独立写明。验证命令如下，共 13 项通过，其中 11 项是数组分析测试（含 4 项新增），2 项检查共享 AST 入口的既有行为。合法样例在 GCC 和 Clang 中继续使用既有语法检查命令。

```bash
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_native_array_analysis \
  test_foundation.FoundationTests.test_ast_utf8_byte_positions_and_depth \
  test_foundation.FoundationTests.test_header_same_basename_filtered_and_tu_traversed
```

工作簿通过 ZIP 完整性、OOXML 解析及逐表单元格回读，核对 60 条编号与名称、15 个规范字段、23 个公开案例及源表值。解析图验证仅绑定主文件快照，包含头文件和工具链依赖的完整缓存身份仍需调用方验证。跨过程指针别名、宏展开、复杂 VLA 与完整运行期影响仍是未解决边界。未跟踪的遗留 MR05 V2 和旧编译回执保留在原处，其类型适配与回执身份属于后续工作。 [公共分析模块](../src/edgm_second/native_array_analysis.py) · [独立测试](../tests/test_native_array_analysis.py)
