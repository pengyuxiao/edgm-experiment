# 阶段 9B 收尾：C11 公共语义框架与策略适配

9B 已将公共 AST 和类型事实用于三类独立规则：原型实参转换、聚合可修改性、位域声明及使用约束。本轮补充操作数、表达式转换前后以及 sizeof 上下文查询，建立 100 个冻结工程种子统一画像，并更新全部 60 条 MR 的语义适配与准入审计。阶段 9C 建议按公共规则分组推进，先补能改变真实结构覆盖的缺口。 [60 条适配矩阵](MR_SEMANTIC_CAPABILITY_MATRIX_V2.csv) · [60 条准入分类](../evidence/stage9b_complete/admission_audit.json)

## 公共接口及验证边界

| 能力 | 实际入口、输入输出及边界 |
|---|---|
| AST、声明、类型与数组 | 继续使用 `ArrayQueries(path,runtime)` 和 `ArrayAnalysis.binding(cursor)`。真实声明及 canonical 身份含文件、偏移和 USR。派生类型按层保留限定，数组形参调整与下标推导可独立使用。节点编号属于当前快照。 [9A-3](STAGE9A3_ARRAY_TYPE_INFERENCE.md) · [接口](../src/edgm_second/native_array_analysis.py#L454) |
| 函数调用 | `DirectCallQueries.call(node_id)` 返回原型、实际声明、参数身份、独立转换判断及 AST 观察结果。调用是否允许某项转换与函数类型兼容仍分开；一般间接调用、跨 TU 和完整函数指针转换留有 UNKNOWN。 [9B-2](STAGE9B2_FUNCTION_ARGUMENT_SEMANTICS.md) · [实现](../src/edgm_second/function_call_analysis.py#L65) |
| 聚合成员与左值 | `AggregateQueries.fields/member/expression` 返回字段身份、成员路径、表达式值类别、完整性和递归可修改性。按值递归，遇指针停止。初始化、整体赋值及成员写分别取证。 [9B-3](STAGE9B3_AGGREGATE_MODIFIABILITY_SEMANTICS.md) · [实现](../src/edgm_second/aggregate_analysis.py#L21) |
| 操作数 | `ExpressionQueries(aggregates).operands(node_id)` 给出 AST 一元/二元操作码、顺序和角色，覆盖成员接收者、正反下标、调用槽位、显式 cast 来源、条件三分支和可绑定的 sizeof 表达式。运行时只读取同一公共图，不从拼写猜声明或操作数角色。 [操作数](../src/edgm_second/expression_queries.py#L34) |
| 表达式、隐式转换与上下文 | `expression(node_id)` 返回原节点、剥除的包装、转换前后类型、绑定、值类别和求值状态。AST 包装之间类型变化是观察结果；没有完整的隐式 cast kind 或所有转换规则。sizeof 非 VLA 表达式语境可确认为未求值，VLA 记录求值依赖。宏和 generic 的相关角色没有证据时保留 UNKNOWN。 [表达式](../src/edgm_second/expression_queries.py#L77) · [上下文](../src/edgm_second/expression_queries.py#L98) · [C11 §6.3.2.1](https://www.sigbus.info/n1570#6.3.2.1) |
| sizeof 及 _Alignof | libclang CXX_UNARY_EXPR 不给出统一操作码。无宏时读取该节点首 token 的精确关键字，对 sizeof 还要求表达式 child 覆盖完整操作数 token 区间，避免把类型名中的 VLA 界当作操作数。_Alignof 识别运算种类，类型名事实缺失时返回 UNKNOWN。独立的 sizeof 规则接收已经证明的类型与字段属性。 [类型查询分支](../src/edgm_second/expression_queries.py#L12) · [C11 §6.5.3.4](https://www.sigbus.info/n1570#6.5.3.4) |
| 位域 | `BitFieldQueries.field(id)` 返回普通/位域、具名/无名、声明类型、AST 观察宽度、宽度位置、独立 ICE 结果及真实字段使用；`operand(id)` 分别给出取址和 sizeof 状态。字段索引只使用真实 MemberRefExpr → FieldDecl 绑定，不把字段宽度中的枚举引用当成成员访问。 [字段接口](../src/edgm_second/bitfield_queries.py#L79) · [使用接口](../src/edgm_second/bitfield_queries.py#L100) |

位域的五项证据分别保存。① 宽度是否满足 §6.7.2.1p4–5，通过值、命名和目标宽度独立判断；目标字宽可作为已证输入。② 是否属于 ICE，当前只独立支持整数常量 token 和绑定的枚举常量，编译器观察到的宽度值无法补足复杂 ICE 的证明。③ 成员是否确实指定该位域，使用绑定事实。④ 是否允许取址，按 §6.5.3.2p1 判断字段属性、操作数类别和可知的 register 情况。⑤ sizeof 是否接受操作数，按 §6.5.3.4p1 判断位域指定、函数类型与不完整类型。一般复杂的别名、目标扩展、隐式类型属性和 generic 选支不在本轮证明域。 [位域](https://www.sigbus.info/n1570#6.7.2.1) · [ICE](https://www.sigbus.info/n1570#6.6) · [取址](https://www.sigbus.info/n1570#6.5.3.2) · [sizeof](https://www.sigbus.info/n1570#6.5.3.4)

调用示例使用现有合法文件及 runtime。分别读操作数角色和局部规则结果；后续适配过程需要另验源码与影响范围。

```python
aggregates = AggregateQueries(path, runtime)
expressions = ExpressionQueries(aggregates)
bitfields = BitFieldQueries(expressions)
operation = expressions.operands(expression_node_id)
field = bitfields.field(field_decl_node_id)
checked_operand = bitfields.operand(operand_node_id)
```

## 工程画像和真实案例

只读 7B engineering 的 100 个条目。每个种子创建一个新 libclang TU 和公共关系图，操作数、字段和调用事实复用该快照。按冻结哈希核对 AST 源字节和扫描后的磁盘字节；读取 9B-3 已生成的初始化、聚合赋值及角色计数并核对种子哈希。记录分区及 runtime 头哈希、libclang 版本和被复用的证据文件哈希。不跨运行缓存 AST，避免将仅绑定主文件的源哈希当作完整依赖缓存键。 [画像脚本](../scripts/profile_stage9b_complete.py) · [机器可读汇总](../evidence/stage9b_complete/profile_summary.json) · [逐种子画像](../evidence/stage9b_complete/per_seed.json)

| 维度 | 观察结果 |
|---|---|
| 主文件声明与类型 | 984 个函数声明节点均呈现原型，归为 542 个 canonical 函数；111 个结构体、48 个联合体、494 个字段身份。类型派生层、限定层、词法父节点和链接另外统计。 |
| 调用 | 主文件 474 个直接调用、402 个不同目标。runtime 为 5,342 个调用、64 个共享目标，系统头为 364 个调用、2 个共享目标。每个调用位置与 canonical 目标分别计数。运行时内联定义的内部节点不纳入主文件画像。 |
| 聚合 | 95 处记录整体赋值、390 处记录对象声明初始化、95 个按值实参和 110 个按值返回。 |
| 字段 | 180 个位域（177 具名、3 无名），144 个位域有多个成员引用。180 个宽度表达式有本轮 ICE 证据；仅凭可提供的通用宽度证据独立判断 11 个，另 169 个保留 UNKNOWN。 |
| 操作数 | 9,357 条下标基关系、8,090 个一元取址运算节点、3,778 个一元解引用节点、7,660 个赋值及复合赋值节点。46,019 个 AST 包装中观察到类型变化。AST 节点计数、种子数、声明身份数和实际位置口径分别保存。 |

代表事实可以追溯到原始字节：

- 数组及取址。种子 `seed_0001_2674696963` 第 48 行的 `&g_26[2][0]` 通过公共下标基/索引事实确定元素操作数，取址按下标结果规则判断。第 51 行 `(void*)0` 提供明确的 cast 与源整数事实。 [原始案例](../evidence/stage9b_complete/examples.json)
- 位域。相同种子第 9 行的 `signed f0 : 16` 保存声明身份和观察宽度 16，ICE 由独立的常量事实支持。第 82 行 `g_33.f0` 作为真实 MemberRefExpr 记录，是否与其他字段用点同一声明从证据中的绑定判断。没有把多条成员关系当作 MR59 的取址/sizeof 双目标。 [位域与成员实例](../evidence/stage9b_complete/examples.json)
- 函数与聚合。种子 `seed_0002_1034165428` 第 89 行 `func_16` 是有明确原型的算术实参转换。同一程序第 23 行的 `g_80` 是记录初始化。种子 `seed_0003_3688601189` 第 36 行按值返回有 const 子对象的联合体，与左侧写入规则独立。 [调用原件](../evidence/stage9b2/examples.json) · [聚合原件](../evidence/stage9b3/examples.json)
- 其他机制的覆盖。画像未提供原生 sizeof、泛型选支、完整 ICE、复杂 VLA 链或原子规则的已证案例。矩阵分别标记缺少结构、未观察、未单独清点或能力待实现；相应合法小样例与历史固定配方独立保留。 [矩阵](MR_SEMANTIC_CAPABILITY_MATRIX_V2.csv) · [样例测试](../tests/test_expression_bitfield_queries.py)

## 60 条 MR 的准入解释

矩阵保留工作簿中的编号、名称、条款、第一研究点区别及历史状态，逐项联结 8R 实现审计和本轮可查询的结构。原生证据等级含四种意义：1 有相关 AST 结构的盘点（可为零或未单列），2 有局部语义关系，3 满足当前全部静态准入，4 有对应真实验证。矩阵仅标记有实证的最高相关等级，并在结构栏保留具体条件。9A-5 的 24 个 MR05 工程结果历史上具备第 4 级；此处没有为其他 MR 新增第 3/4 级证据。 [9A-5](STAGE9A5_MR05_DIAGNOSTIC_VALIDATION.md) · [8R审计](STAGE8R_MUTATOR_AND_DIAGNOSTIC_CROSS_AUDIT.md)

准入审计的 A 为标准规则、B 为独立证明需要、C 为历史工程形状、D 为缺证的限制、E 为需要进一步核对的假设。对 MR01/02/03/05/07/19/35/36/37/59 单独检查了实现条件；其他配方保留各自的语言关系、8R 依赖、历史验证器入口和证据边界。固定配方中的精确位置、隔离形态和 Oracle replay 不概括成 C11 语言的普遍约束。 [逐项分类](../evidence/stage9b_complete/admission_audit.json)

| 案例 | 零准入或分布集中的解释 |
|---|---|
| MR03 | 现有准入先要求函数局部聚合，100 个种子没有该定义。95 处聚合赋值仍提供有效语义结构。局部作用域、两个私有对象和固定初始化前缀是历史闭合方法。 [旧扫描](../src/edgm_second/mr_member_const_aggregate_write.py#L24) |
| MR07 | 71 个按值结构体实参中未通过当前同布局异标签筛查。相同布局是该配方的隔离设计，C11 规则依赖实际类型身份及赋值兼容。 [原实现](../src/edgm_second/stage7_recipes.py#L50) · [9B-2](STAGE9B2_FUNCTION_ARGUMENT_SEMANTICS.md) |
| MR05 / MR19 | 9A-5 的三维外侧合并来自邻接轴策略、源区间及初始化资格、历史去重后选例。下标与数组重声明兼容是独立规则，MR19 的三份声明是历史固定回归形状。 [9A-5](STAGE9A5_MR05_DIAGNOSTIC_VALIDATION.md) · [MR19 配方](../src/edgm_second/stage7_recipes.py#L89) |
| MR01 / MR59 | MR01 历史要求已证目标位宽、窄声明器、受控局部使用及逃逸审查。MR59 历史配方要求共享字段真实身份及两个独立使用点，本批取址结构不能填补缺失的关联 sizeof。整型对象字节数需要结合目标字节位数等事实；复合约束不保证两条实际诊断。 [MR01 扫描](../src/edgm_second/mr_member_bitfield_addressability.py#L112) · [MR59 配方](../src/edgm_second/stage7_recipes.py#L201) |
| MR02 / MR35–37 | MR02 的两级 typedef 和单实参成员函数指针是工程限制。MR35 的超宽需要目标模型，MR36 从表达式类别证明 ICE，MR37 只判断指定字段的 sizeof 资格。现有 180 个位域只能证明这些规则有共享字段结构。 [MR02](../src/edgm_second/mr_typedef_indirect_struct_arg.py#L124) · [位域配方](../src/edgm_second/stage7_recipes.py#L138) |

## 阶段 9C 分组顺序

| 优先组 | MR | 可合并开发；需独立验证的规则与阻塞 |
|---|---|---|
| 1 数组和操作数派生 | 04、05、11、12、19、33、48、49 | 共用真实声明、操作数和派生链。独立验证解引用、下标、赋值、加法、数组界与复合类型；MR19 先补同实体的声明和链接闭合，小规模使用真实下标及旧对照回归。 |
| 2 聚合、记录、函数和转换 | 02、03、06–10、16、17、20、50、51、57 | 共用记录身份、表达式类别及原型事实。分别验证调用元数、实参转换、成员查找、返回、递归限定及初始化。95 处整体赋值与 474 个主文件调用提供基础；间接目标、记录完成点和同布局限制须分别审计。保留 MR02/03/07 的原证明夹具。 |
| 3 位域、对齐和目标整数属性 | 01、35–41、59 | 共用字段绑定、操作数和目标模型。单独验证宽度、ICE、取址、sizeof、对齐支持、存储类别；MR59 在两条约束各自可证后再合并，旧单目标和双目标作为不同回归夹具。 |
| 4 VM、作用域、存储和常量语境 | 13–15、18、29–32、34、42–47、58 | 可在一次开发中补声明完成点、存储、标签归属、ICE 值/类型和 VM 属性查询。goto、switch、case 转换、初始化、断言和存储期各自验证。本画像只能提供非完整的结构基础，复杂 VLA 求值仍缺证。 |
| 5 泛型、原子及组合规则 | 21–28、52–56、60 | 先独立实现及验证关联类型、选支与值类别、原子或 restrict 的构造规则，再验证选支和 ICE 的组合。现有固定配方可做回归，原生机制必须单独有结构证据。 |

每组推荐先冻结合法 P0 的结构机会计数，然后评估局部规则证明，再套用对应策略的准入条件并保存首个拒绝原因。零候选时把拒绝分归无结构、尚缺事实、历史工程限制三类，沿已有接口补缺。合法对照及独立预期必须分别验证，实际诊断沿用既有合同单独评价。流程设计于本轮完成，9C 的具体实现、实验、覆盖提升与诊断发现尚未观测。

## 质量、回归和保护

公共操作数及位域模块消费同一个 AST 快照。字段索引复用身份与类型表示；操作数没有复写数组、原型和聚合规则。用完整操作数区间区分 sizeof 类型语境和表达式语境、只读取有证明的字段绑定、把 AST 观察宽度与 ICE 分类分开。限定符和已有类型兼容/赋值转换接口通过回归检查。旧特征、历史变换和独立诊断层保持原接口，未以源码拼写对节点身份作新推断。

新增 6 项合法样例及独立描述对象测试，连同 9B-3、9B-2、9B-1、公共类型和公共数组测试，共 **48 项通过**。覆盖反向下标、VLA sizeof、类型形式和宏 UNKNOWN、函数指示符、显式 cast、宽度 ICE 和未证情况、同字段多个真实引用，以及分别检查位域地址性和 sizeof。原始种子哈希和证据总量另行复核。 [测试记录](../evidence/stage9b_complete/unit_tests.txt)

```sh
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_expression_bitfield_queries test_aggregate_analysis test_function_call_analysis \
  test_stage9b1_public_semantics test_c11_type_queries test_native_array_analysis
```

提交范围限本轮接口、脚本、测试、文档及证据。原工作簿、第一研究点、历史 V1/V2/9A、Oracle、特征、学习和奖励模块以及用户工作区改动均保留。未生成 P1、未运行诊断批次、未训练或调用 LLM。报告和测试的数量不衡量诊断缺陷发现能力。
