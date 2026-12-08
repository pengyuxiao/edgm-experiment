# 阶段 9B-3：聚合类型与可修改左值

100 个冻结工程种子中确认 **159 个完整聚合类型、95 处整体赋值、390 处记录对象初始化**。95 处整体赋值的左侧均在当前规则覆盖范围内可修改，左右类型均满足已检查的同 TU 兼容关系。旧 MR03 的只读扫描接受 **0 个原始候选**。整体赋值位置的存在只满足原规范的一部分前置条件。[汇总](../evidence/stage9b3/summary.json) · [逐种子](../evidence/stage9b3/per_seed.json)

## C11 判断依据

- §6.2.5 描述结构体、联合体、数组和不完整类型。§6.7.2.1p8–9 限制不完整成员并规定聚合在说明符右花括号后完整；允许经指针引用本类型。当前接口按 canonical 声明身份读取字段，查询表达式时核对完成点。依据 §6.2.7，当前同 TU 判断不能从相同名称、书写类型或布局推出记录兼容。 [类型](https://www.sigbus.info/n1570#6.2.5) · [兼容](https://www.sigbus.info/n1570#6.2.7) · [聚合说明符](https://www.sigbus.info/n1570#6.7.2.1)
- §6.3.2.1p1 要求可修改左值首先是左值、具有完整的非数组类型、对象本身不带 const，且聚合的按值成员及其递归包含的成员或元素没有 const。数组成员不因数组属性本身阻止整体赋值；其元素的 const 可以阻止整体赋值。沿指针边停止递归。具有 `int *const` 成员的对象受该指针对象的 const 约束，`const int *` 的普通指针成员可重新赋指针值。聚合和各成员的 volatile 保留在类型事实中，volatile 本身不会阻止赋值。数组 typedef 限定符依 §6.7.3p9 落在元素。 [左值](https://www.sigbus.info/n1570#6.3.2.1) · [限定符](https://www.sigbus.info/n1570#6.7.3)
- §6.5.2.3p3–4 的点号访问继承基表达式的左值类别和聚合限定，箭头访问指定被指对象的成员，接收被指聚合的限定。因其他兄弟成员带 const 而不可整体赋值的聚合仍可能有可赋值成员。函数调用返回记录值时，以点号访问其成员仍为非左值。 [成员访问](https://www.sigbus.info/n1570#6.5.2.3)
- §6.5.16p2 的左侧可修改性与 §6.5.16.1p1 的简单赋值兼容条件分别判断。§6.7.9 的初始化是单独语境，可以为 const 对象或 const 成员提供初值。阶段证据使用 AST 的初始化器和赋值运算符区别二者。 [赋值](https://www.sigbus.info/n1570#6.5.16) · [简单赋值](https://www.sigbus.info/n1570#6.5.16.1) · [初始化](https://www.sigbus.info/n1570#6.7.9)

## 接口与证明范围

| 入口 | 输入、结果与边界 |
|---|---|
| `AggregateQueries(path,runtime)`、`record_key(identity)` | 复用 `ArrayQueries`、`ArrayAnalysis.binding` 和主文件 AST；按 kind、文件、偏移及 USR 聚合真实声明与定义。匿名或同名记录不按名称合并。绑定保留实际声明与 canonical 位置。 [新查询](../src/edgm_second/aggregate_analysis.py#L74) · [公共绑定](../src/edgm_second/native_array_analysis.py#L122) |
| `fields(identity)` | 返回主文件定义的有序字段，含实际字段及所属记录身份、书写/规范类型、派生层和位域宽度。无可用定义时返回 None。复用 9A 的 `type_fact`、`array_element`、`pointee`、`qualifiers` 等，保留数组元素和指针各层限定。 [字段查询](../src/edgm_second/aggregate_analysis.py#L96) · [类型事实](../src/edgm_second/native_array_analysis.py#L21) |
| `member(node_id)` 与 `references` | 通过真实 MemberRefExpr 的 referenced FieldDecl 恢复点号、箭头及可识别数组下标经过的成员链；每一段含字段、所属记录、站点和表达式类型。索引只收录真实字段绑定的引用边，不把字段的 AST 子节点或附近同名节点当作引用。额外解引用和别名来源留在路径端点，缺失的绑定或下标基有独立原因。 [路径](../src/edgm_second/aggregate_analysis.py#L106) · [下标基](../src/edgm_second/native_array_analysis.py#L137) |
| `modifiability(fact,lvalue=…,record_fields=…,complete=…)` | 独立类型判断入口。返回 MODIFIABLE、NOT_MODIFIABLE 或 UNKNOWN，含 §6.3.2.1p1、理由和已识别字段路径。指针只判断自身层，数组递归到元素，按值记录递归到字段；循环防护防止不完整或冲突的抽象输入无限递归。发现确定的 const 成员即可拒绝，有未解析字段时不能返回肯定结论。 [规则](../src/edgm_second/aggregate_analysis.py#L21) |
| `expression(node_id)` 与 `member_role(node_id)` | 调用类型规则，另外输出左值类别、使用处完整性、范围和类型。角色表区分直接写、读写、读取、取址、成员基、数组基及部分未求值查询。角色是直接语法分类。相关运算缺 AST 证据时保留 UNKNOWN。 [表达式](../src/edgm_second/aggregate_analysis.py#L160) · [使用角色](../src/edgm_second/aggregate_analysis.py#L181) |

典型用法为 `q = AggregateQueries(path, runtime)`，再从 `q.member(member_node_id)` 获取真实成员路径，从 `q.expression(lhs_node_id)` 获取局部判定。可显式把 `q.fields` 传给独立的 `modifiability`，用于对已知类型事实和独立描述对象进行同规则判断。9B-2 的原型实参边同样用于按值传参去重。赋值侧另用公共 `compatibility` 比较去外层限定后的同 TU 记录事实。 [调用语义](STAGE9B2_FUNCTION_ARGUMENT_SEMANTICS.md) · [类型兼容接口](../src/edgm_second/c11_type_queries.py#L187) · [清点](../scripts/census_stage9b3.py#L28)

UNKNOWN 可来自缺失定义或字段、无法恢复的值类别或记录身份、无法确认的完成点、传入的异常按值递归关系和未覆盖的类型。翻译单元有解析 error 时拒绝表达式推导。保留物理源码位置和宏标识不等于证明宏来源可编辑，也不证明间接指针、外部调用、跨 TU 声明、运行期对象或影响闭合。读取 void 结果、复杂通用表达式与所有初始化语义不在当前聚合证明范围内。

## 100 个工程种子

只读阶段 7B engineering 清单。每个快照和原始源码均核对 SHA-256，使用已有 C11 libclang 18.1.3 与 Csmith runtime。记录和字段分别按 canonical 身份统计；位置按种子、规则角色、类型身份、物理偏移、范围及适用的实参序号去重。主文件之外的定义没有并入聚合总体；逐种子文件分别记录 UNKNOWN 类别及旧扫描拒绝情况。 [清点](../scripts/census_stage9b3.py#L28) · [逐种子](../evidence/stage9b3/per_seed.json)

| 数据单位 | 数量及分布 |
|---|---|
| 独立结构体 / 联合体 | 111（57 个种子）/ 48（32 个种子） |
| 完整聚合；聚合声明节点 | 159（63 个种子）；159 |
| 普通 / 记录值 / 指针 / 数组字段 | 468 / 26 / 0 / 0。普通字段含 180 个位域 |
| 带 const 的字段 | 102，分布在 52 个种子（96 个普通类、6 个记录值类） |
| const 指针 / 指向 const 的未限定指针字段 | 0 / 0 |
| 每类型最长按值字段路径 | 深度 1 有 138 个类型，深度 2 有 20 个，深度 3 有 1 个 |
| 绑定到字段的成员表达式 | 2,496；其中读 1,819、写 180、读写 107、取址 190、作为下一级成员的基 200 |
| 聚合整体赋值 | 95（28 个种子），均是可修改左值与兼容记录类型 |
| 聚合对象声明的初始化 | 390（60 个种子），限记录类型 VarDecl 的初始化器 |
| 按值实参 / 返回语句 | 95（26 个种子）/ 110（41 个种子） |
| 关联多个已统计位置的聚合类型 | 155（62 个种子） |

本批未观察到字段绑定缺失，或整体赋值因当前覆盖规则返回 UNKNOWN。该结论限所枚举的语法节点。95 个整体赋值左侧包括 18 个直接声明引用、8 个数组下标和 69 个一元解引用。对 159 个完整类型另作非限定左值的独立查询，72 个通过，87 个因 const 子对象不可修改。该类型计数与实际左侧位置计数口径不同。使用数可涵盖整体使用和成员使用，但它们是不同类别，不能解释成同一实体的运行期读写次数。初始化计数排除记录数组对象的初始化器和未单独统计的复合字面量；成员语法上的写不包括经未知别名或聚合整体赋值发生的间接成员写。实参和返回按原始表达式计，历史 9B-2 实参证据保留。 [完整计数](../evidence/stage9b3/summary.json)

## 三个真实案例

证据文件保存冻结哈希、完整表达式、物理范围、记录定义、顺序字段类型，以及可获得的声明身份、左值和兼容判断。 [案例](../evidence/stage9b3/examples.json)

1. **`seed_0001_2674696963`**。第 8 行定义 `struct S0`，第 44 行初始化 `volatile struct S0 g_38`，第 63 行的指针变量 `g_202` 写为初始化指向该对象。第 180 行 `(*g_202) = g_38` 的左侧为通过指针形成的记录左值，类型完整，volatile 仍允许修改；字段均无 const，左右绑定同一 canonical 记录类型。该源初始化关系不单独证明第 180 行的运行期指针唯一目标。
2. **`seed_0002_1034165428`**。第 8 行的 `struct S0` 有普通字段及位域。第 23 行 `static volatile struct S0 g_80 = {12,0x5F52D295L,24};` 以 VarDecl 初始化器身份计数。证据含初始化器及声明的不同范围。该 `S0` 的文件与第一例不同，因此属于另一声明身份。初始化不进入整体赋值位置统计。
3. **`seed_0003_3688601189`**。第 8 行定义 `union U2`，包含 const 字段 `f0`、`f3` 和 `f4`，第 20 行声明并初始化 `g_10`，第 36 行 `return g_10` 匹配同一 canonical 联合体类型的按值返回。按值求值和返回不会把该对象当作赋值左侧。若独立检查该完整联合体的整体可修改性，任一 const 字段足以阻止整体赋值。

## MR03 的适用范围与验证

修订版 MR03 关注写入落在同一受支持聚合、递归限定影响整体左值的同类型聚合赋值，并要求绑定字段、关联使用及别名边界。新接口提供了记录归属、真实字段路径、局部可修改性和同 TU 类型兼容的可重放事实。旧 `scan` 有更窄的准入条件，包括函数局部记录、特定标量叶及至多一层受支持的包含关系、私有源/目的对象、合法初始化及引用范围。100 个种子未发现函数局部聚合定义，旧 `scan` 的入口过滤已排除这些记录，因此没有已准入候选或逐字段拒绝项。本轮未调用旧 `build` 或历史执行器。局部判断对嵌套结构、联合体、数组成员和指针限定可复用；它仍不足以证明具体编辑、别名和其他实际影响。 [MR03 矩阵](MR_SEMANTIC_CAPABILITY_MATRIX.csv) · [旧准入](../src/edgm_second/mr_member_const_aggregate_write.py#L24)

MR01 和 MR59 可复用字段身份、位域属性和实际成员访问索引；取址及 sizeof 的独立约束仍需按各自条款判断。MR09 判定指定记录上的成员查找。MR11 判定赋值操作数的类型转换。MR26 判定泛型选择结果的值类别与可修改性。这些机制与 MR03 的聚合字段限定递归共享若干事实接口，证明的语言约束各自独立。 [适配矩阵](MR_SEMANTIC_CAPABILITY_MATRIX.csv) · [取址与 sizeof](https://www.sigbus.info/n1570#6.5.3)

新增 8 项合法 C11 样例和独立类型事实测试。阶段 9B-2 的 6 项、9B-1 的 5 项、公共类型 12 项和数组 AST 11 项回归一并执行，**42 项通过**。测试覆盖多级结构体、联合体、数组、各层指针限定、 const 对象、初始化与赋值、函数返回成员的非左值类别、同名身份、使用处完成点和 UNKNOWN 原因。旧 MR03 测试中的变换及诊断流程不在本阶段验证范围。 [测试](../tests/test_aggregate_analysis.py) · [运行记录](../evidence/stage9b3/unit_tests.txt)

```sh
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_aggregate_analysis test_function_call_analysis test_stage9b1_public_semantics \
  test_c11_type_queries test_native_array_analysis
```

原规范、历史 MR、实验数据、种子、分区、学习和奖励模块及用户已有工作区改动均保留。本轮没有生成 P1 或开展新的诊断实验。
