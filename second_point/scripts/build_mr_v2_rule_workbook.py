"""Build the single-sheet MR V2 strategy workbook from rule code and frozen pairs."""
import argparse
from collections import defaultdict
from importlib import import_module
import json
from math import ceil
from pathlib import Path
from unicodedata import east_asian_width

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from edgm_second.active_enrichment import apply_edits
from edgm_second.environment import PROJECT
from edgm_second.mr_v2.registry import LOCAL_RULES
from edgm_second.mr_v2.rule_cli import EVIDENCE, specification
from edgm_second.source_edit import digest

FIELDS = ("MR编号", "中文策略名称", "英文策略名称", "语义依赖类别", "策略描述",
          "合法程序P0", "非法程序P1", "具体蜕变操作", "AST相关节点及依赖关系", "C11标准依据",
          "预期错误类别", "错误类型关键字", "预期错误位置", "独立Oracle推导依据",
          "与第一研究点变异算子的区别", "独立脚本名称", "实现状态", "已有实际验证证据",
          "当前适用性及限制")
WIDTHS = (11, 24, 32, 18, 43, 72, 72, 42, 42, 28, 27, 44, 37, 47, 51, 38, 21, 54, 52)

# English name; dependency class; strategy; concrete AST entities; first-point comparison.
NOTES = {
    1: ("Multilevel Array Subscript Operand", "派生类型与操作数",
        "保持原多级下标不动，把数组外两层压成一层，使末级下标的基底成为标量。",
        "VarDecl a → 同一实体的 DeclRefExpr → 两级 ArraySubscriptExpr；初始化列表随声明重排。",
        "array_to_pointer_keep_subscript_adv 也保留实际下标，使用声明形状及词法用量。V2-01 另证明同一真实声明、初始化映射与逐级操作数类型。"),
    2: ("Explicit Indirection Operand", "派生类型与操作数",
        "把同一语句块的独占指针 p 改成整数，保留真实 return *p。",
        "VarDecl x、VarDecl p、取址初始化、p 的唯一 DeclRefExpr、解引用 UnaryOperator 和 ReturnStmt。",
        "break_deref_lvalue_adv 可直接破坏解引用用点。这里由声明类型变化传到保留用点，并核对唯一使用。"),
    3: ("Record Argument to a Direct Prototype", "函数调用与返回",
        "用已初始化但类型不相容的记录对象替换单个实参，保留原型和其他语句。",
        "CallExpr → canonical FunctionDecl f → ParmDecl p / Param；实参分别绑定 struct A、struct B 对象。",
        "swap_call_args_mismatch 交换不同类别的实参。这里只替换一个位置，并用真实原型和赋值转换规则证明不相容。"),
    4: ("Recursive const Member and Aggregate Assignment", "聚合成员与使用",
        "给按值嵌套的叶成员加 const，保留两对象之间的整体赋值。",
        "外层 RecordDecl R → FieldDecl i → RecordDecl I / FieldDecl x；BinaryOperator (=) 绑定 a、b。",
        "add_const_keep_writes_adv 按局部写入和类型层选择 const 模式。本例从按值成员声明传到整个记录的可修改性。"),
    5: ("Bit-field Width Beyond the Target Limit", "聚合成员与使用",
        "把已存在具名 unsigned int 位域的正宽度改为绑定目标上限加一。",
        "RecordDecl → FieldDecl field → 位宽整数字面量；依赖目标 ABI，无下游引用参与本例。",
        "insert_invalid_bitfield_width_adv 在真实字段旁插入固定负宽度字段。本例编辑原字段，依赖目标宽度而非负常量；仍是局部字段约束，不独立算作跨节点传播。"),
    6: ("sizeof Applied to a Bit-field", "聚合成员与使用",
        "把普通字段改成合法的一位位域，保持已有 sizeof(r.m) 不动。",
        "FieldDecl m → MemberRefExpr r.m → sizeof 类型查询表达式；r 的初始化值可表示。",
        "field_delete 改字段存在性，非法位宽算子改字段宽度合法性。本例保持字段可解析，检验位域属性对实际 sizeof 用点的传播。"),
    7: ("Loss of an Integer Constant Expression in Static Assertion", "常量性与初始化",
        "把静态断言引用的枚举项改为同名同值的普通静态对象。",
        "EnumConstantDecl value → DeclRefExpr → StaticAssert；种子绑定版另有 sizeof 对原对象的引用。",
        "insert_nonconst_global_init 的用点是静态对象初始化。本例在保留值与引用拼写时改变实体类别，目标是断言 ICE。"),
    8: ("Loss of Generic Selection Match", "泛型关联",
        "只改 _Generic 控制 cast 的类型，使合法无 default 表中失去唯一匹配。",
        "GenericSelectionExpr 的 CStyleCastExpr 与关联类型表；外围 ReturnStmt 保持。",
        "一般表达式或类型扰动不验证关联表。本例固定合法关联表，独立判断控制类型与每项的兼容性。"),
    9: ("Argument Count of a Direct Prototype", "函数调用与返回",
        "删除直接、非可变参数、明确原型调用的一个实参，保持函数声明和剩余实参。",
        "CallExpr 的 DeclRefExpr → canonical FunctionDecl / FunctionProto；比较 ParmDecl 列表与实参列表。",
        "arg_delete 已用 AST 删除实参，编辑实质重合。差别应来自证明有效原型、固定元数、剩余实参与唯一缺参根因；适合作为基线，不把删除操作算作新机制。"),
    10: ("Assignment-like Return Conversion", "函数调用与返回",
         "对比可赋值与不可按简单赋值转换的返回表达式；本例只研究非 void 返回的转换边界。",
         "ReturnStmt → 所属 FunctionDecl 的返回类型；表达式的 DeclRefExpr → 两个不同的记录声明。",
         "return_type_conflict 改函数返回类型；空 return 或 void 带值属于明确形态约束。本项仅变返回值表达式，不能沿用这些算子的强制诊断结论。"),
    11: ("Conflicting Constant Bounds in Array Redeclarations", "重声明与存储期",
         "改同一实体在同一作用域内的第二份数组声明，使两个已知常量界不一致。",
         "两个 VarDecl canonical 相同；使用点 DeclRefExpr 绑定同一数组；ConstantArray 类型层可比较。",
         "redeclare_conflicting_type_adv 可按词法同名制造冲突。本项要求同一真实实体、同作用域和两个常量界，排除遮蔽与不完整界。"),
    12: ("Address-of Applied to a Bit-field", "聚合成员与使用",
         "把被一元 & 引用的普通字段声明改为合法位域，保留地址表达式。",
         "FieldDecl plain → MemberRefExpr p->plain → UnaryOperator (&)；读取记录字段身份与位宽。",
         "field_delete 移除成员并留下引用，目标通常是找不到字段。本项保留字段存在性，专门证明一元 & 的位域约束。"),
    13: ("Jump into a Variably Modified Scope", "控制流与作用域",
         "移动同一 goto，令它从 VLA 声明作用域外跳到该作用域内的原标签。switch 模式另证。",
         "GotoStmt → LabelStmt；VLA VarDecl 的声明点、复合语句和控制边共同确定源、目标作用域。",
         "insert_goto_vla / insert_switch_goto_vla_adv 可以引入新跳转与标签。本项验证已有边及现有 VM 声明的先后关系。"),
    14: ("Duplicate Converted Case Values", "控制流与作用域",
         "使同一个 switch 中两个 case 的转换后值相等。另一 switch 里的同值标签保持合法。",
         "CaseStmt 归属最近的 SwitchStmt；读取各 case ICE、控制表达式的整数提升类型和转换后值。",
         "insert_duplicate_switch_case 可复制现有标签。本项验证同一 switch 范围和转换后相等，相关编辑高度接近回归基线。"),
    15: ("Loss of an Integer Constant Expression in a Case Label", "常量性与初始化",
         "把 case 所引用的枚举项改成同名同值的普通对象，保留标签。",
         "EnumConstantDecl choice → DeclRefExpr → CaseStmt → SwitchStmt；用点拼写保留。",
         "直接注入非法 case 只提供局部坏标签。本项从实体类别变化推导 ICE 丢失，和 V2-07 共用 ICE 判据，目标上下文独立。"),
    16: ("Incomplete Array Element Type", "派生类型与操作数",
         "保持同一结构体标签，将完整定义后移到数组声明之后；后续使用仍看到完整定义。",
         "前向与完整 RecordDecl 的 canonical 标签；VarDecl entries 的数组元素类型依赖声明时点。",
         "prune_struct_to_forward_decl 可移除完整定义，影响后续多处使用。本例只更改早期数组声明能看到的完整性。"),
    17: ("Loss of a Static Initializer Constant", "常量性与初始化",
         "把静态对象初始化所读的枚举项改成普通对象，保留初始化表达式。",
         "EnumConstantDecl start → DeclRefExpr → 具有静态存储期的 VarDecl number 的初始化。",
         "insert_nonconst_global_init 直接替换初始化，目标约束重合。本项保留初始化用点，由上游实体类别改变导致不再满足允许的常量形式。"),
    18: ("Nonpositive Constant Array Bound", "派生类型与操作数",
         "改已有常量数组界所引用的枚举值，使数组声明的整数常量界从正数变为零。",
         "EnumConstantDecl width → DeclRefExpr → VarDecl values 的常量数组界，数组声明拼写不动。",
         "array_oob_index 改运行期使用的下标，越界不直接要求诊断。本项检验声明处正整数常量约束。若只将 [3] 改 [0]，它是局部边界回归；本例另绑定命名常量。"),
    19: ("Invalid Generic Association List", "泛型关联",
         "令两项关联类型写法不同但兼容，使用 long 控制类型和另一有效 default 来隔离表自身的约束。",
         "GenericSelectionExpr 中的关联 type-name 与 canonical 类型；default 和控制类型保持。",
         "一般表达式替换不评估关联表。V2-19 比较表内类型，V2-08 比较控制类型和有效表；相同节点不代表相同约束。"),
    20: ("Incomplete Type in a Compound Literal", "类型构造与限定",
         "让复合字面量处只能看到同标签的前向声明，保留初始化。下方仍给出完整定义。",
         "CompoundLiteralExpr 的 type-name → canonical RecordDecl；完整性在字面量位置判断。",
         "旧结构体定义删除会改变较大使用范围。本例以复合字面量为目标，与 V2-16 的数组声明约束分别统计。"),
    21: ("Initialization of a Variable-length Array", "常量性与初始化",
         "把已有固定界数组改为 VLA，保留它的初始化列表。",
         "VarDecl a 的显式界绑定 ParmDecl n；VariableArray 类型与 InitListExpr 同属一个声明。",
         "第一点的 VLA 注入可针对控制转移。本例把已有初始值与修改后的数组类型绑定，目标是 VLA 初始化限制。"),
    22: ("Inconsistent Thread Storage Across Declarations", "重声明与存储期",
         "去掉同一对象的一份声明上的 _Thread_local，保留另一份。",
         "两份 canonical VarDecl counter 与同一 DeclRefExpr；记录书写的存储说明符及链接。",
         "var_static_extern_conflict_adv 针对 static/extern 与链接冲突。本例单独核对同一实体的线程存储说明符一致性。"),
    23: ("restrict on a Non-object Pointer Type", "类型构造与限定",
         "保持 restrict 限定在指针层，将被指类型从对象改为函数。非指针模式另证。",
         "TypedefDecl Fn → 函数类型；ParmDecl 的 restrict 指针层 → pointee 类型。",
         "第一点 const 保留写入改变的是可修改性。本项直接检查 restrict 限定的类型种类；旧 MR55/56 分属同一规则族。"),
    24: ("Disallowed _Atomic Type Operand", "类型构造与限定",
         "保留 _Atomic(type-name) 语法，把普通类型名替换为已限定类型名。",
         "VarDecl value 的原子类型说明符及 type-name 的 const 层；读取真实类型而非对象初始化。",
         "未找到专门的第一点原子说明符对应算子。旧 MR52–54 的不同操作数是同一约束族的不同模式。"),
}

