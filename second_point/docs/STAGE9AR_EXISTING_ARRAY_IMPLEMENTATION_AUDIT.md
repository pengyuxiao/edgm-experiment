# 阶段 9A-R · 数组语义实现与遗留回执审计

审计开始时，本地 HEAD、远端跟踪引用和 GitHub `main` 均为 `1da00a7a646d3922f59232f3e4201fa4d45049c5`。在 8R 的原生搜索设计和 9A-1 静态清点基础上，本次核对已有产物的字节、声明身份、映射、类型、诊断和计数。**238 个 A 动作有独立保存的原始 AST 图支持，33 个 B 动作的实参来自真实原数组而调用来自追加探针。271 个动作的保存记录在所核字段上一致。** 本次仅读取已有输入、代码和记录并生成审计文档及统计，未重新解析 C、构造 C 程序、生成 Oracle、执行测试或调用编译器。 [8R 报告](STAGE8R_MUTATOR_AND_DIAGNOSTIC_CROSS_AUDIT.md) · [9A-1 报告](STAGE9A1_NATIVE_ARRAY_SEMANTIC_ANALYSIS.md) · [审计统计](../evidence/stage9ar/audit_statistics.json)

## 文件、入口与依赖

下表按物理行计数，包含空白行和注释。全部定义、方法、行号及导入语句随统计保存。

| 文件与行数 | 输入、输出和职责 | 主要依赖 |
| --- | --- | --- |
| `run_stage9a.py`，319 行 | 无类。`scan_seed:54` 读种子与运行时，返回静态清点及候选。`plan:107` 读工程分区，写冻结计划和原始 AST 清点。`compile_source:155`、`examine:165` 接收源路径或进程回执，分别构造编译观测与比较。`execute:181` 输入动作与环境，输出单动作证据。`run:263` 汇总正确性或探索。`protect:284` 核查历史文件。 | libclang 游标类别，`mr05_v2`、`mr05_v2_ast`、环境和执行模块、诊断解析与比较、SHA-256、进程池。 |
| `mr05_v2.py`，340 行 | 无类。`array_shape:28`、`binding_uses:35`、`declarator:49`、`initializer_edits:74` 将 P0 AST 转成受限类型、直接使用和安全编辑所需的事实。`subscript_plan:129` 与 `parameter_plan:201` 产生编辑、目标和对照计划。`enhancement:256` 生成追加探针的计划。`build_oracle:288` 返回见证和预期 P1 字节。`replay:316` 和 `check_control:321` 分别检查见证一致性和对照 AST。 | `ArrayGraph` 及其类型工具、libclang、`active_enrichment.apply_edits`、`source_edit.anchor/digest`。 |
| `mr05_v2_ast.py`，222 行 | `ArrayGraph:64` 以源路径及 runtime 建主文件 AST 索引。`identity:16`、`type_tree:24`、`shape:39`、`contains_array:48` 提取身份或类型。`physical:91` 与 `bound_tokens:148` 向编辑逻辑提供可信源码范围。`subscript:109`、`use:122`、`inventory:171` 输出使用链与结构清点。`adjusted:217` 对类型字典作参数调整。 | libclang、`ast_extract.main_file_nodes/parse_translation_unit`。 |
| `test_mr05_v2.py`，156 行 | `NativeArrayMRTests:14` 有 12 个测试。`build:22` 从临时 C 样例和意图生成见证与字节，`verify_controls:90` 检查对照。覆盖 V2 绑定、类型、变换、隔离与锚点。 | unittest、mock、临时目录、V2 模块、`compare`、V1 注册表和配方。 |
| `native_array_analysis.py`，386 行 | `analyze_file:384` 以源路径与 runtime 输出只读 AST 图。`ArrayAnalysis:64` 维护游标索引。`type_fact:17`、`operator:53` 提取类型及操作符。`binding:107`、`base_operands:116`、`origin:125`、`access:134`、`pointer_destination:162`、`parameter_declarator:179`、`call_target:198` 向 `run:214` 提供关系证据。 | libclang 18（含操作符 C API）、`ast_extract`、`semantic_profile.CursorIndex` 与类型/操作符集合、`source_edit.digest`。 |
| `test_native_array_analysis.py`，160 行 | `NativeArrayAnalysisTests:59` 有 7 个测试。`graph:64` 从手写合法样例取得图，逐条检查类型、作用域、指针流和调用。历史 `test_fixtures_legal_in_both_compilers:72` 核验四份合法样例，本轮只读源码。 | unittest、临时目录、环境检查与进程执行、`analyze_file`。 |

