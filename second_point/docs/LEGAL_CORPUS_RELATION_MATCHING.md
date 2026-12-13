# 合法语料与 MR 语义条件匹配验收

同一批 500 份通用扩充程序中，**V2-14 从 0 个合格位置变为 500 个，覆盖全部 500 份扩充程序**。原生侧仍只有 V2-01 通过完整静态检查。扩充侧现在有 V2-01 与 V2-14 两条规则通过。另独立准备了 8 份合法语义对照，并从冻结证据重建了 27 条规则各自的合法 P0 见证。三类材料分别记录。

## V2-14 的修复依据

C11 §6.8.4.2p3 要求 case 使用整型常量表达式，并且同一 switch 所属的 case 在转换后取值互异。p5 要求先对控制表达式执行整数提升，再将各 case 值转换为提升后的类型。原规则只接受控制表达式的 canonical 类型为 int，归档扩充器的控制对象则是 unsigned int。C11 §6.3.1.1 允许 unsigned int 保持其类型，§6.2.5p9 保证 int 可表示的非负值在对应的 unsigned int 中保值。因而对这组经过 AST 类型核验的直接书写非负十进制 int 字面量，可以独立证明转换值及碰撞关系。[WG14 N1570](https://www.sigbus.info/n1570)

[V3 入口](../src/edgm_second/mr_v3/integration.py) 显式启用了 INT 与 UINT 子域，复用[既有 V2-14](../src/edgm_second/mr_v2/v2_14_case_collision.py) 的最近 switch 归属、字面量 AST 类型、范围与相异值证明。V2 原入口仍使用原 INT 限制。两侧都保留真实所属语句、直接字面量、编辑区间和证据位置条件。独立材料验证了内外两个 switch 中相同数值各自归属。负值、带后缀常量、长整数控制及复杂常量求值保留拒绝。

对[冻结的配对语料](../evidence/paired_legal_corpus/pairs.json) 核验了归档和全部 1,000 份源码的哈希。500 份原始源码在原口径中均无 V2-14 关系，本轮沿用未改的关系提取结果。对 500 份扩充源码重跑了 V2-14 只读前置检查，逐份节点数、关系数和位置数与冻结证据一致。原先被 int 类型门槛挡住的 500 个位置通过了余下检查。其余 26 条规则继续引用对应的冻结语料计数及本轮固定对照结果。[逐份前后对照](../evidence/legal_relation_matching/results.json.gz)

## 27 条 MR 与合法语料的匹配

表中的归档相关关系与合格位置均为 **原生 / 通用扩充**，基于原 500 对语料；固定 P0 用于验证受限语义关系的可表达性。条款和源码对照见[规则工作簿](MR_V3_RULE_WORKBOOK.xlsx)，规则具体证明边界见[验收范围定义](../scripts/mr_v3_audit_scope.py)。

| MR | C11 规则要求 | 当前所需语义结构和实现条件 | 归档相关关系 | 归档合格位置 | 冻结 P0 |
| --- | --- | --- | ---: | ---: | --- |
| V2-01 | 一个对象指针操作数及一个整数 | 多级下标的数组声明及直接使用闭合 | 20,237 / 20,237 | 872 / 872 | 通过 |
| V2-02 | 一元 * 操作数具有指针类型 | 本地 int*、取址初始化、唯一直接 return 解引用 | 13,028 / 13,028 | 0 / 0 | 通过 |
| V2-03 | 原型参数满足简单赋值约束 | 单参数直调、已初始化且不同身份的本地记录 | 257 / 257 | 0 / 0 | 通过 |
| V2-04 | 左操作数是可修改左值 | 两层嵌套结构体的整对象简单赋值 | 290 / 290 | 0 / 0 | 通过 |
| V2-05 | 非负 ICE 且不超过底层类型位宽 | 目标绑定的简单 unsigned 位域整数位宽 | 539 / 539 | 0 / 0 | 通过 |
| V2-06 | sizeof 不得用于指定位域的表达式 | 私有单字段记录，唯一直接 sizeof 字段表达式 | 0 / 0 | 0 / 0 | 通过 |
| V2-07 | 静态断言表达式为整数常量表达式 | 独占枚举依赖的静态断言及有界 sizeof 补充 | 0 / 0 | 0 / 0 | 通过 |
| V2-08 | 无 default 时恰有一个兼容关联 | 直接 return 的 _Generic 整数转型控制及受限关联 | 0 / 0 | 0 / 0 | 通过 |
| V2-09 | 原型调用的实参数量须与形参数量相符 | 主文件固定非变参原型；删除最后一个简单整数字面量 | 1,990 / 1,990 | 0 / 0 | 通过 |
| V2-10 | §6.8.6.4p3 的返回转换语义 | 直接返回已初始化的不同标记记录 | 356 / 356 | 0 / 0 | 诊断义务未证 |
| V2-11 | 同作用域同实体声明类型兼容 | 两个文件作用域 extern int 单层常量数组重声明 | 0 / 0 | 0 / 0 | 通过 |
| V2-12 | 取址操作数不能是位域 | 直接 & 作用于原有 unsigned int struct 成员 | 1,073 / 1,073 | 0 / 0 | 通过 |
| V2-13 | goto 不得由作用域外跳入 VM 标识符作用域 | 相邻 VLA 声明、goto、label 的单块关系 | 253 / 253 | 0 / 0 | 通过 |
| V2-14 | 同一 switch 下转换后 case 值唯一 | 同一 switch 的 INT 或 UINT 控制类型，直接非负十进制 int 字面量 | 0 / 500 | 0 / 500 | 通过 |
| V2-15 | case 表达式为 ICE | case 使用唯一文件作用域匿名枚举字面量 | 0 / 0 | 0 / 0 | 通过 |
| V2-16 | 数组元素不可为不完整类型 | 文件作用域、单层定长 struct 数组与相邻记录定义 | 178 / 178 | 0 / 0 | 通过 |
| V2-17 | 静态/线程对象初始化须用标准常量或字符串 | 静态 int 以唯一枚举标识符初始化 | 0 / 0 | 0 / 0 | 通过 |
| V2-18 | 数组常量界应大于零 | 文件作用域 int 数组的唯一枚举常量界 | 0 / 0 | 0 / 0 | 通过 |
| V2-19 | 不能有两个兼容类型的关联 | 直接 _Generic 的 long 控制，int/short 关联及默认 | 0 / 0 | 0 / 0 | 通过 |
| V2-20 | 复合字面量类型为完整对象或未知界数组，排除 VLA | 直接取址的局部 struct 复合字面量 | 0 / 0 | 0 / 0 | 通过 |
| V2-21 | 被初始化的实体类型不能是 VLA | 单元素初始化 int 数组，复用已证 int 参数作为 VLA 界 | 2,166 / 2,166 | 0 / 0 | 通过 |
| V2-22 | _Thread_local 声明属性须一致 | 文件作用域 int 的两个同实体 _Thread_local 声明 | 0 / 0 | 0 / 0 | 通过 |
| V2-23 | restrict 只用于指向对象类型的指针 | 带 restrict 的对象指针形参与唯一可见函数 typedef | 0 / 0 | 0 / 0 | 通过 |
| V2-24 | _Atomic(type-name) 的类型名不能已带限定 | 文件作用域 _Atomic(int)，无引用 | 0 / 0 | 0 / 0 | 通过 |
| V3-01 | goto 标识符须命名同一函数内的标签 | 同一块中唯一 goto 绑定的普通标签 | 253 / 253 | 0 / 0 | 通过 |
| V3-02 | register 对象不得有对齐说明符 | 自然对齐局部 int，已初始化且唯一直接返回值用点 | 0 / 0 | 0 / 0 | 通过 |
| V3-03 | 同作用域无链接 typedef 的例外仅适用相同非 VM 类型 | 同块两份同 canonical 无消费者的 int typedef | 0 / 0 | 0 / 0 | 通过 |

原扩充器提供 typedef 链和一般枚举引用。V3-03 需要无消费者的同块同实体 typedef 重声明。V2-07、V2-15、V2-17、V2-18 分别需要枚举值实际参与静态断言、case、静态初始化及数组常量界，还要求证明当前编辑不会影响其他用点。原扩充模板的枚举引用位于普通表达式，未形成这些关系。已有结构但仍不合格的规则继续受绑定、使用闭合、目标位宽或控制流条件约束。V2-10 只识别固定合法 P0 的记录返回关系，强制诊断义务保留弃权。

## 独立合法材料

[合法语义材料](../legal_relation_controls/) 单列为人工标准对照。每份材料保留源码哈希、真实 AST 关系、合格位置或拒绝原因，以及 GCC 15.1.0 和 Clang 22.1.0 的合法侧回执。8 份材料共 16 次新语法检查，使用 -std=c11 -fsyntax-only -pedantic-errors，全部返回 0。27 份冻结 P0 的 54 份已有合法侧回执均为退出 0。本轮按源码哈希重建 AST 见证，26 条取得静态通过，V2-10 保持弃权。

| 独立对照 | 实际结果 |
| --- | --- |
| [unsigned_switch.c](../legal_relation_controls/unsigned_switch.c) | V2-14，2 个位置通过，分别绑定内外两个 switch。 |
| [switch_boundaries.c](../legal_relation_controls/switch_boundaries.c) | V2-14，长整数控制、负值和带后缀常量各有 1 个位置被拒绝。 |
| [enum_assert.c](../legal_relation_controls/enum_assert.c) | V2-07，唯一枚举常量引用直接绑定静态断言，1 处通过。 |
| [enum_case.c](../legal_relation_controls/enum_case.c) | V2-15，唯一枚举常量引用直接绑定 case，1 处通过。 |
| [enum_initializer.c](../legal_relation_controls/enum_initializer.c) | V2-17，唯一枚举常量引用直接绑定静态初始化器，1 处通过。 |
| [enum_array_bound.c](../legal_relation_controls/enum_array_bound.c) | V2-18，枚举值、数组实际常量界和唯一引用一致，1 处通过。 |
| [enum_shared_bound.c](../legal_relation_controls/enum_shared_bound.c) | V2-18，同一个枚举常量被两个数组界引用，两处均以 ENUM_HAS_OTHER_USES 拒绝。 |
| [typedef_redeclaration.c](../legal_relation_controls/typedef_redeclaration.c) | V3-03，同块等价书写的同一 typedef 重声明，1 处通过。 |

[合法材料验证入口](../scripts/validate_legal_relation_corpus.py) 复用双编译器准入与已有 AST 分析。本轮只读检查编辑范围、绑定及局部事实，未渲染 P1。两项[定向测试](../tests/test_legal_relation_matching.py) 验证最近 switch 绑定、实际转换值、旧入口限制及证据不足时弃权。历史 62 份诊断回执离线重放与冻结结果逐字节相同。

当前研究支持范围增加了合法通用扩充样本上的受限 switch 子域。人工对照证明其他几类目标语义关系可在合法材料中建立和核验，其来源与代表性单列。静态前置资格不能用于推断运行期行为、诊断准确率或真实缺陷发现收益。

从仓库根目录复现，输出文件使用新路径。

```bash
out=$(mktemp -d)
PYTHONPATH=second_point/src python3 second_point/scripts/validate_legal_relation_corpus.py "$out/results.json.gz"
PYTHONPATH=second_point/src python3 -m unittest discover -s second_point/tests -p test_legal_relation_matching.py -v
```

原有 500 对源码、第一研究点、冻结 Oracle、诊断证据和用户已有工作区改动保持原样。