# Each candidate provides one specific edit, proposed category, search keywords and anchor role.
# P0 uses the script fixture unless a closer single-constraint neighbour is supplied.
DESIGNS = {
    9: ("add(1, 2)", "add(1)", "原型实参过少", "too few arguments；expected / have",
        "调用的函数名 add 或实参列表左括号；未冻结列", None),
    10: ("return a;", "return b;", "UNKNOWN：未建立强制诊断类别", "可观察候选：return type；incompatible types",
         "待验证：return 关键字或 b；无规范强制坐标",
         "struct A { int n; };\nstruct B { int n; };\nstruct A f(void) {\n    struct A a = {1}; struct B b = {2};\n    return a;\n}\n"),
    11: ("extern int samples[3];\nextern int samples[3];",
         "extern int samples[3];\nextern int samples[4];", "同一数组实体重声明类型冲突",
         "conflicting types；different array bound", "第二份声明 samples 或 [4]；首声明仅作关联位置", None),
    12: ("unsigned int plain;", "unsigned int plain : 1;", "位域不可取地址",
         "address of bit-field；cannot take address", "& 或 MemberRefExpr 的 plain；字段声明可作关联位置", None),
    13: ("int a[n]; goto done;", "goto done; int a[n];", "goto 跳入变动修改类型作用域",
         "jump into scope；variably modified；VLA", "goto done 的 goto 或标签引用；声明和标签作为关联位置", None),
    14: ("case 2: return 2;", "case 1: return 2;", "同一 switch 的 case 值重复",
         "duplicate case value；previously used", "第一个 switch 中第二处 case 1；首个同值标签作附注", None),
    15: ("enum { choice = 1 };", "static int choice = 1;", "case 值不是整数常量表达式",
         "case label；not an integer constant expression", "case 关键字或 choice", None),
    16: ("struct R { int x; };\nstruct R entries[2];",
         "struct R;\nstruct R entries[2];\nstruct R { int x; };", "数组元素类型不完整",
         "array type；incomplete element type", "entries 的声明符或 struct R 类型名", None),
    17: ("enum { start = 2 };", "static int start = 2;", "静态初始化式不符合常量要求",
         "initializer element is not constant；compile-time constant", "number 的初始化表达式 start", None),
    18: ("width = 3", "width = 0", "常量数组界非正",
         "zero-size array；zero-length array；array bound", "values[width] 的声明或 width；枚举定义作关联位置", None),
    19: ("int: 2, short: 3", "int: 2, signed int: 3", "泛型关联项类型相容且重复",
         "compatible types；generic association；duplicate", "第二个关联 type-name（signed int）；首项为关联位置",
         "int f(void) {\n    return _Generic(1L, int: 2, short: 3, default: 4);\n}\n"),
    20: ("struct R { int x; };\nvoid f(void) { (void)&(struct R){0}; }",
         "struct R;\nvoid f(void) { (void)&(struct R){0}; }\nstruct R { int x; };", "复合字面量类型不完整",
         "compound literal；incomplete type", "复合字面量 (struct R) 的类型名；前向声明为关联位置",
         "struct R { int x; };\nvoid f(void) { (void)&(struct R){0}; }\n"),
    21: ("int a[1] = {3};", "int a[n] = {3};", "变长数组不可初始化",
         "variable-sized object；variable length array；initialized", "a 的声明或初始化列表；v 的声明不是目标", None),
    22: ("extern _Thread_local int counter;", "extern int counter;", "线程存储说明符在同一对象的声明间不一致",
         "thread-local declaration；follows non-thread-local", "后续 _Thread_local 声明或前一声明；待新合同冻结", None),
    23: ("int * restrict p", "Fn * restrict p", "restrict 限定非对象指针",
         "invalid use of restrict；restrict requires a pointer to object type", "restrict 关键字或 Fn 指针层",
         "typedef int Fn(void);\nint f(int * restrict p) { return p != 0; }\n"),
    24: ("_Atomic(int)", "_Atomic(const int)", "原子类型说明符的操作数带限定符",
         "_Atomic；qualified type；cannot be applied", "_Atomic 或操作数 const int",
         "static _Atomic(int) value;\nint f(void) { return 0; }\n"),
}