[运行器](../scripts/run_stage9a.py#L54) · [V2 语义](../src/edgm_second/mr05_v2.py#L28) · [V2 AST](../src/edgm_second/mr05_v2_ast.py#L64) · [V2 测试](../tests/test_mr05_v2.py#L14) · [9A-1 模块](../src/edgm_second/native_array_analysis.py#L64) · [9A-1 测试](../tests/test_native_array_analysis.py#L59) · [逐定义清单](../evidence/stage9ar/audit_statistics.json)

## 两套静态分析的共同点与边界

| 能力 | 遗留 V2 | 9A-1 |
| --- | --- | --- |
| 类型与声明 | `type_tree:24` 对 canonical 数组与指针递归建树，`shape:39` 取连续数组界，`contains_array:48` 的入表检查至多越过一层指针。`ArrayGraph.inventory:171` 从 VarDecl、ParmDecl、FieldDecl 及底层 typedef 类型取图；`scan_seed:54` 的候选只看数组 VarDecl/ParmDecl，`array_shape:28` 再限制为二维至五维正界及非 volatile 整数叶。 | `type_fact:17` 逐层列出数组与指针、常量界与未知界、书写和 canonical 形式以及限定符。`ArrayAnalysis.run:230` 同时记录作用域、链接性、函数和 typedef。录入可穿过多层指针。 |
| 身份、同名对象及下标 | `identity:16` 优先 USR，无 USR 回退到种类、偏移。`ArrayGraph.__init__:65` 按声明身份索引引用，父子关系只用游标哈希。`subscript:109` 分辨指针侧和整数侧，`use:122` 从引用向上跟踪作为基操作数的下标链，并取括号位置。 | `binding:107` 记录实际及 canonical 游标、USR、文件与偏移。`CursorIndex.get:44` 在哈希桶内比较真实游标。`base_operands:116` 和 `origin:125` 从下标回溯基操作数，`run:292` 保存操作数、结果、深度及绑定。 |
| 限定及衰变 | `type_tree:24` 记录指针层限定符及叶 const/volatile，数组节点只存界和元素。`use:122` 的 `array_decay` 来自数组引用加下标链或终点指针类型，`converted_type` 是沿链走到终点后取到的类型。 | `type_fact:17` 将数组层由 libclang 暴露的元素限定沿数组传播，到指针层停止。`run:311` 检查隐式包装前是数组且包装后为匹配的元素指针，存前后类型和消费节点。 |
| 参数调整与调用 | `adjusted:217` 从树移除最外数组界或去掉指针顶层限定。`parameter_plan:201` 只处理私有唯一函数定义中的受限形参；`call_sites:171` 要求直接调用与真实数组实参。 | `run:263` 将 ParmDecl 类型与 canonical FunctionProto 对照，`parameter_declarator:179` 单独记录外层方括号 token。`call_target:198` 区分直接调用和可解析的函数指示式，普通函数指针保留未知目标。`run:352` 可记录头文件原型与实参的对应。 |
| 宏、外部引用、闭合 | `physical:91` 拒绝非主文件或与宏展开相交的编辑和使用范围。`private:100`、`binding_uses:35`、`call_sites:171` 排除外部链接、部分下标、直接元素取址及间接调用等风险。 | `location:88` 标注宏相交并兼顾零宽范围。`run:245` 和 `run:280` 记录外部、未知形参值和宏等限制。`access:134`、`pointer_destination:162` 与边表暴露直接语法使用；`summarize:51` 汇总阻断项。 |

重复集中在主文件遍历、数组类别与 canonical 类型遍历、去包装、声明索引、下标操作数识别、宏标注、参数关系及使用点提取。两者共用 `parse_translation_unit:6` 和 `main_file_nodes:14`，各自建立图，V2 消费带编辑约束的类型与依赖数据，9A-1 输出一般清点。现有 9A-1 对照不是第二套编译器 AST，它是同一 libclang 基础上的独立保存结果和不同绑定实现。脚本间无相互导入。 [AST 入口](../src/edgm_second/ast_extract.py#L6) · [9A-1 索引](../src/edgm_second/semantic_profile.py#L38) · [9A-1 汇总](../scripts/run_stage9a1.py#L51)

### 静态评审发现

- **V2 数组层限定可能丢失。** `type_tree:24` 丢弃数组层的限定信息，`shape:39`、`array_shape:28` 仅用逐层取得的叶类型判断 volatile，`array_leaf_spec:121` 借叶拼写重建 typedef 派生。若 libclang 将数组 typedef 的元素限定暴露在数组层，V2 的树比较和重建无法保证保留该限定。9A-1 的 `type_fact:17` 明确保留传播，测试 `test_array_kind_bounds_order_and_typedefs:82` 包含限定数组 typedef。此次未验证某条历史动作因此产生错误。 [V2 类型树](../src/edgm_second/mr05_v2_ast.py#L24) · [V2 重建](../src/edgm_second/mr05_v2.py#L121) · [9A-1 合法样例断言](../tests/test_native_array_analysis.py#L82)
- **V2 衰变与参数签名信息精度有限。** `use:122` 的衰变布尔值无法逐级区分衰变和结果值，`adjusted:217` 假设树信息足以表示调整结果。B 用 `call_sites:188` 的结构相等作保守准入，用 `parameter_plan:212` 排除外界限定及非纯数字写法。完整的 C11 兼容性尚未实现，调整也没有读取 FunctionProto 作独立交叉检查。9A-1 的 `parameter_declarator:189` 扫描完整方括号 token，嵌套界表达式中的 `const` 等 token 可能被误归为指针限定。保存的 100 条 9A-1 调整是简单的 `char *[]` → `char **`，该缺口未在这些记录中触发。 [V2 使用链](../src/edgm_second/mr05_v2_ast.py#L122) · [V2 参数约束](../src/edgm_second/mr05_v2.py#L171) · [9A-1 方括号记录](../src/edgm_second/native_array_analysis.py#L179)
- **两套闭合均有限。** 共用遍历剪掉头文件子树，V2 的 `binding_uses:35` 只检查主文件已索引引用及紧邻上下文，无法排除已逃逸的运行期别名、内联扩展或未入图的使用。可见的完整下标在 `sizeof`、控制表达式或初始化等更大上下文中的连锁约束，也没有逐级证明。9A-1 的 `run:311` 只记录一类隐式包装，`pointer_destination:162` 只认紧邻指针定义或赋值且用最后子表达式推定初始化。`summarize:112` 按引用节点和直接消费者汇总阻断，间接流或数组行表达式的更长传播可落在规则之外。因而 `closure:direct` 只能解读为已建模的直接 uses 未触发阻断。 [主文件过滤](../src/edgm_second/ast_extract.py#L14) · [V2 准入](../src/edgm_second/mr05_v2.py#L35) · [9A-1 指针目标](../src/edgm_second/native_array_analysis.py#L162) · [阻断统计](../scripts/run_stage9a1.py#L108)
- **V2 身份与档案重放有实现约束。** `ArrayGraph.__init__:65` 对父子关系使用哈希键，未比较游标以判碰撞。USR 无法跨文件重命名直接比较，历史 `S.c` 和 `P0.c` 的局部及内部链接 USR 中存在文件名差异。本次同时使用种子、声明位置、引用节点与 AST 边进行交叉匹配。Oracle 锚点含绝对路径，`replay:316` 要求整份见证相等。挪动目录后若直接按新路径重放，路径字段可能导致一致性失败。 [V2 索引](../src/edgm_second/mr05_v2_ast.py#L64) · [编译前见证](../src/edgm_second/mr05_v2.py#L288)
- **执行状态表达存在偏差。** `execute:201` 的缓存分支核对动作 ID、P0 和运行时 Oracle 回放，未核对缓存编译回执、对照或工具链与结果的绑定。`run:271` 的阶段通过只检查执行、P1 去重、存在目标及对照通过，异常比较仍可能与 `passed=true` 并存。`execute:248` 将 stderr 嵌入 `receipts.json`，`examine:170` 使用逻辑标签 `gcc.stderr` 或 `clang.stderr`；独立 stderr 文件未落盘。归档消费者应按内嵌字段解析。 [缓存核对](../scripts/run_stage9a.py#L201) · [阶段通过条件](../scripts/run_stage9a.py#L263)

## 来源分类与字节核验

冻结计划的分区哈希、100 个工程 ID、两个 AST 清点的工程 ID 和 9A-1 逐种子 ID 相符。对 271 条动作逐一核对种子路径与 SHA-256、S/P0/P1、各映射的连续范围及每段内容、Oracle SHA-256、结果、命令和回执。每个动作有唯一目录，目录内预期文件均存在。没有重复动作 ID 或重复 P1 哈希。不同 P0 只有 105 份，多个 A 动作共享同一原种子。32 条初验汇总是扩展汇总的前缀，两份汇总不能相加。 [逐动作核对](../evidence/stage9ar/action_checks.json) · [扫描及选择代码](../scripts/run_stage9a.py#L54)

**原生 A，238 条。** 72 个工程种子提供 238 个独立原声明，128 个二维、110 个三维。全部 P0 与 S 字节相等。每个声明的范围和原 USR 同时在 V2 原始清点及 9A-1 图中找到。Oracle 的 576 个直接引用范围和 1,429 个下标层级与 9A-1 的引用边及下标基绑定一致。因而 576 个最终目标表达式可经 identity 映射追溯到原 S。1,646 个变化区间全部位于真实声明内，其中 238 个是数组界替换，1,408 个是初始化括号处理或补零，没有追加独立语义片段。静态证据支持该图内直接语法用途的对应；238 个对象均没有触发 9A-1 的闭合阻断，运行期闭合依然无法从这些图推导。 [A 规划](../src/edgm_second/mr05_v2.py#L129) · [原始声明及下标核对](../evidence/stage9ar/action_checks.json)

**增强 B，33 条。** 30 个工程种子提供 33 个独立原数组，其中 15 个二维、18 个三维。这 33 个原声明也出现在 A 组。完整 S 是 P0 的字节前缀，S→P0 只有文件末尾新增段，拟议 P0 文件与实际 P0 逐一相同。原数组的声明范围、原 USR、类型、引用范围与两份原始图对齐。Oracle 记录 P0 中独立的追加引用和直接调用，实参拼写及范围与新增段匹配；该新增点的 AST 绑定依据来自保存的 V2 见证，9A-1 图只证明原数组及原使用。P0→P1 每个动作只在追加的私有消费函数中替换一个内层界，原数组及原程序字节仍在。双编译器 P0 回执为零。新增空函数及 `if (0)` 调用由代码结构支持不执行结论，历史命令为语法检查，未提供运行期或链接实验。样本中没有原生 B。 [增强生成](../src/edgm_second/mr05_v2.py#L256) · [新增绑定门槛](../scripts/run_stage9a.py#L79) · [函数体与实参记录](../src/edgm_second/mr05_v2.py#L201)

## 独立 Oracle 与合法对照

| 层次 | 可核查的依据 | 证明范围 |
| --- | --- | --- |
| 合法 P0 的事实 | `execute:207` 先做双编译器准入。`build_oracle:288` 只解析 P0，经 `plan_at:273` 按节点类型及字节偏移定位，再用实际 AST 类型、声明、上下文和引用。 | 271 个双接受回执与 P0 哈希可核。A 有第二份原 S 静态图对照；B 新增调用的 AST 在见证内，未保存独立的逐动作 P0 AST 序列化。 |
| C11 规则与编辑推导 | A 依 §6.3.2.1p3、§6.5.2.1p1，最后两维合并后减少一层数组派生。已保存的完整下标最后一级面对整数基，违反指向完整对象要求。B 依 §6.7.6.3p7、p15 调整，依 §6.7.6.2p6 比较常量界，结合 §6.5.2.2p2、§6.5.16.1p1 检查原型实参。33 条保存树中实参被指数组内层界固定，形参最内层常量界加 1，其他已建模层相同。 | 这是基于保存事实和计划编辑的语义推导。V2 类型树相等不是通用 C11 兼容性算法。A 的初始化保持、任意上下文、恢复级联或 B 在有函数体用点时的语义并未获普遍证明。 |
| 实验期望 | `subscript_plan:155` 产生外级括号及基表达式起点两个候选锚点，`parameter_plan:231` 产生实参及 callee 两个锚点。`build_oracle:294` 用位置映射固定 token 字节及类别。 | C11 §5.1.1.3 规定含约束违反的翻译单元至少一个诊断，实验额外要求 error/fatal、指定位置与类别和逐目标匹配。 |
| 实际观测 | `execute:217` 生成并保存见证，`execute:232` 回放并保存 Oracle SHA-256 屏障，`execute:235` 之后才编译 P1。诊断归类位于 `examine:165`，`compare:5` 根据类别与精确字节锚点作匹配。 | 当前生成路径没有用 P1 诊断反推预期的分支。持久文件支持哈希和逻辑次序核对，缺少历史进程级不可篡改时间证据，无法独立证明过去实际调用次序或证明实现从未基于其他试验调整。审计也未重新生成 Oracle。 |

[WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) · [证据构造](../src/edgm_second/mr05_v2.py#L288) · [执行顺序](../scripts/run_stage9a.py#L217) · [严格比较](../src/edgm_second/diagnostic_comparison.py#L5)

合法对照共有 509 份，分别为 238 个同类型 typedef、238 个 A 外界加一、33 个 B 丢弃外界加一。逐一核对源码哈希、编辑映射、两款编译器退出码 0 及已存类型见证。 `check_control:321` 仅在对照 AST 中重定位目标声明，检查 canonical 类型或外界变化、别名节点及 B 的调整类型。该检查可以支持合法邻接输入和目标声明类型事实。它没有对所有引用、别名或运行期可观察行为重新建图。A 外界对照确实改变对象尺寸，双接受不是行为等价证明。 [对照检查](../src/edgm_second/mr05_v2.py#L321)

## 已有回执及可支持的结论

| 口径 | 核验结果 |
| --- | --- |
| P1 与输入种子 | 271 个不同 P1，72 个工程种子，全部在工程分区 |
| 主 P1 命令 | 每款 271 条，`-std=c11 -fsyntax-only -w -I <runtime>`，可执行路径与保存环境一致 |
| 主 P1 退出码 | GCC 271 个 1，Clang 271 个 1 |
| 诊断与锚点 | 每款 609 个 error，A 576 个命中下标括号、B 33 个命中实参。逐条从原始 stderr 定位，按 GCC 显示列和 Clang 字节列重算坐标并核对保存字节锚点。每端所有目标一对一命中，271 条保存结果均为 NORMAL |
| P0 与合法对照 | P0 每款 271 次退出 0；对照每款 509 次退出 0 |
| 其他观测 | 33 个 B 各有两个解除 `-w` 的辅助回执，均退出 1，分别计入辅助口径。无异常复跑记录 |
| 语义分组 | 247 个已实现的核心签名（A 220、B 27），由界、元素、上下文或目标数等组合字段产生。实际变换骨架分别是 A 的降维保留下标与 B 的探针形参内界变更 |

主命令、位置、原始消息、分类和严格对齐结论由保存证据支持。B 由 `examine:173` 通过不兼容指针消息的正则归类，比较器只按类别与位置对齐，未校验消息陈述的具体类型。 `execute:258` 中的 `trusted_defect=false`、`confirmed_defect=false` 和空审阅者字段是记录状态。这批受限动作在历史工具链和合同下具有档案内一致性。重复运行的稳定性及独立缺陷评审均缺少证据。由此无法估计总体检测能力、漏报率、其他编译器表现或实际缺陷数量。271 个不同源码与 247 个签名也无法换算为独立语义机制数量。 [分类](../scripts/run_stage9a.py#L165) · [执行及审阅字段](../scripts/run_stage9a.py#L235) · [汇总复核](../evidence/stage9ar/audit_statistics.json)

## 归档、隐私与保护

遗留归档范围为 `second_point/evidence/stage9a/` 下 3,224 个文件及上述 4 个 V2 代码文件。证据包括 5 个顶层环境、清点、计划和汇总文件，33 个拟议 P0 源文件及 271 个动作目录。逐文件清单只保存相对路径、长度和 SHA-256。文件类型为 2,139 个 JSON、1,084 个 C、1 个 gzip 和 4 个 Python 文件。该范围未发现常见私钥头、GitHub/AWS 令牌样式、邮件样式、可执行物或临时扩展名。此结论受模式检查范围限制。1,325 个文件包含本地账户绝对路径，主要来自命令、位置及回执字段。原始文件只保存在原目录，未将绝对路径回执或原始源码复制进本阶段统计。 [遗留清单](../evidence/stage9ar/legacy_manifest.json) · [筛查计数](../evidence/stage9ar/audit_statistics.json)

本轮开始及只读核验结束时，所有既有 Git 可见未跟踪文件的路径/内容合并指纹、既有 tracked 差异指纹均一致。七项既有删除仍在。第一研究点、V1、9A-1、已有版本化证据及未跟踪的 V2 和 Stage 9A 产物均未修改。交付仅包含本报告及三个审计统计文件。
