# 阶段 9B-2：直接原型调用的 C11 实参语义

100 个冻结工程种子包含 **474 个主文件直接原型调用**，其 1,105 个固定实参均绑定到实际形参声明。71 个位置传递结构体，24 个传递联合体。按值结构体位置中 **没有通过本轮同布局异标签筛查的原始案例**。公共接口已经能够判断受支持的局部调用关系；算术、指针和联合体位置不计为修订版 MR07 的结构体机会。[汇总](../evidence/stage9b2/summary.json) · [逐种子证据](../evidence/stage9b2/per_seed.json) · [规范来源](C11_MR_SEMANTIC_REVISION.md)

## 语言规则与 MR 边界

- **函数类型兼容**。§6.2.7 与 §6.7.6.3p15 比较返回类型、原型的形参数量、变参标志和对应形参类型。§6.7.6.3p7–8 将数组形参调整为元素指针、将函数形参调整为函数指针。数组外界随调整消失，内界可影响指针类型兼容性。比较使用去除顶层限定的形参类型。以指针为例，`int *const` 的 const 属形参对象，`const int *` 的 const 属被指类型，后者参与兼容性判断。无原型调用与旧式关系有不同的规则，超出当前直接原型分析范围。 [兼容与复合类型](https://www.sigbus.info/n1570#6.2.7) · [函数类型](https://www.sigbus.info/n1570#6.7.6.3)
- **实参与形参**。§6.5.2.2p2、p7 要求固定实参可按赋值规则转换至相应形参类型的非限定版本。按值记录要求兼容类型，同一 TU 内同一记录即使经不同 typedef 书写，其记录身份仍相同。不同记录身份的对象即使布局相同也可不兼容。算术类型之间允许转换，数值后果需另行分析。指针的同层被指限定可以按规则增加，例如 `int *` 到 `const int *`；反向会丢失限定。空指针常量须有相应的表达式属性证据。 [调用](https://www.sigbus.info/n1570#6.5.2.2) · [简单赋值](https://www.sigbus.info/n1570#6.5.16.1) · [指针转换](https://www.sigbus.info/n1570#6.3.2.3)
- **语境与证据**。实参语境可发生左值转换、数组衰变、函数指示符转换。独立判断以剥除隐式包装后的表达式类型及签名类型为输入，保留显式 cast。Clang 观察到的隐式转换后类型单独保存，供核对。可变参数额外实参的默认提升与固定参数按赋值转换分属不同规则。 [表达式转换](https://www.sigbus.info/n1570#6.3.2.1) · [调用](https://www.sigbus.info/n1570#6.5.2.2)
- **MR 边界**。MR07 原有配方建立两个同布局异标签的完整结构体，保留按值实参的记录身份并重定向直接调用的形参侧 typedef。MR02 涉及 typedef 间接调用，MR06 检查调用元数，MR19 检查重声明与复合数组。§5.1.1.3 的诊断义务是含违反的翻译单元至少一条诊断。既有诊断类别、精确锚点与严重性属于实验合同，本轮没有应用到实际诊断。 [MR07 实现](../src/edgm_second/stage7_recipes.py#L50) · [矩阵](MR_SEMANTIC_CAPABILITY_MATRIX.csv) · [诊断义务](https://www.sigbus.info/n1570#5.1.1.3)

## 公共接口

| 入口 | 输入、输出及证明范围 |
|---|---|
| `ArrayQueries(path,runtime)` / `ArrayAnalysis.binding(cursor)` | 新建主文件 AST 图，返回实际与 canonical 声明节点、USR、物理位置和词法/语义父级。外部声明可有身份但没有主文件节点。 [主图](../src/edgm_second/native_array_analysis.py#L454) · [绑定](../src/edgm_second/native_array_analysis.py#L122) |
| `ArrayAnalysis.call_target(id,callee)` / `ARGUMENT_TO_PARAMETER` | 获取实际目标及解析方式、位置和对应实参/形参。按边种类和 `call` 节点编号聚合，目标从实际 `CallExpr` 绑定，避免 `direct_uses()` 的父节点邻接关系参与计数。 [目标](../src/edgm_second/native_array_analysis.py#L224) · [位置边](../src/edgm_second/native_array_analysis.py#L405) |
| `type_fact`、`parameter_types`、`ArrayQueries.parameter(id)` | 复用规范派生层、各层限定、数组界和记录身份，以及形参书写类型、调整后对象、签名类型及静态访问要求。头文件形参可以有身份和类型，图内书写调整细节受主文件范围限制。 [类型](../src/edgm_second/native_array_analysis.py#L21) · [调整](../src/edgm_second/c11_type_queries.py#L113) |
| `DirectCallQueries(path,runtime).call(node_id)` | 返回调用位置、目标的实际和 canonical 身份、可见定义、主文件重声明、原型及每个实参的分析。补充直接调用和可见原型的聚合查询，从调用点函数指示符取返回类型、顺序形参与变参标志。`KNOWN` 只表示该调用的直接目标和原型已知。 [实现](../src/edgm_second/function_call_analysis.py#L44) |
| `typedef_references(type,analysis)` | 沿可取得的书写派生层追溯别名 AST 身份，分别用于原型、形参及实参。宏替换或编译器已经丢弃的书写层可能不可见。 [实现](../src/edgm_second/function_call_analysis.py#L22) |
| `fixed_argument_conversion(formal,actual)` | 消费类型事实并返回 ALLOWED、DISALLOWED 或 UNKNOWN 及理由。复用 `parameter_types`、`compatibility` 与 `assignment_conversion`。补充按值记录分支，去除外层限定后以 canonical 记录身份判定。原型间兼容继续由 `function_compatibility` 独立判断。 [实参规则](../src/edgm_second/function_call_analysis.py#L10) · [类型比较](../src/edgm_second/c11_type_queries.py#L187) |

使用 `DirectCallQueries(path, runtime).call(call_node_id)` 后，从 `target` 获取目标身份、从 `prototype.parameters` 获取签名，逐位置读取 `parameter`、`written_parameter`、`parameter_types`、`signature`、`before`、`observed_after` 和 `decision`。无原型、复杂间接调用、变参额外实参、空指针常量识别、完整函数指针兼容以及复杂 VLA、跨 TU 关系保留明确的未证明状态。函数调整与函数指示符转指针可以观察，函数指针实参的独立转换仍可返回 UNKNOWN。

## 冻结工程种子盘点

仅读取阶段 7B 清单的 engineering 列表。100 个种子的 AST 快照与磁盘原始字节均与冻结 SHA-256 核对一致。使用 libclang 18.1.3 和公共 C11 解析入口。canonical 目标按文件、字节偏移、USR 去重，跨种子共享的 runtime/system 声明只计一次。调用位置另含种子与源码范围，参数位置另加序号。每个目标范围均出现在 100 个种子。 [脚本](../scripts/census_stage9b2.py#L52) · [汇总](../evidence/stage9b2/summary.json)

| 目标范围 | 可绑定直接原型调用节点及独立位置 | 被引用声明 | 独立 canonical 目标 | 固定实参位置 | 关联形参声明 | 同一 TU 中有多个调用位置的目标计次 |
|---|---:|---:|---:|---:|---:|---:|
| 主文件 | 474 | 403 | 402 | 1,105 | 920 | 47 |
| Csmith runtime | 5,342 | 64 | 64 | 12,093 | 119 | 863 |
| 系统头 | 364 | 2 | 2 | 464 | 3 | 65 |
| 合计 | 6,180 | 469 | 468 | 13,662 | 1,042 | 975 |

主文件共 984 个 FunctionDecl，其中定义 542 个，归为 542 个 canonical 实体。442 个实体有多个主文件声明。在 64 个 runtime 目标和 2 个系统头目标中，当前 AST 分别可见 64 个和 0 个对应定义。外部口径仅涵盖实际被引用的声明；从未引用的头文件声明及链接后的实现未计入。5,342 个 runtime 调用位置对应 64 个共享目标，位置数量不能折算成原生结构的类型多样性。 [汇总](../evidence/stage9b2/summary.json)

| 固定参数位置的类型 | 主文件 | Csmith runtime | 系统头 |
|---|---:|---:|---:|
| 算术 | 746 | 10,200 | 0 |
| 结构体按值 | 71 | 0 | 0 |
| 联合体按值 | 24 | 0 | 0 |
| 指针 | 264 | 1,893 | 464 |
| 数组相关，可与前述类别重叠 | 0 | 1,893 | 364 |
| typedef 相关，可与前述类别重叠 | 977 | 7,737 | 0 |

数组相关按书写形参、签名或实参自身类型的派生层统计，包括字符串衰变。数组元素若已是标量，按标量归类。typedef 相关按形参或实参类型路径存在可识别的别名声明统计。95 个按值记录位置分布于 26 个种子。细分基础类型见汇总。 [汇总](../evidence/stage9b2/summary.json)

系统调用还有 477 个额外变参位置，均为 `VARIADIC_EXTRA_ARGUMENT`，不计入固定位置。本批无解析失败或未绑定调用节点。主文件的固定实参位置中，1,099 个判定 ALLOWED，6 个判定 DISALLOWED。后者来自 5 个种子，涉及有符号和无符号整型指针的不兼容，证据同时保存实参隐式转换前后的类型。这些是原始源码静态结果，未比较编译器实际诊断。 [6 个位置](../evidence/stage9b2/disallowed.json)

对按值结构体位置筛查同 TU 具名完整的不同标签。筛查比较大小、对齐、字段数、逐字段偏移、位域宽度和有证据的字段类型兼容。结果为零。这个口径不会把布局未知、兼容性未知、匿名或外部类型默认判为同布局，结论只覆盖这批种子及筛查范围。 [筛查实现](../scripts/census_stage9b2.py#L30) · [匹配证据](../evidence/stage9b2/struct_layout_matches.json)

## 三个真实案例

证据保存完整原型、实际及 canonical 声明位置、源码表达式、物理范围与逐参数类型层。表中的参数次序从第一项起算，JSON 从零开始。 [三例完整证据](../evidence/stage9b2/examples.json)

| 冻结种子与位置 | 声明、形参、实参及判断 |
|---|---|
| `seed_0001_2674696963`，第 108 行调用 `func_4`，原型第 68 行、定义第 186 行 | `struct S1 func_4(const uint32_t p_5, union U2 p_6, uint64_t p_7, uint32_t p_8)`。依次传入 `g_3`、尾项为 `l_122` 的逗号表达式、`g_113[1][0]`、`g_3`。第 1、4 项 `const int32_t` 到 `uint32_t`，第 3 项 `int32_t` 到 `uint64_t`，均可算术转换。第 2 项与形参同属 `union U2` 身份，按值允许。 |
| `seed_0002_1034165428`，第 89 行调用 `func_16`，原型第 49 行、定义第 118 行 | `uint64_t func_16(int16_t p_17)`。实参为嵌套 runtime 调用，外层 `safe_rshift_func_uint16_t_u_s` 的结果是 `uint16_t`。签名为 `short`，实参原类型为 `unsigned short`，规则允许算术转换，观察后的类型为 `int16_t`。 |
| `seed_0004_2048069654`，第 97 行调用 `func_16`，原型第 57 行、定义第 306 行 | `int32_t *func_16(int32_t p_17, int32_t *p_18, const struct S1 p_19)`。传入 `g_2`、以 `l_40[0][0]` 结尾的逗号表达式、`l_112`。第一项为 volatile 标量的值转换，第二项是同一被指类型的 `int32_t *`，第三项是同一 `struct S1` 身份的按值转换，签名去除外层 const。与上一例同名函数属于不同 TU。 |

## 验证与后续前置条件

新增 6 项合法 C11 及独立类型事实测试，另运行 9B-1 的 5 项、公共类型 12 项和公共数组 AST 11 项，合计 **34 项通过**。覆盖声明与定义、多个调用点、遮蔽、typedef、记录身份、算术转换、指针限定、数组和函数形参调整，以及旧式、无原型、间接调用和变参的限制。 [新增测试](../tests/test_function_call_analysis.py) · [运行记录](../evidence/stage9b2/unit_tests.txt)

```sh
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_function_call_analysis test_stage9b1_public_semantics \
  test_c11_type_queries test_native_array_analysis
```

当前实现具备 MR07 直接原型调用的局部身份绑定和按值记录判断。启动严格遵守最新版 MR07 规范的原生一致性测试仍需要符合筛查条件的种子结构、源码编辑与重声明影响证明、独立预期和合法对照。本轮未修改原有变换器或诊断合同，未生成 P1，也未运行新的诊断检测实验、历史批次或学习流程。第一研究点、历史证据、种子和分区以及用户已有工作区改动均保留。