IMPLEMENTED_EVIDENCE = {
    1: "另有 71 个工程种子上的 225 个局部合格声明、515 个末级用点及 24 个历史动作。",
    2: "V2 原生专题检查未找到满足独占指针、同块及直接返回前提的动作。",
    3: "V2 原生专题的 12 处候选有 3–5 个实参；当前单形参路径未取得原生实例。",
    4: "V2 原生专题的 11 处记录赋值超出当前孤立双对象形状。",
    5: "冻结目标 unsigned int 宽度为 32；V2 原生专题检查 16 个字段，当前隔离声明形状通过数为 0。",
    6: "双方实际主坐标均为 2:42（完整操作数左括号）。冻结严格位置判分保留；影子位置政策未替换它。",
    7: "另有 3 个绑定原种子声明的真实动作、6 条编译观察全部自动匹配，独立人审仍为空。",
    8: "另有绑定原对象的合法泛型 AST 探针；当前编辑入口只支持字面量控制 cast。GCC 冻结内容 UNKNOWN 保留。",
}

IMPLEMENTED_CATEGORIES = ("末级下标操作数非法", "解引用缺少指针操作数", "记录实参类型不相容",
                          "聚合赋值左值不可修改", "位域宽度越过目标上限", "sizeof 的操作数指定位域",
                          "静态断言操作数不是 ICE", "泛型选择无兼容关联")

