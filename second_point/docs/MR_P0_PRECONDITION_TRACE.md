# 500 对源码的 MR 前置条件故障定位

基准为 `1b1dd91f89b87de83e5b1bcffb8a0d08a3c9e9d6`。在同一冻结归档上核验源码 SHA-256、运行时头和目标位宽模型。适用性检查止于合法侧 AST、计划编辑字节范围及独立局部事实。本轮没有渲染或编译 P1。每个首拒状态选归档成员名排序最早的一份 P0，再用该规则实际入口重现一个具体位置。通过状态也取一个代表。零关系规则按现有关系探测器的覆盖域报告，不能据此排除更复杂表达式中的潜在同类语义。

## 27 条规则的逐项结论

表中 `NNNN@行:列` 指归档 `pair_NNNN/P0.c` 的物理位置。列为字节列。所有列出的真实样本 AST 均解析成功，目标 cursor 均在主文件。机器记录提供物理字节跨度、父节点、源文摘录、书写和 canonical 类型、可取得的真实绑定及首拒源码行。数量为扩充侧 **相关关系 / 相关位置 / 静态合格位置**。条件依据标记为 **标**（C11）、**编**（编辑安全）、**证**（独立证明）、**限**（当前实现形状）。首拒之后没有到达的条件只按规则源码说明。

