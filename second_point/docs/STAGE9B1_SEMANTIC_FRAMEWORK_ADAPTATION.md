# 阶段 9B-1：C11 公共语义分析接口与策略适配

本轮基于 `018a2d4a5367725aa0387d135c41348649bd4452` 整理公共接口和 60 条 MR 的适配关系，新增五项合法 C11 AST 测试。生产模块保持原有接口。建议优先研究 MR07 的直接原型调用，再分别研究 MR03 的聚合左值和 MR59 的位域多约束。[60 条适配矩阵](MR_SEMANTIC_CAPABILITY_MATRIX.csv)

阶段 9A-5 的既有记录包含来自 21 个种子的 24 个工程案例和 70 个目标，两款编译器分别记录 24 个 `NORMAL`。48 个合法对照属于原阶段。该证据支持经过资格检查的 MR05 局部路径，适用范围是该批样本与既有诊断合同。9B-1 的新增证据来自合法样例的 AST 查询。没有新增 P1、诊断批次、LLM 调用或训练。[9A-5 汇总](../evidence/stage9a5/summary.json) · [9A-5 验收](STAGE9A5_MR05_DIAGNOSTIC_VALIDATION.md)

## 公共接口和证明范围

状态采用 **1** 已实现且有实际验证、**2** 已实现且证据限于单元测试、**3** 部分实现、**4** 尚未实现、**5** 超出当前分析范围。条目中的代码位置以基准提交为准。规则编号依据 [WG14 N1570](https://www.sigbus.info/n1570)。

| 能力与状态 | 入口及输入 → 输出 | 证据和边界 |
|---|---|---|
| AST 节点与位置 · 1 | `ast_extract.parse_translation_unit(path,runtime)` → TU；`main_file_nodes(tu,path)` → 主文件游标与遍历深度；`ArrayAnalysis.location(i)` → 偏移、范围、行列、种类、宏标记 | UTF-8 用字节偏移。同名头文件测试检查文件过滤。节点编号仅在当前图内有效。 [提取入口](../src/edgm_second/ast_extract.py#L6) · [位置](../src/edgm_second/native_array_analysis.py#L102) |
| 声明、canonical 及遮蔽 · 1/2 | `binding(cursor)` → 实际与 canonical 节点、位置、USR、词法与语义父级；`declaration(i)`、`canonical_declaration(i)` → 图声明或空值 | §6.2.1–6.2.3、6.2.7。数组同名遮蔽已验证。函数声明/定义由本轮合法样例验证。函数分支提前跳过通用 `REDECLARATION_OF`，需查询 canonical 身份；外部 canonical 可能没有本地图节点。 [绑定](../src/edgm_second/native_array_analysis.py#L122) · [图构造](../src/edgm_second/native_array_analysis.py#L261) · [查询](../src/edgm_second/native_array_analysis.py#L497) |
| typedef、书写及规范类型 · 1/3 | `type_fact(clang_type)` → `written`、`canonical`、`levels`；完整图 `TYPEDEF_REFERS_TO` → 显式类型引用与绑定 | §6.7.8。合法函数 typedef 已验证身份边。书写拼写用于展示，兼容性消费规范派生事实。函数终端层需要另取原型信息，未提供每层 typedef 的完整书写链。 [类型事实](../src/edgm_second/native_array_analysis.py#L21) · [引用边](../src/edgm_second/native_array_analysis.py#L321) |
| 数组、指针及各层限定符 · 1 | `array_element`、`array_bounds`、`pointee`、`qualifiers`、`base_type` 消费类型事实 → 元素、界限状态、被指类型、限定符集合、终端层 | §6.7.3p9、6.7.6.1–2。数组 typedef 限定符沿数组层归到元素，遇指针保留在该指针层。VLA 与不完整数组保留种类和未知界限。本轮同时验证普通聚合字段上指针自身与被指类型的 const。 [类型解析](../src/edgm_second/native_array_analysis.py#L21) · [查询](../src/edgm_second/c11_type_queries.py#L40) |
| 数组转换 · 1 | `array_conversion(fact,context)` → before/after、状态及原因；完整图记录 `ARRAY_TO_POINTER_CONVERSION` | §6.3.2.1p3。普通表达式与 sizeof、取地址、字符串初始化分开。调用者需要提供正确的语境。 [规则函数](../src/edgm_second/c11_type_queries.py#L67) · [观察边](../src/edgm_second/native_array_analysis.py#L371) |
| 数组形参调整 · 1 | `parameter_types(fact,bracket_qualifiers=…,static_minimum=…)` 和 `ArrayQueries.parameter(i)` → 书写、参数对象、签名类型和静态访问要求 | §6.7.6.3p7/p15。外界随调整消失，内界仍可影响兼容性，括号限定符属于调整后的指针。复杂声明器缺失事实时保守处理；static 访问要求不进入函数类型比较。 [查询](../src/edgm_second/native_array_analysis.py#L482) · [规则函数](../src/edgm_second/c11_type_queries.py#L113) |
| 表达式类型推导 · 下标 1，其余 3/4 | `ArrayQueries.subscript_operands(i)` → 源码顺序的一对事实或空值；`subscript_type(left,right)` → 状态、结果和转换 | §6.5.2.1。支持反向及逐级下标，中间结果可仍是数组。通用运算符推导、值类别和可修改左值证明未建立。 [图查询](../src/edgm_second/native_array_analysis.py#L464) · [下标规则](../src/edgm_second/c11_type_queries.py#L94) |
| C11 类型兼容性 · 1/3 | `compatibility(left,right)` 与 `function_compatibility(返回类型对,有序形参列表对,…)` → `Decision(status,reason)`；`structural_equality` 判断结构 | §6.2.7、6.7.6.1–3。可比较已建模的基础、数组、指针、同 TU 记录及显式原型；复杂 VLA、跨 TU、旧式声明等保留 UNKNOWN。 [比较 API](../src/edgm_second/c11_type_queries.py#L182) |
| 赋值转换 · 2/3 | `assignment_conversion(destination,source,null_pointer_constant=…)` → ALLOWED、DISALLOWED 或 UNKNOWN | §6.5.16.1p1。覆盖部分算术、指针及限定转换。聚合、完整函数指针兼容、表达式是否为空指针常量和左值可修改性需要相应的独立事实。 [规则函数](../src/edgm_second/c11_type_queries.py#L212) |
| 形参/实参 · 1/3 | `call_target(i,callee)` → 解析方式及声明；`run(include_all=True)` → `FUNCTION_PARAMETER`、`ARGUMENT_TO_PARAMETER` 边，含位置、before/after、形参对象和签名事实 | §6.5.2.2。数组调用有既有验证，普通指针调用本轮覆盖。简单 `(&f)` 能绑定。通过指针变量的调用可得到原型形参类型，具体目标仍 UNKNOWN。无实参调用不能靠实参边统计。 [目标](../src/edgm_second/native_array_analysis.py#L224) · [绑定](../src/edgm_second/native_array_analysis.py#L405) |
| 直接语法关系 · 1/3 | `direct_uses(i)` → 按关系分组的邻接边和位置；`run(include_all=True)` 保留对象、字段、函数及类型引用 | 返回匹配绑定或端点、父节点的关系。位宽中的枚举引用会因父节点是字段而进入结果。统计字段使用时过滤 `MEMBER_REF_EXPR` 与目标身份。跨过程别名、同字段的实例 provenance 和运行期影响范围属于 5。 [实现](../src/edgm_second/native_array_analysis.py#L504) · [测试](../tests/test_stage9b1_public_semantics.py#L99) |
| 源码范围、宏、缓存 · 1/3 | `extent/location(i)` → 字节区间和宏重叠标识；`validate_cached_source(report,path)` → 验证或拒绝；每次构造 `ArrayQueries` 重新解析 | 宏范围重叠是有限事实，宏拼写/展开反向映射尚缺。校验函数检查 schema、主文件路径及哈希，跨依赖及工具链缓存身份尚未封闭。编辑资格由 MR05 专属检查另行判定。 [范围](../src/edgm_second/native_array_analysis.py#L98) · [缓存](../src/edgm_second/native_array_analysis.py#L443) · [资格](../src/edgm_second/mr05_edit_validation.py#L42) |
| UNKNOWN、拒绝与实验 · 1/3 | 图 `limit(i,reason)`、类型 `Decision`、`MR05StaticAnalysis.mode_a`、`QualifiedSource.plan/witness` 分别返回事实缺口、规则判断、局部证明、源码资格/证据 | `PROVED_LOCAL` 只涉及支持的局部类型路径。源区间、编辑资格、独立预期和实际诊断各有入口与证据，现有原因字典没有跨 MR 通用分类。 [静态入口](../src/edgm_second/mr05_v2_semantics.py#L23) · [证据](../src/edgm_second/mr05_edit_validation.py#L112) |

## 模块边界及复用方式

1. **AST 事实和身份**放在 `ast_extract`、`CursorIndex` 与 `ArrayAnalysis`。完整图已能提供数组之外的声明、类型引用和调用事实。数组默认筛选、下标边、数组指针流启发式以及 unary 边的数组条件仍属该分析的专用部分。其中普通字段上的 sizeof 和取地址可从原始 AST 读取，数组图不会通用地生成这些边。 [游标索引](../src/edgm_second/semantic_profile.py#L38) · [图及筛选](../src/edgm_second/native_array_analysis.py#L243) · [一元边](../src/edgm_second/native_array_analysis.py#L380)
2. **公共类型与语言查询**沿用 `type_fact` 及 `c11_type_queries`。旧未跟踪 V2 的 `type_tree`、`ArrayGraph` 与公共模块重复遍历和数组/指针分解；特征模块的 `type_shape` 是另一个较简的表示。它们的历史消费者和证据口径独立保留。新策略应消费公共派生事实及三态决策。同一规则的多个消费者可共享独立语义测试和理由，避免各自按拼写重新判定。 [旧实现审计](STAGE9AR_EXISTING_ARRAY_IMPLEMENTATION_AUDIT.md) · [特征表示](../src/edgm_second/semantic_profile.py#L70) · [9A-3](STAGE9A3_ARRAY_TYPE_INFERENCE.md)
3. **特定规则和实验执行**分开。MR05 的 `mode_a` 消费公共下标事实，`call_argument`/ `argument_relation` 单独处理有原型的实参关系，遗留 B 属调用转换。MR19 属重声明和复合类型。源码资格与证据构造由 `QualifiedSource` 承担，实际观测和比较由执行与诊断层负责。历史诊断的接受、规范和统计入口原样保留。 [9A-4](STAGE9A4_MR05_V2_REFACTOR.md) · [局部分析](../src/edgm_second/mr05_v2_semantics.py#L82) · [执行](../src/edgm_second/unified_execution.py#L19) · [比较](../src/edgm_second/diagnostic_comparison.py#L5)

调用示例适用于已有合法 C11 文件及对应 runtime。调用方按声明节点身份筛选，并根据决策状态区分可以证明的关系与尚缺事实。

```python
query = ArrayQueries(path, runtime)
canonical = query.canonical_declaration(function_decl_id)
parameter = query.parameter(parameter_decl_id)
uses = query.direct_uses(field_decl_id)["relations"]
member_refs = [
    entry for entry in uses.get("REFERENCES_DECLARATION", ())
    if entry["site"]["kind"] == "MEMBER_REF_EXPR"
    and entry["edge"]["target"] == field_decl_id
]
decision = assignment_conversion(formal_signature_type, actual_before_conversion)
```

## 矩阵口径

矩阵逐项保留工作簿的编号、名称、类别和条款，并转录合法结构与独立判断前提、历史状态及现有证明边界。节点栏保留工作簿要求。类型关系、声明绑定、查询扩展和缺失能力是本轮按条款和代码完成的适配分析。历史状态按原口径引用，实施优先级仅反映依赖和可复用程度。不同 MR 可共享事实提取而各自证明约束。 [规范来源](C11_MR_SEMANTIC_REVISION.md) · [矩阵](MR_SEMANTIC_CAPABILITY_MATRIX.csv)

适配分为九组：字段与一元操作数（MR01/35–37/41/59），原型与调用（MR02/06–08/50–51），记录、成员与值类别（MR03/09/10/16/17/20/46/57），表达式操作数与转换（MR04/11/12），数组派生与声明器（MR05/19/33/45/47–49），作用域、存储与声明属性（MR13–14/38–40/42–44/58），整数常量表达式与目标值（MR15/18/29–32/34），泛型选择与组合语义（MR21–28/60），限定符及原子类型（MR52–56）。例如，MR05、MR19 共享数组类型和声明事实，分别判定下标约束和重声明兼容性；MR01 与 MR37 共享字段身份，分别受取址和 sizeof 约束。多数条目可直接复用定位或类型事实；矩阵的扩展、缺失栏限定了策略本身的当前能力。

## 三个优先方向

### MR07 函数原型、形参与实参

- `binding` 与 `canonical_declaration` 可在同一 TU 内将定义和声明归到同一 canonical 身份。从函数类型游标取返回类型、顺序形参和 variadic 信息后，`type_fact`、`parameter_types` 与 `function_compatibility` 可比较支持的原型。typedef 通过 `TYPEDEF_REFERS_TO` 保留来源。本轮分别验证了声明/定义和函数 typedef。多个重声明的有序视图仍需从完整图收集，旧式及跨 TU 保留 UNKNOWN。 [测试](../tests/test_stage9b1_public_semantics.py#L48) · [函数声明规则](https://www.sigbus.info/n1570#6.7.6.3)
- `ARGUMENT_TO_PARAMETER` 可供直接调用和可解析的显式函数指示符使用，记录实参转换前事实、观察到的转换后事实及调整后签名类型。独立判断读转换前事实并用适用的赋值转换规则；观察到的 after 用于核对。通过函数指针变量可从声明类型取得原型，绑定到具体函数定义仍需独立来源证明。函数类型兼容、调用元数、固定实参的赋值转换、可变实参的默认提升应分别建模。 [调用绑定](../src/edgm_second/native_array_analysis.py#L405) · [调用约束](https://www.sigbus.info/n1570#6.5.2.2) · [简单赋值](https://www.sigbus.info/n1570#6.5.16.1)

MR07 最适合先研究：同 TU 的明确原型、非可变参数调用已有可验证的身份、位置和受限转换三个接口。首个前置能力是完整原型事实与实参位置的公共查询，允许返回原型已知而目标未知的结果。空指针常量事实、聚合转换、函数指针兼容及旧式调用分别留待证明。

### MR03 聚合及可修改左值

- `type_fact` 提供记录声明身份、指针和被指层限定符；完整图将 `FieldDecl` 和 `MemberRefExpr` 绑定。本轮验证嵌套成员、const 字段、const 指针字段和指向 const 的字段。表达式的成员类型还可能受基表达式的限定符影响，应查询成员接收者的实际类型。 [测试](../tests/test_stage9b1_public_semantics.py#L83) · [成员访问](https://www.sigbus.info/n1570#6.5.2.3)
- 可修改左值需表达式是左值、类型完整、非数组且无 const；结构体或联合体还要检查递归包含的 const 成员。递归路径包括聚合/数组子对象，指针边终止对子对象的遍历；指针自身 const 仍参与。需要声明顺序上的完整性、记录成员图和表达式值类别规则。合法初始化可为 const 子对象赋初值，后续赋值仍受可修改左值约束。分别建模初始化语境和赋值语境，现有 `assignment_conversion` 单独无法证明左侧资格。 [左值](https://www.sigbus.info/n1570#6.3.2.1) · [赋值](https://www.sigbus.info/n1570#6.5.16) · [初始化](https://www.sigbus.info/n1570#6.7.9)

### MR59 位域与独立约束

- 字段身份及多条成员引用可复用。libclang 的 `is_bitfield()` 和 `get_bitfield_width()` 提供解析后的属性与宽度。本轮验证枚举宽度为 3 的合法位域、普通字段和两次位域访问；观察到宽度值不能独立证明宽度表达式是整数常量表达式。需要保留宽度表达式、基础类型和目标位宽。历史 `width_proof`、`compound_closure` 和特征中的 `ice_subset` 是各自适用域中的局部证据。 [测试](../tests/test_stage9b1_public_semantics.py#L99) · [历史限定实现](../src/edgm_second/mr_member_bitfield_addressability.py#L21) · [局部 ICE](../src/edgm_second/semantic_profile.py#L249) · [位域](https://www.sigbus.info/n1570#6.7.2.1) · [常量表达式](https://www.sigbus.info/n1570#6.6)
- 扩展公共字段属性查询和通用操作数角色查询后，分别判断一元 `&` 的操作数资格和 `sizeof` 是否作用于指定位域的表达式。字段身份是共享根因，两条约束仍分开保存依据、作用位置和未知原因。实际编译器诊断按既有合同另行记录。C11 §5.1.1.3 的诊断义务允许一条翻译单元诊断覆盖一个或多个约束违例。 [取址](https://www.sigbus.info/n1570#6.5.3.2) · [sizeof](https://www.sigbus.info/n1570#6.5.3.4) · [诊断义务](https://www.sigbus.info/n1570#5.1.1.3)

## 验证与保护

新增 5 项跨语义复用测试，公共类型 12 项、公共数组 AST 11 项、基础 AST 2 项，一共 30 项通过。历史数组测试中的双编译器测试只检查原有合法小样例。首次运行发现字段关系结果含宽度表达式的枚举引用，最终断言按成员访问节点和真实绑定过滤，报告保留这一查询边界。矩阵校验覆盖 60 个唯一编号、原名称、条款、历史状态及完整列值。测试只在临时目录创建合法 C11 文件。 [新增测试](../tests/test_stage9b1_public_semantics.py)

```sh
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_stage9b1_public_semantics test_c11_type_queries test_native_array_analysis \
  test_foundation.FoundationTests.test_ast_utf8_byte_positions_and_depth \
  test_foundation.FoundationTests.test_header_same_basename_filtered_and_tu_traversed
```

本轮交付限于报告、矩阵及上述测试。第一研究点、工作簿、原始种子和分区、历史 V1/V2/9A-5 记录、历史 Oracle/诊断合同、特征、学习及奖励模块均未修改；工作区原有删除与未跟踪产物留在原处。