ORACLE_NOTES = {
    1: "P0 的 a[0] 是 int[2]，可转换为指针后再次下标；P1 的 a[0] 是 int，最后一级两侧都不是指针。",
    2: "p 的真实声明由 int * 变成 int，唯一保留的 *p 因操作数不是指针而违反一元解引用约束。",
    3: "f 的形参 Param 展开为 struct A，keep 为另一标签的 struct B。记录布局相同也不能证明可赋值。",
    4: "a 的类型 R 按值含有 I，I 含 const 成员 x。依递归可修改左值规则，a=b 的左侧不再可修改。",
    5: "在冻结目标中，32 是允许的正宽度上限，33 是超限的正整数常量；字段类型、具名状态与两处实际锚点可独立记录。",
    6: "m:1 仍是合法的具名 unsigned int 位域，固定初始化值 0 可表示。保持 r.m 绑定原字段以后，sizeof 的直接操作数指定位域。",
    7: "非零的枚举项 1 可用于 ICE。普通静态对象虽然也初始化成 1，其读取不属于 C11 ICE 允许的操作数。",
    8: "(int)0 与唯一 int 关联兼容；改成 (long)0 后不相容，而且没有 default。",
    9: "直接调用绑定二形参原型。P0 提供 2 个实参；P1 提供 1 个，保留的首个 int 实参类型仍符合形参。",
    10: "a 为返回类型 struct A，b 属不同标签 struct B。§6.8.6.4p3 描述按赋值转换，不单独建立此例的强制诊断结论；Oracle 为 UNKNOWN。",
    11: "两份 extern 声明同一作用域及同一实体，元素类型均为 int，完整数组的常量界 3 和 4 不同，故类型不兼容。",
    12: "FieldDecl plain 改成合法的一位位域；原 &p->plain 的字段身份保持，一元 & 的位域排除规则适用。",
    13: "VLA a 的作用域从其声明起算。P1 的 goto 位于该作用域外，标签位于其中；问题由作用域边推出，不依赖实际跳转执行。",
    14: "控制类型为 int，同一 switch 中两处 case 变成 int 值 1。另一 switch 的值 1 不参与冲突。",
    15: "choice 在 P0 是整数枚举常量；P1 是同名普通对象，直接引用失去 ICE，不能作为 case 常量。",
    16: "entries 的元素在其声明点只看到 struct R 的前向声明。后续完成同一标签，不能追溯修复该声明点的不完整性。",
    17: "start 的对象读取不是此处允许的算术常量表达式，且没有适用的地址常量形式。number 仍有静态存储期。",
    18: "数组界仍绑定枚举项 width 并且仍为整数常量表达式。值 0 明确违反 §6.7.6.2p1 的正值约束。",
    19: "int 与 signed int 是相容的同一标准类型。控制为 long 时仍使用 default，目标根因是表中出现两项相容类型。",
    20: "复合字面量的 type-name 在该处指向不完整记录；它既不是完整对象类型，也不是允许的未知界数组。",
    21: "n 来自参数，界不是 ICE，因此改后的 a 为 VLA。保留初始化列表与 §6.7.9p3 明确约束冲突。",
    22: "两份声明指同一对象，后一份仍含 _Thread_local。§6.7.1p3 要求该实体的每份声明都含该说明符。",
    23: "Fn * 指向函数而非对象或不完整类型，不能承载这个 restrict 限定层；int * 的合法对照保持同一参数位置。",
    24: "原来 type-name int 未限定；P1 的 const int 带限定，直接触发 §6.7.2.4p3 的类型名限制。",
}