| MR 与实际实现 | 真实 P0、AST 和语义事实 | 数量及首拒 | 首拒性质、其余限制、修复及验证 |
| --- | --- | --- | --- |
| [V2-01](../scripts/audit_mr_v3_native_applicability.py#L84) | 0001@30:17 `g_2[2]`，VarDecl 为 `unsigned short[2]`，存在同声明的引用。0004@236:17 的 `l_138` 为 `int[3][4]`。0001@70:18 的 `l_4` 为 `unsigned int[2][4]`，同声明用点可绑定。 | 20,237 / 6,050 / 872。首拒形状 4,708，扩展或取址使用 470。 | 必须证明每条被影响的下标链及无其他未覆盖传播（证）；首两维定长形状属当前实现（限）。`l_4` 的局部事实和计划范围通过。 |
| [V2-02](../src/edgm_second/mr_v2/v2_02_indirection.py#L21) | 0001@75:6 `*g_6` 为一元解引用，引用 `int **volatile` 的 VarDecl，结果为 `int *`。0027@719:21 的 `*p_89` 实际绑定 ParmDecl。 | 13,028 / 13,028 / 0。直接 return 语境 12,630；非局部或共享声明 152；指针其他使用 127；直接 VarDecl 形状 104；初始化形状 15。 | §6.5.3.2 约束解引用操作数类型（标）。直接 return 和特定 `int *` 初始化属限。覆盖同一声明的其他引用及重叠风险属证与编。ParmDecl 已识别，规则只接受 VarDecl。 |
| [V2-03](../src/edgm_second/mr_v2/v2_03_prototype_argument.py#L21) | 0004@131:129 `func_43(g_46[3], &g_9[1])`，直接固定原型为 `const int (struct S0, int *)`，记录实参是 ArraySubscriptExpr。0157@111:117 的单实参记录值来自 CallExpr。 | 257 / 224 / 0。固定单实参形状 197；直接变量形状 19；非局部或共享声明 5；返回位置 3。 | 对有原型的相应形参证明赋值转换（标、证）。仅接受一个实参、同块 return、唯一已初始化的异型局部记录且先前无写入（限、证）。真实直接调用与形参绑定通过，未发现绑定丢失。 |
| [V2-04](../src/edgm_second/mr_v2/v2_04_aggregate_write.py#L26) | 0004@331:17 `(*g_214) = l_213`，两侧均为同一 `struct S0`，右侧直接绑定局部 VarDecl，左侧为 UnaryOperator。0056@355:17 左右绑定同一个变量。 | 290 / 290 / 0。直接 VarDecl 形状 254；不同未限定局部对象 19；隔离函数体 13；直接语句 4。 | C11 可修改左值判断允许解引用左值（§§6.3.2.1、6.5.16）。把左值限制为裸 VarDecl 属限；如要支持间接左值，仍需证明被指对象及递归 const 传播（证）。私有函数、两对象和唯一后续读取用于保持现有隔离证明。 |
| [V2-05](../src/edgm_second/mr_v2/v2_05_bitfield_width.py#L25) | 0001@22:11 `signed f0 : 21`，FieldDecl 属于 StructDecl，类型为 `int`，宽为 21。 | 539 / 539 / 0。全部先拒于隔离 unsigned 位域。 | 目标类型可容位宽属 §6.7.2.1p4（标、证）。unsigned、隔离记录和特定书写属限；目标身份及物理宽度 token 仍需核验（证、编）。 |
| [V2-06](../src/edgm_second/mr_v2/v2_06_sizeof_bitfield.py#L22) | 未观察到 `sizeof` 表达式操作数直接绑定 FieldDecl。 | 0 / 0 / 0。无可追踪位点。 | §6.5.3.4p1 涉及真实位域操作数。普通 sizeof 节点或仅有位域声明不足。 |
| [V2-07](../src/edgm_second/mr_v2/v2_07_assertion_ice.py#L23) | 未观察到有表达式操作数的 StaticAssert。 | 0 / 0 / 0。无可追踪位点。 | §§6.6p6、6.7.10p2 的整型常量表达式及值须独立证明；直接枚举与特定 sizeof 路径为有限实现。 |
| [V2-08](../src/edgm_second/mr_v2/v2_08_generic_match.py#L22) | 未观察到 `_Generic` 及其控制表达式。 | 0 / 0 / 0。无可追踪位点。 | §6.5.1.1p2 需核对控制类型、所有关联和默认项；普通转换节点无法提供这些关系。 |
| [V2-09](../src/edgm_second/mr_v3/v2_call_arity_extension.py#L8) | 0003@48:14 `func_2(g_5, l_6)` 的实参和 `short, unsigned int` 原型均已绑定，最后一个是 DeclRefExpr。0001@108:5 为 `func_1()`，可见原型为 `(void)`。0017@104:53 的唯一实参为比较表达式。 | 1,990 / 1,990 / 0。末实参非简单字面量 1,159；唯一实参非简单字面量 331；无实参可删 500。 | 固定原型参数数目属 §6.5.2.2p2（标）；已有可删实参属本变换的必要条件。整数文字限制属限，逗号、闭括号和范围检查属编。扩大到复杂表达式还需证明删掉的求值及相关影响。 |
| [V2-10](../src/edgm_second/mr_v2/v2_10_return_conversion.py#L21) | 0001@81:5 `return g_8`，真实绑定文件作用域 `struct S0` VarDecl。0004@395:5 `return g_77.f2`，绑定 FieldDecl。0157@346:13 的局部对象路径已走到异型对象选取。 | 356 / 356 / 0。非局部或共享声明 148；直接 VarDecl 形状 103；中间语句 60；不同块 26；非隔离声明 11；缺唯一异型对象 8。 | 书写与局部隔离为限、证。§6.8.6.4p3 的转换语义和 §6.5.16.1 的赋值约束需分别论证。即使语义对照可构造，此规则仍保留强制诊断义务 UNKNOWN。 |
| [V2-11](../src/edgm_second/mr_v2/v2_11_array_redeclaration.py#L23) | 未观察到数组 VarDecl→同实体的先行 canonical 声明。 | 0 / 0 / 0。无可追踪位点。 | 同一实体及数组界兼容属标、证；两个 `extern int` 属限。 |
| [V2-12](../src/edgm_second/mr_v2/v2_12_bitfield_address.py#L20) | 0004@130:26 `&g_196.f3` 绑定 30:13 的 `int` FieldDecl。0822@218:26 `&g_66.f2.f2` 绑定 24:14 的 `uint32_t` 字段，canonical 为 `unsigned int`。 | 1,073 / 1,073 / 1。1,072 个先拒于唯一普通 unsigned 字段组合条件。 | 位域不能取址属 §6.5.3.2p1；要求原字段普通、受影响引用已知属证。仅接受未限定 UINT 结构体字段属限。以前已修复等价 typedef 写法，本轮重现唯一通过。 |
| [V2-13](../src/edgm_second/mr_v2/v2_13_vm_scope.py#L18) | 0004@323:21 `goto lbl_198` 位于 IfStmt 内，真实绑定 242:1 的 LabelStmt。 | 253 / 253 / 0。均先拒于 goto 与 label 的同块直接子节点条件。 | §6.8.6.1p1 要证明从变长修改类型标识符作用域外跳入内部（标、证）。同块、紧邻声明及无其他 token 属限与编；当前样本未到达相邻 VLA 检查。 |
| [V2-14](../src/edgm_second/mr_v2/v2_14_case_collision.py#L22) | 0001@62:9 `case 1:`，最近 switch 为同一主文件节点，case 转为 `unsigned int`，有先行 case。 | 500 / 500 / 500。无首拒。 | §6.8.4.2p3,p5 要在同一 switch 的转换后值域核对重复。当前支持 INT/UINT 及可证明的整常量，代表点通过。 |
| [V2-15](../src/edgm_second/mr_v2/v2_15_case_ice.py#L17) | 有 case 节点，未观察到 case 操作数绑定枚举常量。 | 0 / 0 / 0。无可追踪位点。 | §6.8.4.2p3、§6.6p6 约束 ICE；单枚举和唯一受影响引用是隔离编辑前提。 |
| [V2-16](../src/edgm_second/mr_v2/v2_16_array_element_completeness.py#L18) | 0004@53:18 `g_46[4]`，canonical 为 `struct S0[4]`，真实 TYPE_REF 及 InitListExpr。0017@76:14 的 union 数组是块作用域。 | 178 / 178 / 0。记录元素及无初始化器形状 133；文件作用域定长数组 45。 | §6.7.6.2p1 要求元素类型完整。文件作用域和直接 struct 拼写属限；隔离定义变更的其他消费者及初始化相关的非目标影响属编、证。 |
| [V2-17](../src/edgm_second/mr_v2/v2_17_static_initializer.py#L19) | 未观察到文件静态初始化器直接绑定枚举。 | 0 / 0 / 0。无可追踪位点。 | 修复公共 AST 角色误辨。合法对照确认 `static int a[E];` 的 E 是数组界，`static int b = (E);` 才有此语义关系。§6.7.9p4 与 §6.6 的常量判断保持。 |
| [V2-18](../src/edgm_second/mr_v2/v2_18_positive_constant_bound.py#L20) | 未观察到常量数组界直接绑定枚举。 | 0 / 0 / 0。无可追踪位点。 | §6.7.6.2p1 约束正的常量界；独占枚举使用是编辑隔离。本轮合法对照证实该关系与 V2-17 可分开。 |
| [V2-19](../src/edgm_second/mr_v2/v2_19_generic_associations.py#L23) | 未观察到同一 `_Generic` 的类型关联。 | 0 / 0 / 0。无可追踪位点。 | §6.5.1.1p2 要检查关联表内的类型兼容性；特定基本类型属限。 |
| [V2-20](../src/edgm_second/mr_v2/v2_20_compound_literal_completeness.py#L19) | 未观察到记录类型的 CompoundLiteralExpr。 | 0 / 0 / 0。无可追踪位点。 | §6.5.2.5p1 涉及复合字面量类型，声明的花括号初始化不能替代。取址和唯一消费者属当前隔离形状。 |
| [V2-21](../src/edgm_second/mr_v2/v2_21_vla_initializer.py#L18) | 0017@77:19 `const int32_t l_12[1] = {0xE3BC4AEEL}`，canonical 为 `const int[1]`，直接子节点另有 typedef 引用。0001@70:18 是 `unsigned int[2][4]`。 | 2,166 / 2,166 / 0。2,060 个仍先拒于定长 int 元素条件。原 106 个界/初始化器现在能进入后续条件，其中 104 个缺单元素初始化，2 个缺唯一已有 VLA 界。0017@77:19 进入后者。 | 修复将 TYPE_REF 误计为界或初始化器的实现错误。要求已有唯一受证明的 VLA 界、未遮蔽的 int 形参及一个元素的初始化形状（证、限）。§6.7.9p3 排除对 VLA 初始化。 |
| [V2-22](../src/edgm_second/mr_v2/v2_22_thread_storage.py#L22) | 未观察到带 `_Thread_local` 的同对象重声明。 | 0 / 0 / 0。无可追踪位点。 | §6.7.1p3 适用于同对象声明的一致性；相同拼写不能替代实体绑定。 |
| [V2-23](../src/edgm_second/mr_v2/v2_23_restrict_object_pointer.py#L20) | 未观察到 canonical 指针带 restrict 的形参。 | 0 / 0 / 0。无可追踪位点。 | §6.7.3p2 要判定实际指向对象的指针及限定层；还需 typedef 可见性和引用闭合。 |
| [V2-24](../src/edgm_second/mr_v2/v2_24_atomic_specifier.py#L19) | 未观察到 canonical 原子对象声明。 | 0 / 0 / 0。无可追踪位点。 | §6.7.2.4p3 约束原子类型说明符的操作数；文件作用域及简单书写属限。 |
| [V3-01](../src/edgm_second/mr_v3/v3_01_missing_label.py#L12) | 与 V2-13 同见 0004@323:21，goto→label 已绑定，goto 的直接父节点为 IfStmt。 | 253 / 253 / 0。均先拒于 goto/label 同块直接子节点条件。 | §6.8.6.1p1 要求标签位于同一函数（标）。同块、单一引用、标签体限 return 或空语句以及安全改名用于限制影响（证、编、限）；规则尚未到达后级条件。 |
| [V3-02](../src/edgm_second/mr_v3/v3_02_register_alignment.py#L14) | 未观察到变量声明上的对齐属性。 | 0 / 0 / 0。无可追踪位点。 | §6.7.5p2 约束对齐说明符与 register；局部自动 int 和直接返回是实现形状。 |
| [V3-03](../src/edgm_second/mr_v3/v3_03_typedef_redeclaration.py#L14) | 有 typedef，未观察到同实体的 typedef 重声明链。 | 0 / 0 / 0。无可追踪位点。 | §6.7p3 涉及同作用域类型重定义时的类型及 VM 事实；普通 typedef 传播不能替代重声明绑定。 |

## 语义成立与诊断质量

- 独立约束证明由 [compare_facts](../src/edgm_second/mr_v2/base.py#L29) 从合法侧和计划后类型事实推导。C11 §5.1.1.3p1 对违反语法规则或约束的翻译单元要求至少一条诊断。类别、error/fatal 合同和精确位置有各自的项目依据。内容只能核验诊断实际表述且具有独立依据的事实。[WG14 N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)
- [旧版计划构造](../src/edgm_second/mr_v2/native.py#L164) 在局部证明后仍要求至少一个可映射的合同锚点，原因是[旧精确比较器](../src/edgm_second/diagnostic_comparison.py#L23) 依赖这个字段。这个计划格式的门槛会阻止欠缺位置模型的动作进入旧诊断协议。它不能推翻已经证明的局部语义。只读追踪单独保存 `local_proof`、失败阶段和 `exact_anchor`；独立对照确认缺锚点或锚点越界时仍能保留 `PROVED_LOCAL`。强制诊断义务未证实的 V2-10 是另一个问题。冻结实验合同及综合评估入口保持原样。
- 在本批 P0 的实测首拒中，精确锚点拒绝为 **0**。内容可判定性和诊断文本分类均不参与适用性检查，属于 [V3 质量准备和结果比较](../src/edgm_second/mr_v3/quality.py#L98)；因此没有这两类首拒。合法 AST 已读取的编译器前端诊断仅用于确认解析状态。

## 复验

两侧各 500 份源码均重新解析成功，1,000 份源码身份与冻结记录一致。V2-21 的首拒分布在两侧各影响 84 份源码、106 个位置。两侧的 AST 节点计数、语义关系计数、相关位置数及逐源码静态合格偏移在 27 条规则上均无变化。扩充侧仍为 V2-01 872 个、V2-12 1 个、V2-14 500 个。其余 24 条没有静态合格位置。

[同归档复验与现场追踪](../evidence/mr_p0_precondition_trace.json) 收录 14 份 P0 的 36 条代表追踪和全量差异记录。43 项定向回归通过，62 份历史诊断回执离线重放结果与冻结版逐字节一致。第一研究点、归档、冻结 Oracle、历史判分与用户已有工作区修改通过路径差异核验。

复现入口为 [P0 追踪脚本](../scripts/trace_mr_p0_preconditions.py) 与 [配对语料只读入口](../scripts/build_paired_legal_corpus.py)。默认使用原冻结 census 选择样本，若规则修复改变首拒，应传 `--census` 指向复验输出的 `per_source.json.gz`。追踪会在分桶无法重现时退出，避免将两次运行的首拒混写。固定对照位于 [test_mr_applicability_closure.py](../tests/test_mr_applicability_closure.py)。这里的静态合格数量不能推导诊断正确率或缺陷检测能力。
