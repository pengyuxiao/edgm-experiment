# 第一研究点源码对照与 MR 工程核查

基准为 8d4c6d59。按实际导入与调用核对 94 个脚本，重点跟踪 03–47（含两个 31）、54–59、66–69、71 至底层。检查了 src/edgm/ast 公共解析、遍历、字节编辑及 src/edgm/mutators 的 56 个实现模块。脚本调用关系沿用[已核对的流水线](LEGAL_CORPUS_REUSE.md)。

## 基础设施与复用

| 对照项 | 第一研究点实现 | 第二研究点实现及本轮处理 |
| --- | --- | --- |
| AST 构建、预处理与异常 | [parse.py](../../src/edgm/ast/parse.py#L10) 和 [ast_utils.py](../../src/edgm/ast/ast_utils.py#L15) 各有解析函数，打印诊断后仍可遍历；[insert_conflicting_func_decl](../../src/edgm/mutators/insert_conflicting_func_decl.py#L23) 等另组装参数。 | [ast_extract](../src/edgm_second/ast_extract.py) 使用明确 C11 参数，调用者检查 AST 错误。V3 核验头文件及依赖，对来源不明的宏或坐标弃权。修复原来抽取器和 Profiler 从磁盘读取再独立解析的问题，绑定已读取、已哈希的同一字节快照。 |
| AST 遍历和主文件 | [collect_interesting_nodes](../../src/edgm/ast/ast_utils.py#L71) 递归选取节点，公共 helper 只比 basename。部分算子另比绝对路径或使用 samefile，例如 [binary_op_incompatible_adv](../../src/edgm/mutators/binary_op_incompatible_adv.py#L140) 与 [implicit_conv_poison_adv](../../src/edgm/mutators/implicit_conv_poison_adv.py#L174)。 | 保留无位置的 TU 根，按完整路径区分主文件和头文件；cursor 哈希只用于缩小索引查找，仍核对本 TU 的 cursor 相等性。继续排除同 basename 异目录文件。 |
| 节点、类型及表达式 | [binary_op_incompatible_adv](../../src/edgm/mutators/binary_op_incompatible_adv.py#L154) 按 canonical 类型分类，优先取两个操作数之间的 token，允许范围内 token 回退。[implicit_conv_poison_adv](../../src/edgm/mutators/implicit_conv_poison_adv.py#L216) 分辨初始化、赋值、返回和条件语境。[array_oob_index](../../src/edgm/mutators/array_oob_index.py#L112) 读取下标子节点和 canonical 类型，另有按名字选数组的路径。 | [type_fact](../src/edgm_second/native_array_analysis.py#L21) 保留派生顺序、限定符、数组界和 tag 身份。表达式查询区分操作数角色与转换。修复了 sizeof 后的注释被误当成操作数起点，继续要求表达式操作数的完整物理范围。 |
| 声明、引用及调用 | [param_delete](../../src/edgm/mutators/param_delete.py#L28) 用 FunctionDecl 的 USR 与调用的 referenced 建图，再按 USR 找各声明的形参。[arg_delete](../../src/edgm/mutators/arg_delete.py#L28) 使用 get_arguments 和实参范围。[field_delete](../../src/edgm/mutators/field_delete.py#L13) 用字段键连接引用；[func_delete](../../src/edgm/mutators/func_delete.py#L11) 有名称回退。 | 修复外层 CallExpr 缺引用时遗漏带括号直接调用。V2-03、V2-09 和后续统计统一使用实际设计器的声明绑定及调用点类型。V2-03 直接复用编辑规划器的 AST，消除第二次解析及跨快照索引推断。函数指针、旧式无原型及不一致身份继续弃权。 |
| 源码位置与编辑范围 | [SourceRewriter](../../src/edgm/ast/rewrite.py#L5) 按半开字节区间检查越界和重叠，写出改动后文件。部分算子通过行列进入 Python 文本索引，如 [arg_delete](../../scripts/08_mutate_arg_delete.py) 调用的 _loc_to_offset，多字节文本下不能等同字节索引。 | 使用同一源码字节、局部绑定与事前范围证明。修复 [Snapshot.span](../src/edgm_second/mr_v2/native.py#L90) 只核对 cursor 文件的问题，增加两个 extent 端点对主文件的校验。 |
| 词法与控制流回退 | [insert_switch_goto_vla_adv](../../src/edgm/mutators/insert_switch_goto_vla_adv.py#L116) 用文本找 case 与插入点。[insert_duplicate_switch_case](../../src/edgm/mutators/insert_duplicate_switch_case.py#L53) 递归收集标签，未阻断嵌套 switch。部分算子找候选失败会返回 False，另有人工插入回退。 | 保留最近 switch 归属、范围隔离和绑定证明，区分语法子域不适用、证据不足及标准义务弃权。 |

复用的是已在第一研究点使用的 libclang 实参/操作数与引用绑定方法，以及半开字节范围约定。复用的代码接口是第二研究点已有的公共 AST 快照、类型分析和绑定查询。第一研究点的固定参数解析、basename 过滤和直接落盘编辑无法同时提供本轮所需的主文件身份及独立映射，未作为直接依赖引入。

底层实际检查包含以下三组。模块名对应 src/edgm/mutators 中的同名源码。

- 经典节点与声明编辑组。for_delete、vardecl_delete、func_delete、arg_delete、param_delete、field_delete、insert_illegal_break、insert_illegal_continue、insert_undefined_goto、insert_illegal_case_default、prune_struct_to_forward_decl、prune_nonvoid_return、prune_var_init。检查了候选来源、cursor 角色和删除/插入范围。
- 类型、表达式和控制流组。insert_conflicting_func_decl、insert_param_type_conflict、return_type_conflict、insert_illegal_cast、array_oob_index、global_use_wrong_type、var_static_extern_conflict_adv、func_inline_conflict_adv、insert_bad_free_call、insert_bad_array_subscript、insert_bad_ret_stackaddr、insert_deref_nonptr_expr、insert_invalid_assign_lhs、insert_nonconst_global_init、swap_call_args_mismatch、insert_struct_type_mismatch、insert_goto_vla、insert_bad_designator_init、insert_illegal_self_nested_struct、insert_typedef_chain_proto_conflict、insert_switch_goto_vla_adv、insert_illegal_function_type_object_adv、define_hijack_identifier_adv、add_const_keep_writes_adv、break_deref_lvalue_adv、array_to_pointer_keep_subscript_adv、move_decl_after_first_use_adv、redeclare_conflicting_type_adv、for_init_inject_bad_expr_adv、binary_op_incompatible_adv、implicit_conv_poison_adv。实际混用了 canonical 类型、token、正则、名称与原位编辑，有些入口完全走词法扫描。
- 54–59、66–69、71 组。insert_duplicate_switch_case、delete_enum_constant、delete_typedef_decl、delete_label_stmt、insert_duplicate_enum_constant_adv、insert_duplicate_struct_field_adv、insert_typedef_redefinition_conflict_adv、insert_invalid_bitfield_width_adv、insert_flexible_array_not_last_adv、insert_return_value_in_void_adv、insert_return_void_in_nonvoid_adv。多数自己解析和选节点，再通过 SourceRewriter 落盘。67 选真实字段作锚后插入固定负宽字段，V2-05 则依赖已绑定的目标位宽，证明义务不同。合法扩充单列为 diversify_syntax。

## 27 条 MR 的源级结论

数量来自[冻结 500 份扩充程序](../evidence/paired_legal_corpus/comparison.json)，V2-14 使用[已验证的同语料复查](../evidence/legal_relation_matching/results.json.gz)。数量为相关位置 / 合格位置。拒绝原因是首次失败条件。本轮验证修复前后的独立合法对照，未重算 500 对统计。

| MR | 冻结位置 / 合格 | 核查结论 |
| --- | ---: | --- |
| [V2-01](../src/edgm_second/mr_v2/v2_01_subscript.py#L25) | 6,050 / 872 | canonical 数组声明及下标链已识别。4,708 个超出现有数组形状，470 个涉及扩展/取址，需证明额外影响。 |
| [V2-02](../src/edgm_second/mr_v2/v2_02_indirection.py#L21) | 13,028 / 0 | 12,630 个有解引用 opcode 但不在直接 return 语境。局部 int 指针、取址初始化及唯一使用是当前影响证明的子域。 |
| [V2-03](../src/edgm_second/mr_v2/v2_03_prototype_argument.py#L21) | 224 / 0 | 197 个首先遇固定单实参或原型检查。修复括号直接调用和二次解析。同块唯一初始化异型记录以及写入闭合仍保留。 |
| [V2-04](../src/edgm_second/mr_v2/v2_04_aggregate_write.py#L26) | 290 / 0 | 有记录整体赋值，254 个不能以现有直接 VarDecl 形状绑定。应继续证明真实记录身份、按值成员路径及使用隔离。 |
| [V2-05](../src/edgm_second/mr_v2/v2_05_bitfield_width.py#L25) | 539 / 0 | 539 个位域不合隔离的 unsigned 子域。隔离及书写是实现范围，目标位宽与类型身份需要独立核实。 |
| [V2-06](../src/edgm_second/mr_v2/v2_06_sizeof_bitfield.py#L22) | 0 / 0 | 需要 sizeof 操作数直接绑定字段。复现并修复注释漏识别，保留 type-name 排除、同字段身份及额外用点检查。冻结零值沿用旧口径。 |
| [V2-07](../src/edgm_second/mr_v2/v2_07_assertion_ice.py#L23) | 0 / 0 | 扩充缺 STATIC_ASSERT→枚举的关系。sizeof 子路径复用已修复的操作数查询，仍须核对枚举实际值和唯一引用。 |
| [V2-08](../src/edgm_second/mr_v2/v2_08_generic_match.py#L22) | 0 / 0 | 缺 _Generic 控制关系。现有 AST 类型及有限关联表只证明直接 return 的受限转换形状。 |
| [V2-09](../src/edgm_second/mr_v3/v2_call_arity_extension.py#L8) | 1,990 / 0 | 500 个无实参可删，其余先遇字面量限制。统一统计和规则所用的原型绑定，固定非变参和词法分隔符证明仍在。 |
| [V2-10](../src/edgm_second/mr_v2/v2_10_return_conversion.py#L21) | 356 / 0 | 有记录返回关系，先受来源、作用域和中间影响限制。即使固定 P0 的身份可绑定，强制诊断义务仍为 UNKNOWN。 |
| [V2-11](../src/edgm_second/mr_v2/v2_11_array_redeclaration.py#L23) | 0 / 0 | 缺同实体数组重声明。两个 extern int 属于实现形状，同实体 canonical 身份及界兼容是证明前提。 |
| [V2-12](../src/edgm_second/mr_v2/v2_12_bitfield_address.py#L20) | 1,073 / 0 | 成员取址已被识别，1,072 个缺唯一普通 unsigned 字段形状，另 1 个书写超域。保留真实字段绑定与影响限制。 |
| [V2-13](../src/edgm_second/mr_v2/v2_13_vm_scope.py#L18) | 253 / 0 | goto 已绑定 label，全部先遇同块门槛；还需独立证明相邻 VLA 声明与作用域跨越。 |
| [V2-14](../src/edgm_second/mr_v2/v2_14_case_collision.py#L22) | 500 / 500 | 最近 switch 归属和整数提升的 INT/UINT 保值子域由前轮证实。不可替换成第一研究点会收集嵌套标签的递归实现。 |
| [V2-15](../src/edgm_second/mr_v2/v2_15_case_ice.py#L17) | 0 / 0 | 有 case 节点但无 case→枚举绑定，保留单个枚举根与唯一使用的隔离证明。 |
| [V2-16](../src/edgm_second/mr_v2/v2_16_array_element_completeness.py#L18) | 178 / 0 | 133 个先遇完整记录元素/无初始化形状，45 个先遇文件定长条件。保留真实记录身份与完整性时点。 |
| [V2-17](../src/edgm_second/mr_v2/v2_17_static_initializer.py#L19) | 0 / 0 | 缺文件静态初始化器直接使用枚举。普通对象读取与可用于静态初始化的常量须分别判定。 |
| [V2-18](../src/edgm_second/mr_v2/v2_18_positive_constant_bound.py#L20) | 0 / 0 | 缺数组界→枚举引用。常量界必须为正；独占引用约束用于保持其它使用隔离。 |
| [V2-19](../src/edgm_second/mr_v2/v2_19_generic_associations.py#L23) | 0 / 0 | 缺 _Generic 关联。具体 long/int/short 属实现形状，类型兼容与同表归属是依据。 |
| [V2-20](../src/edgm_second/mr_v2/v2_20_compound_literal_completeness.py#L19) | 0 / 0 | 缺记录复合字面量。现有取址及唯一消费者用于隔离，同一记录在用点的完整性须证明。 |
| [V2-21](../src/edgm_second/mr_v2/v2_21_vla_initializer.py#L18) | 2,166 / 0 | 2,060 个先拒于受限 int 定长数组形状，106 个缺界和初始化器组合。保持参数真实绑定与变长界证明。 |
| [V2-22](../src/edgm_second/mr_v2/v2_22_thread_storage.py#L22) | 0 / 0 | 缺 _Thread_local 同实体重声明。固定两次书写属实现形状，canonical 实体一致性仍必需。 |
| [V2-23](../src/edgm_second/mr_v2/v2_23_restrict_object_pointer.py#L20) | 0 / 0 | 缺 restrict 指针形参；限定层、被指函数类型、typedef 可见性与使用闭合仍须核对。 |
| [V2-24](../src/edgm_second/mr_v2/v2_24_atomic_specifier.py#L19) | 0 / 0 | 缺原子对象类型。文件作用域简单形状属实现范围，原子操作数实际限定性质须证明。 |
| [V3-01](../src/edgm_second/mr_v3/v3_01_missing_label.py#L12) | 253 / 0 | 真实 goto→label 已绑定，253 个先遇同块条件。标准函数范围更宽，跨块编辑影响仍缺证明。 |
| [V3-02](../src/edgm_second/mr_v3/v3_02_register_alignment.py#L14) | 0 / 0 | 缺对齐属性。局部自动 int 和直接返回是当前形状，对齐 AST、存储类、独立用点身份仍必需。 |
| [V3-03](../src/edgm_second/mr_v3/v3_03_typedef_redeclaration.py#L14) | 0 / 0 | 有 typedef 链，没有同实体同块重声明。支持等价 signed int 拼写，仍要求无额外消费者。 |

## 验证

六项[独立合法工程对照](../tests/test_mr_source_infrastructure.py)覆盖括号直接调用、调用处原型、记录身份、共享 AST、sizeof 注释、字节位置及外部端点拒绝。公共类型、数组及图关系等相关回归共 75 项通过。用[已有合法侧入口](../scripts/validate_legal_relation_corpus.py)检查 27 个冻结合法 P0 和 8 个既有独立合法材料，26 条重建原静态通过位置，V2-10 保留弃权。8 份独立合法材料通过 16 次 GCC/Clang 检查。62 份历史诊断回执重放与冻结结果逐字节一致。

保留复杂别名和外部用途、宏坐标、源码布局/影响闭合及未证明的标准义务界限。当前修复验证了独立合法形状上的漏判，尚无改动后全量语料的新适用率。本轮未生成非法变体。第一研究点、配对语料、冻结 Oracle、历史判分及用户改动保持原样。