EXTRA_DESIGN_EVIDENCE = {
    11: "另有同实体两份常量界的语义查询及抽象 3→4 对照。",
    14: "另有双 switch 标签归属与抽象同 switch 值冲突的规则证据。",
    22: "另有线程声明的真实身份和说明符查询，以及抽象不一致对照。",
}

ASSUMPTIONS = {
    5: "这是声明局部边界回归。32 只属于该冻结目标；从 sizeof 单独不能证明可用位宽。",
    9: "仅拟支持直接、非可变参数且原型在调用处可见的调用。无原型时的实参数不匹配不能套用 §6.5.2.2p2。",
    10: "§6.8.6.4p1 是 void/有值返回形态的显式约束；本例两边都有返回表达式且函数非 void。p3 是语义段，不能把不能按 §6.5.16.1p1 赋值或仅有 UB 的情形直接计作 §5.1.1.3 的缺失诊断。",
    18: "只对整数常量界下结论。运行期 VLA 值、数组下标越界及编译器零长数组扩展需单列。此机制与 V2-01 下标操作数和 V2-11 重声明分别评价。",
    19: "设计例使用 long 控制和 default，两个兼容关联都不会匹配控制类型，便于隔离关联表的类型重复约束。",
    20: "未知界数组可作允许的复合字面量类型，不能泛称不完整类型一律禁止；VLA 分支另证。此例以不完整记录为目标，初始化恢复可能产生附带信息。",
    21: "此样例的 n 来自运行期参数；先证明修改后的类型是 VLA，不能把所有非字面量界当作 VLA。",
}

