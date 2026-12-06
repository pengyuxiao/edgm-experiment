# 阶段 9A-2 · C11 数组类型规则与实现审查

审查基准为 `9e930e99b0b029de90ea34d2eef66133f7ff8967`。本文核对公共数组分析模块和工作区中的遗留 MR05 V2。MR05 的下标约束与遗留增强路径的实参兼容约束有不同的语言依据。公共模块能够记录合法翻译单元的多层类型和直接绑定事实，变换后通用类型推导、兼容性判定及运行期影响闭合仍超出其范围。

标准以 WG14 N1570 为准。以下 C 片段均为独立的合法示例，用于解释规则。本阶段没有把它们写成测试程序或调用编译器。 [WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) · [N1570 可检索文本](https://www.sigbus.info/n1570) · [语义规范修订](C11_MR_SEMANTIC_REVISION.md) · [修订工作簿](../蜕变策略_语义规范修订版.xlsx)

## C11 类型规则

### 数组与指针

§6.2.5p20 分别定义数组和指针派生。数组对象包含连续分配的一组元素，指针值引用实体，宣告数组不会在该对象内声明一个指针。§6.7.6.1 和 §6.7.6.2 分别规定指针与数组声明。数组对象的尺寸和元素数量由其数组类型决定，指针对象的尺寸由其指针类型决定。以下断言只比较数组与元素，避免假定指针与数组尺寸必然不同。

```c
static int a[4];
static int *p = a;
_Static_assert(sizeof a == 4 * sizeof a[0], "four elements");
```

### 多维数组是递归的数组派生

§6.2.5p20、§6.7.6.2p1、p4 和 §6.5.2.1p3。对于 `int m[2][3]`，外层的两个元素分别为 `int[3]`，每个内层数组再包含三个 `int`。连续下标体现逐层选择，最后一维变化最快。

```c
typedef int Row[3];
static Row m[2];
_Static_assert(sizeof m[0] == sizeof(Row), "one row");
```

### 指针数组与指向数组的指针

§6.7.6p1、§6.7.6.1、§6.7.6.2。括号决定派生顺序。 `int *a[3]` 的元素是指针，`int (*p)[3]` 的被指类型是整个三元素数组。对后者使用 `p + 1`，步长按被指数组计算，指针运算仍受 §6.5.6p8 的对象边界约束。

```c
static int m[2][3];
static int *slots[3] = { &m[0][0], &m[0][1], &m[1][0] };
static int (*rows)[3] = m;
```

### 数组到指针转换及例外

§6.3.2.1p3。表达式具有“元素为 T 的数组”类型时，通常转换为指向首元素的 `T *`，结果不是左值。条文列出 `sizeof`、`_Alignof`、一元 `&` 和用来初始化数组的字符串字面量等例外。C11 的 `_Alignof` 语法只接受括号内的类型名（§6.5.3p1、§6.5.3.4）。一元 `&` 作用于数组对象时生成指向整个数组的指针（§6.5.3.2p3）。对具有 `register` 存储类别的数组执行本段的转换涉及未定义行为；另须遵守一元 `&` 本身的操作数约束。

```c
static char text[] = "hi";
static char *first = text;
static char (*whole)[3] = &text;
_Static_assert(sizeof text == 3, "includes the terminating null");
_Static_assert(_Alignof(char[3]) == _Alignof(char), "array element alignment");
```

### 多级下标的类型推导

§6.5.2.1p1–p3 与 §6.3.2.1p3。每一级 `E1[E2]` 要求一个操作数是指向完整对象类型的指针，另一个是整数。表达式等价于 `*((E1)+(E2))`。对 `int m[2][3]`，第一次取下标时 `m` 转为 `int (*)[3]`，结果是 `int[3]` 左值；该结果用于第二级时转为 `int *`，最终得到 `int` 左值。指向不完整数组的指针可声明，拿它作下标基时仍须单独核查完整对象约束。运行期越界、静态类型是否合法及各级是否求值是不同事实。

```c
int element(void) {
    int m[2][3] = {{1, 2, 3}, {4, 5, 6}};
    m[1][2] = 7;
    return 1[m][2];
}
```

### 数组形参调整

§6.7.6.3p7、p15。在参数声明位置，数组形参调整为指向其元素的指针。最外层方括号中的限定符作用于调整后的指针对象。兼容性比较使用调整后的参数类型，并在该比较中去掉形参类型的顶层限定。最外层的 `static` 还产生针对每次调用的最小可访问元素数要求；该要求与函数类型兼容判断分别分析。该声明调整与调用侧数组表达式的隐式转换是两个步骤。

```c
static int first(int a[static restrict 2][3]) {
    return a[0][0];
}
int caller(void) {
    int m[2][3] = {{1}};
    return first(m);
}
```

### 外层与内层数组界

§6.7.6.3p7、p15、§6.7.6.2p6、§6.7.6.1p2 和 §6.2.7。普通最外数组界在参数调整时消失。下面三条声明具有相容的形参类型，均为 `int (*)[3]`。若改内界，则仍需比较被指数组类型。两个已知 ICE 界值都存在且不等时，数组类型不兼容。未知界和 VLA 适用复合类型及界表达式的进一步规则，不能把两个运行期界或未知界直接按整数比较。对有原型的调用还要独立检查相应实参能否赋给调整后的形参（§6.5.2.2p2、§6.5.16.1p1）。

```c
void consume(int a[2][3]);
void consume(int a[9][3]);
void consume(int (*a)[3]);
```

### 数组元素与指针各层限定

§6.7.3p9、p10 与 §6.7.6.1p1、p2。C11 中通过 typedef 限定数组类型时，限定作用于元素。元素为指针时，限定的是该指针对象。通过指针声明器施加的限定属于相应指针层，而基类型说明符上的限定可作用于被指对象。不要把多级指针的限定变化理解为可任意递归应用的赋值转换。

```c
typedef int *IntPtr;
typedef IntPtr Slots[2];
static int value;
static const Slots fixed = { &value, &value }; /* 元素是 int *const */
static const int *point_to_const = &value;     /* pointee 是 const int */
static int *const outer_const = &value;        /* 指针本身是 const */
```

### 常量数组、不完整数组与 VLA

§6.7.6.2p1、p2、p4–p6 与 §6.2.5p22。正的整数常量表达式界和已知常量大小的元素组成非 VLA。缺省界通常形成不完整数组类型，可由后续合适的定义或初始化补全。非 ICE 界按 VLA 规则处理；界实际求值时应为正。函数原型作用域涉及 `[*]` 和非 ICE 界的特殊处理；`[*]` 表示未指定大小的 VLA，条文明定这是一种完整类型。语言对 VM 的作用域、链接和 VLA 对象存储期另有限制。示例中的 VLA 以实现支持这项 C11 条件特性为前提。

```c
extern int complete_later[];
int complete_later[3];
static int fixed_count[1 + 2];

int scratch(void) {
    int n = 3;              /* n 不是整数常量表达式 */
    int local[n];
    local[0] = 9;
    return local[0];
}
```

## 公共和遗留 AST 实现对照

| 审查项 | 公共分析模块 | 遗留 V2 AST 模块与结论 |
| --- | --- | --- |
| 派生链与表示 | `type_fact:20` 递归经过每一层数组与指针，用 `ARRAY_ELEMENT_TYPE`、`POINTER_POINTEE_TYPE` 表示顺序，`rank` 只计开头连续数组层。保留数组 kind，只有常量数组填数值界。 | `type_tree:24` 可递归编码数组和指针，但 `contains_array:48` 在筛查时至多穿过一层指针，漏掉多重指针后的数组。 `shape:39` 只取外层数组界和尾类型。两者都以给定 AST 类型为输入，未建立跨完整语法的通用类型求解器。 [公共类型事实](../src/edgm_second/native_array_analysis.py#L20) · [遗留类型树](../src/edgm_second/mr05_v2_ast.py#L24) |
| canonical 与书写形态 | `type_fact:56` 分开保存 libclang 的 `typ.spelling` 和 canonical 拼写；`run:308` 另记 typedef 引用。拼写仍是 AST 提供的表示，精确原文及宏展开需从对应源码范围核对。 | `type_tree:25` 先 canonical 化，`inventory:182` 另存声明类型拼写。树本身无法描述完整 typedef 展开、中间书写界或宏来源。 [公共绑定边](../src/edgm_second/native_array_analysis.py#L308) · [遗留清点记录](../src/edgm_second/mr05_v2_ast.py#L171) |
| 声明身份、引用和遮蔽（§6.2.1–§6.2.3） | `binding:112` 区分实际声明与 canonical 声明游标、文件偏移和作用域；`CursorIndex.get:44` 在哈希桶内比较真实游标。`run:278` 用 canonical 游标建主文件重声明边。作用域 ID 和节点 ID 只在此图有效。 | `identity:16` 使用 USR 或 kind 加偏移，`ArrayGraph.__init__:76` 从 AST 的 `referenced` 建引用索引，因此正常同名遮蔽由不同声明绑定。父子表直接用哈希索引，无哈希冲突二次比较，回退键也缺少额外身份信息。历史测试分别覆盖同名对象。 [公共身份](../src/edgm_second/native_array_analysis.py#L112) · [游标索引](../src/edgm_second/semantic_profile.py#L38) · [遗留身份](../src/edgm_second/mr05_v2_ast.py#L16) · [遗留遮蔽测试](../tests/test_mr05_v2.py#L40) |
| 数组转换和下标（§6.3.2.1p3、§6.5.2.1） | `base_operands:127` 识别整数和基操作数，`origin:136` 回溯下标，`run:320` 记录每级 AST 实际前后类型。 `run:339` 只在单子节点隐式包装从数组到匹配元素指针时记转换。它记录 P0 事实，未独立证明任意 P1 操作数完整性或枚举所有 C11 例外。 | `subscript:109` 同时处理两种操作数顺序，找精确括号 token。`use:122` 记录结果和最终上下文，`converted_type` 是链末包装后的类型；以链存在推定 `array_decay`，不能作为每一级转换的独立证据。 [公共下标与转换](../src/edgm_second/native_array_analysis.py#L320) · [遗留下标与使用](../src/edgm_second/mr05_v2_ast.py#L109) |
| 限定符（§6.7.3p9、§6.7.6.1） | `type_fact:27` 分开保存 libclang 原始标志和 C11 生效层，数组层报告的限定沿元素传递，在指针层停止对被指类型的传递。已存单元测试覆盖限定 typedef 与多层指针的区分。 | `type_tree:26` 的数组节点只保留界和元素。若 libclang 将由 typedef 引入的元素限定报告在数组层，现有树直接丢掉该层，`shape:39` 取出的尾类型亦不能保证携带它。基于该树重建的声明及相等比较不能作为通用限定符证明。 [公共限定处理](../src/edgm_second/native_array_analysis.py#L20) · [公共限定测试](../tests/test_native_array_analysis.py) · [遗留类型树](../src/edgm_second/mr05_v2_ast.py#L24) |
| 形参调整与兼容性（§6.7.6.3p7、p15） | `run:284` 保存 ParmDecl 和 canonical FunctionProto 中的参数事实，并输出独立的参数对象层。`parameter_declarator:190` 只解析可追踪的外括号前缀，分开方括号限定符、`static` 与长度表达式。遇到宏或非直接书写时保留未知。调用边保存已解析形参或原型类型；没有实现任意两函数类型的兼容证明。 | `adjusted:217` 用移除最外层数组及顶层限定来近似**签名**调整，在支持的常量界形态中适用。它不能表示带外括号限定的参数对象。 `parameter_plan:212` 拒绝非纯数字书写，因此不应从实验通过推导已支持受限定、VLA 或 `static` 的形参。 `call_sites:188` 的树相等是受限准入检查。 [公共参数事实](../src/edgm_second/native_array_analysis.py#L284) · [遗留调整](../src/edgm_second/mr05_v2_ast.py#L217) · [遗留调用筛选](../src/edgm_second/mr05_v2.py#L171) |
| 语法使用与运行期影响 | `run:230` 声明 `MAIN_FILE_DIRECT_SYNTAX` 和 `NOT_COMPUTED`。`run:266`、`run:316` 记录外部、参数指向、宏与未知界限制，`pointer_destination:173` 识别直接初始化和赋值。头文件子树被共同入口过滤。 | `binding_uses:35` 针对已索引引用枚举完整下标链，拒绝宏、部分下标、直接取址或解引用等。这个拒绝边界支持已枚举的直接语法操作，缺少跨过程 points-to、指针逃逸、头文件外部使用及恢复传播证明。 [公共图合同](../src/edgm_second/native_array_analysis.py#L230) · [主文件过滤](../src/edgm_second/ast_extract.py#L16) · [V2 使用准入](../src/edgm_second/mr05_v2.py#L35) |

共同部分包括主文件遍历、canonical 派生遍历、包装层处理、声明引用、下标操作数和宏判断。差异包括入表范围、限定符表示、使用链衰变含义与形参调整的证据来源。复用宜从公共 `type_fact`、`binding`、`base_operands` 和 `origin` 开始，保留 V2 所需的物理 token 与编辑范围作为变换专用证据。 [公共遍历](../src/edgm_second/native_array_analysis.py#L72) · [遗留遍历](../src/edgm_second/mr05_v2_ast.py#L65)

源码身份还存在单独的证据边界。公共 `ArrayAnalysis.__init__:72` 从同一份主文件字节读取并解析，`validate_cached_source:419` 只验证 schema、路径和当前源码 SHA-256。它未核对编译标志、libclang 二进制或头文件传递依赖。遗留 `ArrayGraph.__init__:65` 先读字节再按路径解析；两次读取之间若文件变化，AST 与记录字节可能不一致。遗留 `execute:201` 的复用条件也没有完整绑定历史编译器回执和合法对照。 [公共快照及校验](../src/edgm_second/native_array_analysis.py#L419) · [遗留读取](../src/edgm_second/mr05_v2_ast.py#L65) · [遗留执行复用](../scripts/run_stage9a.py#L201)

## MR05 规范核对

工作簿将 MR05 的核心定义为**数组派生变化传播到下标约束**（§6.5.2.1p1），同时单独登记遗留增强 B 的形参与实参兼容性依据及类别。这一区分解释了为何两类历史动作可以同存于遗留档案，但不能视为同一种约束。 [工作簿 MR05 行](../蜕变策略_语义规范修订版.xlsx) · [遗留实验审计](STAGE9AR_EXISTING_ARRAY_IMPLEMENTATION_AUDIT.md)

| 状态 | 核对结论 |
| --- | --- |
| 正确实现的受限能力 | V1 配方在合法二维整数数组结构中保留两级下标，通过移除内层数组派生违反 §6.5.2.1p1。遗留 A 从真实声明及绑定的引用扫描，`subscript_plan:129` 合并最后两维而保留已有下标。对于已覆盖的整型叶及完整引用链，最后一级面对整数，规则依据成立。合法对照保留相容的下标基或仅扩大有效外界。 [V1 MR05 配方](../src/edgm_second/stage7_recipes.py#L44) · [遗留 A 计划](../src/edgm_second/mr05_v2.py#L129) |
| 与规则不一致的表示或命名 | 遗留 `type_tree` 未传播数组层限定，无法普遍兑现 §6.7.3p9。`type_tree` 相等也没有涵盖 §6.2.7 的复合类型和 §6.7.6.2 的边界条件。遗留 B 通过 `enhancement:256` 加入对原数组的消费，再在 `parameter_plan:201` 改内界。已知不同常量内界可使被指数组不兼容，违反的是 §6.5.2.2p2 与 §6.5.16.1p1 所涉实参约束。若按违反的约束对正式 MR 分类，应归入实参兼容性研究，保留原有 MR05 档案身份。 [遗留增强](../src/edgm_second/mr05_v2.py#L256) · [遗留 B 计划](../src/edgm_second/mr05_v2.py#L201) |
| 尚未实现 | 基于公共 AST 重算变换后的完整表达式类型树、通用的函数类型及复合类型兼容、VLA 界求值与跨声明关联、跨过程别名和运行期影响推导。遗留 `array_shape:28` 仅接收有限正界和整型尾，指针元素数组等结构没有获得 A/B 资格。 [遗留形状门槛](../src/edgm_second/mr05_v2.py#L28) |
| 超出现有证明范围 | 遗留 `build_oracle:288` 从 P0 及计划产生见证，构造路径不读取 P1 的诊断或 AST。A 的类型传播局限于固定合并假设与直接下标链，后继表达式仅记为条件性恢复区域。`check_control:321` 验证有限的声明类型关系，不能据此推出所有使用关系或运行期等价。 [见证构造](../src/edgm_second/mr05_v2.py#L288) · [对照检查](../src/edgm_second/mr05_v2.py#L321) |
| 已有实证边界 | 238 个遗留原生 A 和 33 个增强 B 的回执在当时合同下均正常。9A-1 的 100 条工程形参调整均为 `main` 的 `argv`，不提供多维形参传播的工程证明。§5.1.1.3p1 的标准义务按含语法或约束违反的翻译单元计，error/fatal 类别、精确锚点和逐目标匹配是项目实验合同。 [9A-1 记录](STAGE9A1_NATIVE_ARRAY_SEMANTIC_ANALYSIS.md) · [9A-R 记录](STAGE9AR_EXISTING_ARRAY_IMPLEMENTATION_AUDIT.md) · [WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) |

## 后续模块完善建议

1. 以公共 AST 图为类型与绑定的事实层。变换模块独立维护编辑与精确位置映射。路径上的数组界类别、每层限定和指针所指类型应统一落到命名字段，并为 unknown、unsupported、known-invalid 提供不同状态。
2. 以逐级操作数类型重算核验下标。说明每步转换、操作数方向、被指对象完整性以及结果左值类型。若要分析实参，先分别记录书写形参、调整后的对象及签名类型，再核对内界与转换关系。记录同一根因的多处传播，按根因汇总。
3. 把证据范围作为准入条件。对宏、外部定义、未知 VLA 关系和逃逸保留拒绝依据。在完整解析环境不能绑定时，避免复用旧 AST 或历史回执，单独校验主文件哈希、编译器身份、参数、库及依赖头文件。

本阶段只新增此报告。上一请求被替换前已产生的未跟踪实现、静态清点及 32 组 P0／合法对照准备产物保留在工作区，未启动该批 P1 编译。本次提交不包含这些产物，也不覆盖历史证据。