ROLE_ZH = {"subscript_operator": "末级 [", "base_start": "基底起点", "unary_star": "一元 *",
           "argument": "实际参数", "callee": "被调函数", "assignment": "赋值符",
           "left": "左值", "field": "字段名", "width": "宽度", "sizeof": "sizeof",
           "operand": "操作数内部", "assertion": "断言起点", "assertion_operand": "断言操作数",
           "generic": "_Generic", "cast": "cast 起点", "type_name": "类型名"}


def read_json(path):
    return json.loads(Path(path).read_bytes())


def source_text(data):
    # Preserve all visible bytes and line breaks as used by the physical location contract.
    return data.decode("utf-8").removesuffix("\n")


def frozen_sources(number, key, oracle, receipts, automatic):
    p0_path = Path(oracle["action"]["source"])
    p1_path = Path(oracle["variant"])
    p0, p1 = p0_path.read_bytes(), p1_path.read_bytes()
    if (digest(p0), digest(p1)) != (oracle["action"]["source_sha256"], oracle["variant_sha256"]):
        raise ValueError(f"{key}: frozen source changed")
    if len(receipts) != 2 or len(automatic) != 2:
        raise ValueError(f"{key}: frozen diagnostic coverage changed")
    target, = oracle["view"]["targets"]
    category = target["category"]
    if category != LOCAL_RULES[key].category:
        raise ValueError(f"{key}: category disagrees with source rule")
    anchors = "、".join(f'{a["line"]}:{a["column"]}（{ROLE_ZH.get(a["role"], a["role"])}）'
                       for a in target["anchors"])
    observations = []
    messages = []
    for receipt in sorted(receipts, key=lambda row: row["compiler"]):
        name = receipt["compiler"]
        primary = [d for d in receipt["observation"]["diagnostics"]
                   if d["severity"] in {"error", "fatal error"}]
        diagnostic, = primary
        messages.append(f'{name}：{diagnostic["raw_message"]}')
        observations.append(f'{name} {diagnostic["line"]}:{diagnostic["column"]} {automatic[name]}')
    location = "冻结 P1 精确锚点：" + anchors
    if number == 6:
        location += "\n实际双方 2:42 不在冻结锚点中。"
    evidence = f'P0：{p0_path.relative_to(PROJECT)}\nP1：{p1_path.relative_to(PROJECT)}\n'
    evidence += "已存负例：" + "；".join(observations) + "\n" + IMPLEMENTED_EVIDENCE[number]
    replay, mapping = apply_edits(p0, oracle["edits"])
    if replay != p1 or mapping != oracle["mapping"]:
        raise ValueError(f"{key}: frozen P1 or source map no longer reproduced by edits")
    changes = [f'{e["before"]} → {e["after"]}' if e["after"] else f'删去 {e["before"]}'
               for e in oracle["edits"]]
    operation = "；".join(changes) + "。"
    if number == 1:
        operation += " 删除两组内层初始化括号，按原顺序保留四个标量；下标不变。"
    return (source_text(p0), source_text(p1), operation, f"{IMPLEMENTED_CATEGORIES[number - 1]}\n{category}",
            "\n".join(messages), location, evidence)


def design_sources(number, module):
    old, new, category, keywords, anchor, control = DESIGNS[number]
    p0 = module.LEGAL_SOURCE if control is None else control
    if p0.count(old) != 1:
        raise ValueError(f"V2-{number:02}: design edit not unique")
    prefix = "/* 设计示例：未生成、未编译 */"
    if number == 10:
        prefix = "/* 探索性反例：强制诊断义务未证；未编译 */"
    operation = f'{old} → {new}。'
    role_text = "；".join(f"{kind} × {count}" for kind, count in module.EXPECTED_ROLES)
    evidence = f'独立脚本的合法 AST 回归：{role_text}。'
    if control is not None:
        evidence += " 本表 P0 是便于隔离问题的设计邻接例，与脚本固定合法回归不同。"
    evidence += EXTRA_DESIGN_EVIDENCE.get(number, "")
    p1 = p0.replace(old, new, 1)
    return (source_text(p0.encode()), prefix + "\n" + p1.rstrip("\n"), operation, category,
            "拟校准关键词：" + keywords, "设计锚点：" + anchor, evidence)


def build():
    module_root = PROJECT / "src/edgm_second/mr_v2"
    plans = {row["oracle"]["action"]["rule_id"]: row["oracle"]
             for row in read_json(EVIDENCE / "frozen_plan.json")["cases"]}
    observations = defaultdict(list)
    for row in read_json(EVIDENCE / "observations.json"):
        if row["role"] == "variant":
            observations[row["mr"]].append(row)
    statuses = defaultdict(dict)
    for row in read_json(PROJECT / "evidence/mr_v2_correction/automatic_results.json")["archived_fixtures"]:
        if row["role"] == "variant":
            statuses[row["mr"]][row["compiler"]] = row["status"]

    book = Workbook()
    sheet = book.active
    sheet.title = "MR V2 策略"
    sheet.append(FIELDS)
    for number, (english, family, description, nodes, difference) in NOTES.items():
        key = f"V2-{number:02}"
        spec = specification(key)
        path, = module_root.glob(f"v2_{number:02}_*.py")
        module = import_module(f"edgm_second.mr_v2.{path.stem}")
        if key in LOCAL_RULES:
            if module.RULE is not LOCAL_RULES[key]:
                raise ValueError(f"{key}: workbook rule identity changed")
            result = frozen_sources(number, key, plans[key], observations[key], statuses[key])
            state = "已实现（受限）\n已冻结 P0/P1 及真实回执"
        else:
            result = design_sources(number, module)
            state = "仅规范＋合法 AST\n无变换实现"
            if number == 10:
                state = "仅规范＋合法 AST\n强制诊断义务待证"
        p0, p1, edit, category, keywords, location, evidence = result
        oracle = ORACLE_NOTES[number]
        if key not in LOCAL_RULES:
            oracle = "设计推导：" + oracle
        standard = f'N1570 {spec["n1570"]}\n§5.1.1.3p1：最低诊断义务，不指定 error 或坐标。'
        if number == 10:
            standard = "N1570 §6.8.6.4p1（显式返回形态约束）；p3（转换语义）；§6.5.16.1p1；§5.1.1.3p1。"
        limit = "拒绝或超出当前范围：" + spec["refusal"] + "。\n重叠边界：" + spec["overlap"] + "。"
        if number in ASSUMPTIONS:
            limit = ASSUMPTIONS[number] + "\n" + limit
        sheet.append((key, spec["name"], english, family, description, p0, p1, edit, nodes, standard,
                      category, keywords, location, oracle, difference, path.name, state, evidence, limit))
        sheet.cell(sheet.max_row, 16).hyperlink = ("../src/edgm_second/mr_v2/" + path.name)
    if sheet.max_row != 25:
        raise ValueError("Expected exactly 24 strategy rows")
    style(sheet)
    return book


def style(sheet):
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 85
    sheet.print_title_rows = "1:1"
    for index, width in enumerate(WIDTHS, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row in sheet:
        for cell in row:
            cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if cell.row == 1:
                cell.fill = PatternFill("solid", fgColor="24394D")
                cell.font = Font(bold=True, color="FFFFFF")
            elif cell.column in {6, 7}:
                cell.font = Font(name="Consolas", size=11)
                cell.fill = PatternFill("solid", fgColor="E8F3EB" if cell.column == 6 else "FFF3DE")
            elif cell.column == 17:
                cell.fill = PatternFill("solid", fgColor="DDEBF7" if cell.row <= 9 else "FFF0CF")
            elif cell.row % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EDF3F7")
        lines = max(sum(max(1, ceil(sum(2 if east_asian_width(c) in {"W", "F"} else 1
                                       for c in line) / (width - 4)))
                        for line in cell.value.splitlines()) for cell, width in zip(row, WIDTHS, strict=True))
        sheet.row_dimensions[row[0].row].height = 31 if row[0].row == 1 else max(88, 16 * lines + 12)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    book = build()
    with args.output.open("xb") as workbook:
        book.save(workbook)
