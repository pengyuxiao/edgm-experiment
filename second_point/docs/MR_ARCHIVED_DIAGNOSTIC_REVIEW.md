# 114 条既有诊断异常集中复核

**本轮确认 0 个编译器诊断缺陷。** 逐条核对了 114 次诊断观测，共 57 对完整源码、27 组语义场景。现有证据支持区分项目位置合同差异、诊断内容归因缺口、诊断呈现问题和无法核定的标准义务。原 [盲审工作簿](../evidence/mr_independent_diagnostic_review/MR_DIAGNOSTIC_BLIND_REVIEW.xlsx)的人工字段均为空，本报告为技术审查意见。

## 分母与证据定位

原 108 次观测来自 27 组语义夹具，各有独立和追加两种载体，并用 GCC 15.1.0、Clang 22.1.0 各观测一次。另 6 次是其中三组在其他种子载体上的再观测。按 MR 与剥离已核证共同前缀后的 P0/P1 片段哈希归组，24 组各 4 次，3 组各 6 次。载体与编译器观测之间的统计独立性未经证明。

- A 指 [原 108 条回执和事前合同](../evidence/mr_fixed_corpus_acceptance.json.gz)。A/数字定位到数组 /receipts/数字；完整 P0/P1、计划与期望见 /frozen/cases/对应 case。
- B 指 [后续 6 条集成观测与内容分类](../evidence/mr_corpus_delivery.json.gz)。B/数字定位到 /integrated/receipts/数字；计划见 /integrated/frozen/cases。同一文件的 /archived_receipt_classification/rows 保存原 108 条的新旧结果。
- S 编号来自[原盲审交叉索引](../evidence/mr_independent_diagnostic_review/scoring_mapping.json)。逐条核验了交叉索引、源码哈希、冻结 Oracle 摘要、编辑前后字节、编译器身份字段、完整命令以及原始诊断行列到物理偏移的对应关系。114 条 P0 准入均归档为成功。

C11 §5.1.1.3p1 针对含语法或约束违反的翻译单元规定最低一条诊断。项目独立记录 error/fatal、类别、精确位置及内容。编译返回码、跨编译器一致和位置差异均需以具体违规事实解释。[WG14 N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)

## 互斥技术主分类

| 主分类 | 观测数 | 审查含义 |
| --- | ---: | --- |
| 项目合同内相符 | 87 | 支持类别、精确位置及可核实的已表达事实。内容相符不自动涵盖省略字段。 |
| 项目 Oracle 归因合同差异 | 9 | 确认为不同精确归因点。V2-16、V2-20、V2-21、V2-23 的坐标可返回原源码上的具体语法对象。 |
| 内容解析／归因缺口 | 6 | V2-13、V2-15、V2-20 Clang 各两条。原文、附注与源码提供了可供技术确认的事实，冻结读取器仍弃权。 |
| 诊断呈现问题 | 4 | V2-23 GCC 两次回执均有重复主错误，另有 V3-01 GCC 两次函数入口定位。呈现问题可复核，当前不确认为缺陷。 |
| 证据不足 | 8 | V2-10 标准义务未证与 V2-18 受抑制捕获各 4 条。 |

主分类互斥，问题可跨轴重叠。9 条项目位置差异中有两条 V2-20 GCC 同时有内容归因缺口。另有 4 条 GCC 精确坐标在冻结见证范围外，位置仍为 UNKNOWN。物理行列换算故障数为 0。当前自动内容 UNKNOWN 共 12 条，10 条可用完整消息、附注与源码解释或闭合；余下两条 V2-23 GCC 消息未说明被指函数类型。技术意见未写回原自动判定或人工工作簿。

### 原自动结果分轴保留

- **类别**　MATCH 106、NOT_OBSERVED 4、UNKNOWN 4。
- **精确位置**　MATCH 93、NOT_OBSERVED 4、POSITION_CONTRACT_DIFFERENCE 9、UNKNOWN 8。
- **内容**　CORRECT 94、NOT_APPLICABLE 4、NOT_MODELED 4、UNKNOWN 12。
- **最低诊断**　MINIMUM_DIAGNOSTIC_OBSERVED 106、UNKNOWN 8。
旧读取器的 20 条内容弃权已由上一轮的等价拼写和明示措辞识别处理，未增加编译。当前内容 CORRECT 中有 19 条主消息仍省略了已建模字段。实际 GCC 有 57 行主 error/fatal、Clang 有 55 行。重复主错误仍是同一次观测。

## 逐条复核

下表的状态顺序为类别／位置／内容／ISO 最低诊断观测。M 为 MATCH，D 为 MISMATCH，Δ 为位置合同差异，C 为 CORRECT，I 为 INCORRECT，U 为 UNKNOWN，NM 为未建模，NA 为不适用，∅ 为未观测到 error/fatal。原文列保留所有诊断头与附注的行列、级别和措辞；完整路径、源码行及 caret 见原回执。人工问题与本轮技术意见请在原工作簿独立标注结束后对读。

### V2-01 · N1570 §6.5.2.1p1

P0 的二维下标两级合法；P1 的 a 已展平，a[0] 是 int，再取 [1] 时基表达式既非数组也非指针。

人工复核问题　核对诊断所说的非指针基表达式是否为外层下标的 a[0]。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S012 · A/1 | clang 22.1.0／追加 | `126:44 error: subscripted value is not an array, pointer, or vector` | 126:44 / 126:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S024 · A/2 | gcc 15.1.0／独立 | `1:44 error: subscripted value is neither array nor pointer nor vector` | 1:44 / 1:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S039 · A/0 | gcc 15.1.0／追加 | `126:44 error: subscripted value is neither array nor pointer nor vector` | 126:44 / 126:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S100 · A/3 | clang 22.1.0／独立 | `1:44 error: subscripted value is not an array, pointer, or vector` | 1:44 / 1:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-02 · N1570 §6.5.3.2p2

P0 的 p 为指针且引用 x；P1 把 p 改为 int，原来的 *p 缺少指针操作数。

人工复核问题　核对两端主诊断明示的 int 与 p 的声明类型是否一致。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S041 · A/5 | clang 22.1.0／追加 | `126:38 error: indirection requires pointer operand ('int' invalid)` | 126:38 / 126:39 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S072 · A/6 | gcc 15.1.0／独立 | `1:38 error: invalid type argument of unary '*' (have 'int')` | 1:38 / 1:39 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S103 · A/7 | clang 22.1.0／独立 | `1:38 error: indirection requires pointer operand ('int' invalid)` | 1:38 / 1:39 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S110 · A/4 | gcc 15.1.0／追加 | `126:38 error: invalid type argument of unary '*' (have 'int')` | 126:38 / 126:39 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-03 · N1570 §6.5.2.2p2;6.5.16.1p1

P0 调用的第一个实参 a 属于 struct A；P1 改为 struct B 的 keep，参数 Param 仍是 struct A 的 typedef，同形字段不使两个标签兼容。

人工复核问题　分别核对主诊断和附注中实参、形参类型及其位置。某条主消息省略的字段不计作已核实。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S089 · A/8 | gcc 15.1.0／追加 | `127:92 error: incompatible type for argument 1 of 'f'`<br>`127:20 note: expected 'Param' {aka 'struct A'} but argument is of type 'struct B'` | 127:92 / 127:90 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 actual_type、formal_type。 |
| S106 · A/10 | gcc 15.1.0／独立 | `2:92 error: incompatible type for argument 1 of 'f'`<br>`2:20 note: expected 'Param' {aka 'struct A'} but argument is of type 'struct B'` | 2:92 / 2:90 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 actual_type、formal_type。 |
| S111 · A/9 | clang 22.1.0／追加 | `127:92 error: passing 'struct B' to parameter of incompatible type 'Param' (aka 'struct A')`<br>`127:20 note: passing argument to parameter 'p' here` | 127:92 / 127:90 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 callee_name、parameter_index。 |
| S114 · A/11 | clang 22.1.0／独立 | `2:92 error: passing 'struct B' to parameter of incompatible type 'Param' (aka 'struct A')`<br>`2:20 note: passing argument to parameter 'p' here` | 2:92 / 2:90 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 callee_name、parameter_index。 |

### V2-04 · N1570 §6.3.2.1p1;6.5.16p2

P1 在内层记录的 x 上加 const，含该嵌套成员的 a 不再是可修改左值；定义时初始化与随后的 a=b 是不同语言行为。

人工复核问题　检查主诊断指向 a=b 的赋值点，并区分主消息是否明示常量成员 x。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S017 · A/12 | gcc 15.1.0／追加 | `127:41 error: assignment of read-only variable 'a'` | 127:41 / 127:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 const_member_name。 |
| S087 · A/13 | clang 22.1.0／追加 | `127:41 error: cannot assign to variable 'a' with nested const-qualified data member 'x'`<br>`126:21 note: nested data member 'x' declared const here` | 127:41 / 127:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S098 · A/14 | gcc 15.1.0／独立 | `2:41 error: assignment of read-only variable 'a'` | 2:41 / 2:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 const_member_name。 |
| S099 · A/15 | clang 22.1.0／独立 | `2:41 error: cannot assign to variable 'a' with nested const-qualified data member 'x'`<br>`1:21 note: nested data member 'x' declared const here` | 2:41 / 2:40 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-05 · N1570 §6.7.2.1p4

正控位域宽为 32，变体为 33。冻结目标模型给 unsigned int 32 位，变体超出所声明类型的宽度上限。

人工复核问题　区分实际明示了 33 和 32 的回执与只说明超出类型宽度的回执。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S005 · A/17 | clang 22.1.0／追加 | `126:24 error: width of bit-field 'field' (33 bits) exceeds the width of its type (32 bits)` | 126:24 / 126:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S021 · A/19 | clang 22.1.0／独立 | `1:24 error: width of bit-field 'field' (33 bits) exceeds the width of its type (32 bits)` | 1:24 / 1:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S028 · A/18 | gcc 15.1.0／独立 | `1:24 error: width of 'field' exceeds its type` | 1:24 / 1:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 base_width、bitfield_width。 |
| S058 · A/16 | gcc 15.1.0／追加 | `126:24 error: width of 'field' exceeds its type` | 126:24 / 126:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 base_width、bitfield_width。 |

### V2-06 · N1570 §6.5.3.4p1

P0 的 m 是普通结构成员，P1 改为位域；原 sizeof(r.m) 的操作数指定该位域。

人工复核问题　判断诊断是否确实针对 sizeof 的成员操作数。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S037 · A/20 | gcc 15.1.0／追加 | `127:42 error: 'sizeof' applied to a bit-field` | 127:36 / 127:42 / 127:43 / 127:45 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S067 · A/22 | gcc 15.1.0／独立 | `2:42 error: 'sizeof' applied to a bit-field` | 2:36 / 2:42 / 2:43 / 2:45 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S090 · A/23 | clang 22.1.0／独立 | `2:42 error: invalid application of 'sizeof' to bit-field` | 2:36 / 2:42 / 2:43 / 2:45 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S108 · A/21 | clang 22.1.0／追加 | `127:42 error: invalid application of 'sizeof' to bit-field` | 127:36 / 127:42 / 127:43 / 127:45 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-07 · N1570 §6.6p6;6.7.10p2

P0 断言使用枚举常量；P1 的 value 是具有初始值的普通静态 int 对象，其对象读取不构成整数常量表达式。

人工复核问题　核对所报非常量是否为断言的对象读取；不要把值为 1 当作 ICE 证明。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S022 · A/24 | gcc 15.1.0／追加 | `127:16 error: expression in static assertion is not constant` | 127:1 / 127:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S069 · A/26 | gcc 15.1.0／独立 | `2:16 error: expression in static assertion is not constant` | 2:1 / 2:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S080 · A/25 | clang 22.1.0／追加 | `127:16 error: static assertion expression is not an integral constant expression` | 127:1 / 127:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S081 · A/27 | clang 22.1.0／独立 | `2:16 error: static assertion expression is not an integral constant expression` | 2:1 / 2:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-08 · N1570 §6.5.1.1p2

P1 的 _Generic 控制表达式显式转成 long，只保留 int 关联且没有 default。long int 与 long 为同一 C11 类型。

人工复核问题　核对控制类型与唯一关联，确认早期 long int 拼写差异并无语义矛盾。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S004 · A/31 | clang 22.1.0／独立 | `1:29 error: controlling expression type 'long' not compatible with any generic association type` | 1:20 / 1:29 / 1:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S014 · A/28 | gcc 15.1.0／追加 | `126:29 error: '_Generic' selector of type 'long int' is not compatible with any association` | 126:20 / 126:29 / 126:30 | M/M/C/已观测（旧内容 U） | 冻结初版对 long int 弃权；现行等价类型归一化确认与 long 一致。本条没有源语言冲突。 |
| S029 · A/29 | clang 22.1.0／追加 | `126:29 error: controlling expression type 'long' not compatible with any generic association type` | 126:20 / 126:29 / 126:30 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S109 · A/30 | gcc 15.1.0／独立 | `1:29 error: '_Generic' selector of type 'long int' is not compatible with any association` | 1:20 / 1:29 / 1:30 | M/M/C/已观测（旧内容 U） | 冻结初版对 long int 弃权；现行等价类型归一化确认与 long 一致。本条没有源语言冲突。 |

### V2-09 · N1570 §6.5.2.2p2

add 的可见原型有 2 项；P0 有 2 个实参，P1 的调用只传 1 项。

人工复核问题　核对诊断的两个计数与调用点；函数名称和右括号都是事前登记的精确归因点。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S006 · B/0 | gcc 15.1.0／集成 | `569:22 error: too few arguments to function 'add'; expected 2, have 1`<br>`568:5 note: declared here` | 569:22 / 569:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S011 · A/33 | clang 22.1.0／追加 | `127:27 error: too few arguments to function call, expected 2, have 1`<br>`126:5 note: 'add' declared here` | 127:22 / 127:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S030 · A/35 | clang 22.1.0／独立 | `2:27 error: too few arguments to function call, expected 2, have 1`<br>`1:5 note: 'add' declared here` | 2:22 / 2:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S038 · A/32 | gcc 15.1.0／追加 | `127:22 error: too few arguments to function 'add'; expected 2, have 1`<br>`126:5 note: declared here` | 127:22 / 127:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S059 · A/34 | gcc 15.1.0／独立 | `2:22 error: too few arguments to function 'add'; expected 2, have 1`<br>`1:5 note: declared here` | 2:22 / 2:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S093 · B/1 | clang 22.1.0／集成 | `569:27 error: too few arguments to function call, expected 2, have 1`<br>`568:5 note: 'add' declared here` | 569:22 / 569:27 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-10 · N1570 §6.8.6.4p3;6.5.16.1p1

函数返回声明为 struct A，变体返回独立标签 struct B 的对象。类型不兼容可判断；§6.8.6.4p3 位于 Semantics，借用赋值转换语义，未单独建立把 §6.5.16.1p1 的赋值约束移植到该返回语句的强制诊断依据。

人工复核问题　可确认类型描述。若要判定 ISO 必须诊断，需要独立解释约束如何适用于返回语句；不能凭两款编译器都拒绝而补证。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S025 · A/36 | gcc 15.1.0／追加 | `127:58 error: incompatible types when returning type 'struct B' but 'struct A' was expected` | 未设 | U/U/NM/U | 错误原文列出实为 struct B、预期 struct A，与 P1 标签身份一致；不得据此推出独立强制义务。 |
| S073 · A/37 | clang 22.1.0／追加 | `127:58 error: returning 'struct B' from a function with incompatible result type 'struct A'` | 未设 | U/U/NM/U | 错误原文列出返回 B 与函数结果 A 的不兼容关系。语义陈述可核实，强制诊断结论仍保留。 |
| S105 · A/38 | gcc 15.1.0／独立 | `2:58 error: incompatible types when returning type 'struct B' but 'struct A' was expected` | 未设 | U/U/NM/U | 错误原文列出实为 struct B、预期 struct A，与 P1 标签身份一致；不得据此推出独立强制义务。 |
| S113 · A/39 | clang 22.1.0／独立 | `2:58 error: returning 'struct B' from a function with incompatible result type 'struct A'` | 未设 | U/U/NM/U | 错误原文列出返回 B 与函数结果 A 的不兼容关系。语义陈述可核实，强制诊断结论仍保留。 |

### V2-11 · N1570 §6.7p4;6.7.6.2p6

同一作用域对同一数组对象先声明 int[3]，P1 将后一条改为 int[4]，两个常量界不同。

人工复核问题　区分主诊断明示的当前界与附注或同一消息中提供的旧界。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S036 · A/41 | clang 22.1.0／追加 | `127:12 error: redeclaration of 'samples' with a different type: 'int[4]' vs 'int[3]'`<br>`126:12 note: previous declaration is here` | 127:12 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S040 · A/42 | gcc 15.1.0／独立 | `2:12 error: conflicting types for 'samples'; have 'int[4]'`<br>`1:12 note: previous declaration of 'samples' with type 'int[3]'` | 2:12 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 previous_array_bound。 |
| S077 · A/40 | gcc 15.1.0／追加 | `127:12 error: conflicting types for 'samples'; have 'int[4]'`<br>`126:12 note: previous declaration of 'samples' with type 'int[3]'` | 127:12 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 previous_array_bound。 |
| S112 · A/43 | clang 22.1.0／独立 | `2:12 error: redeclaration of 'samples' with a different type: 'int[4]' vs 'int[3]'`<br>`1:12 note: previous declaration is here` | 2:12 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-12 · N1570 §6.5.3.2p1;6.7.2.1p4

plain 原先是普通字段，变体成为 1 位位域，已存在的 &p->plain 取址落到位域。

人工复核问题　判断诊断是否指向该取址操作，避免把字段宽度当作违规原因。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S046 · A/44 | gcc 15.1.0／追加 | `127:39 error: cannot take address of bit-field 'plain'` | 127:39 / 127:43 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S047 · A/46 | gcc 15.1.0／独立 | `2:39 error: cannot take address of bit-field 'plain'` | 2:39 / 2:43 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S057 · A/47 | clang 22.1.0／独立 | `2:39 error: address of bit-field requested` | 2:39 / 2:43 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S063 · A/45 | clang 22.1.0／追加 | `127:39 error: address of bit-field requested` | 127:39 / 127:43 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-13 · N1570 §6.8.6.1p1

P1 的 goto 位于 int a[n] 声明前，done 标签在声明后。跳转从可变修改类型标识符的作用域外进入其内。

人工复核问题　核对 clang 主诊断与附注是否属于同一跳转，并确认附注指向 a 的 VLA 声明。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S009 · A/49 | clang 22.1.0／追加 | `126:38 error: cannot jump from this goto statement to its label`<br>`126:53 note: jump bypasses initialization of variable length array` | 126:38 | M/M/U/已观测 | 主错误与同文件紧随的 VLA 附注组成一组；附注落在跳过的数组声明，结合 P1 可人工证实 VM 作用域原因。冻结读取器没有联合主诊断和附注。 |
| S061 · A/50 | gcc 15.1.0／独立 | `1:38 error: jump into scope of identifier with variably modified type`<br>`1:59 note: label 'done' defined here`<br>`1:53 note: 'a' declared here` | 1:38 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S064 · A/51 | clang 22.1.0／独立 | `1:38 error: cannot jump from this goto statement to its label`<br>`1:53 note: jump bypasses initialization of variable length array` | 1:38 | M/M/U/已观测 | 主错误与同文件紧随的 VLA 附注组成一组；附注落在跳过的数组声明，结合 P1 可人工证实 VM 作用域原因。冻结读取器没有联合主诊断和附注。 |
| S070 · A/48 | gcc 15.1.0／追加 | `126:38 error: jump into scope of identifier with variably modified type`<br>`126:59 note: label 'done' defined here`<br>`126:53 note: 'a' declared here` | 126:38 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-14 · N1570 §6.8.4.2p3,p5

P1 同一个 switch 内两个 case 的整数值都为 1；另一个 switch 的值不参与此冲突。

人工复核问题　检查两个发生冲突的 case 是否在同一个 switch；消息未给数值时不补填。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S015 · A/53 | clang 22.1.0／追加 | `126:52 error: duplicate case value '1'`<br>`126:34 note: previous case defined here` | 126:47 / 126:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S031 · A/55 | clang 22.1.0／独立 | `1:52 error: duplicate case value '1'`<br>`1:34 note: previous case defined here` | 1:47 / 1:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S042 · A/54 | gcc 15.1.0／独立 | `1:47 error: duplicate case value`<br>`1:29 note: previously used here` | 1:47 / 1:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 repeated_case_value。 |
| S091 · A/52 | gcc 15.1.0／追加 | `126:47 error: duplicate case value`<br>`126:29 note: previously used here` | 126:47 / 126:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 repeated_case_value。 |

### V2-15 · N1570 §6.6p6;6.8.4.2p3

choice 由枚举常量变为普通 static int 对象，case choice 由此失去 ICE 性质。

人工复核问题　以 case 标签和明确的 choice 操作数判断 Clang 一般性 expression 诊断的主语。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S027 · A/59 | clang 22.1.0／独立 | `2:34 error: expression is not an integer constant expression` | 2:29 / 2:34 | M/M/U/已观测 | expression 指向精确的 choice 操作数，附带源码行只有该 case 操作数；可以证实 ICE 否定正确。自动结果因未绑定这一主语仍为 UNKNOWN。 |
| S045 · A/58 | gcc 15.1.0／独立 | `2:29 error: case label does not reduce to an integer constant` | 2:29 / 2:34 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S052 · A/56 | gcc 15.1.0／追加 | `127:29 error: case label does not reduce to an integer constant` | 127:29 / 127:34 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S076 · A/57 | clang 22.1.0／追加 | `127:34 error: expression is not an integer constant expression` | 127:29 / 127:34 | M/M/U/已观测 | expression 指向精确的 choice 操作数，附带源码行只有该 case 操作数；可以证实 ICE 否定正确。自动结果因未绑定这一主语仍为 UNKNOWN。 |

### V2-16 · N1570 §6.7.6.2p1

把记录定义移至 entries 声明之后；声明这一刻 struct R 尚未完成，无法成为数组元素类型。

人工复核问题　核对 '[' 是否准确指向该数组声明的派生操作，并将项目锚点差异和诊断语义分开。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S001 · A/61 | clang 22.1.0／追加 | `127:17 error: array has incomplete element type 'struct R'`<br>`126:8 note: forward declaration of 'struct R'` | 127:10 / 127:8 | M/Δ/C/已观测（旧内容 U） | 实际 caret 为 entries 后的左方括号，指向本条被约束的数组派生；类型仍确为该时点未完成的 struct R。合同选了类型名和声明名。 |
| S016 · A/63 | clang 22.1.0／独立 | `2:17 error: array has incomplete element type 'struct R'`<br>`1:8 note: forward declaration of 'struct R'` | 2:10 / 2:8 | M/Δ/C/已观测（旧内容 U） | 实际 caret 为 entries 后的左方括号，指向本条被约束的数组派生；类型仍确为该时点未完成的 struct R。合同选了类型名和声明名。 |
| S034 · A/62 | gcc 15.1.0／独立 | `2:10 error: array type has incomplete element type 'struct R'` | 2:10 / 2:8 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S049 · A/60 | gcc 15.1.0／追加 | `127:10 error: array type has incomplete element type 'struct R'` | 127:10 / 127:8 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S056 · B/2 | gcc 15.1.0／集成 | `122:10 error: array type has incomplete element type 'struct R'` | 122:10 / 122:8 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S068 · B/3 | clang 22.1.0／集成 | `122:17 error: array has incomplete element type 'struct R'`<br>`121:8 note: forward declaration of 'struct R'` | 122:10 / 122:8 | M/Δ/C/已观测 | 实际 caret 为 entries 后的左方括号，指向本条被约束的数组派生；类型仍确为该时点未完成的 struct R。合同选了类型名和声明名。 |

### V2-17 · N1570 §6.7.9p4;6.6p7–9

start 由枚举常量变为普通静态对象；静态对象 number 的初始化读取 start，不符合这里的常量表达式要求。

人工复核问题　确认所报初始化项为 number 的右值，不是说 start 自身的数字初始化非法。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S019 · A/67 | clang 22.1.0／独立 | `2:21 error: initializer element is not a compile-time constant` | 2:21 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S033 · A/64 | gcc 15.1.0／追加 | `127:21 error: initializer element is not constant` | 127:21 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S054 · A/65 | clang 22.1.0／追加 | `127:21 error: initializer element is not a compile-time constant` | 127:21 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S092 · A/66 | gcc 15.1.0／独立 | `2:21 error: initializer element is not constant` | 2:21 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-18 · N1570 §6.7.6.2p1

P0 中 width 为正；P1 的 width 是值为 0 的整数常量，values[width] 违反数组常量界必须为正的约束。

人工复核问题　核对是否具备不抑制警告且可绑定同一源码和版本的证据；这批回执没有这种捕获。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S010 · A/71 | clang 22.1.0／独立 | stdout、stderr 均为空 | 2:12 | ∅/∅/NA/U | 带 -w 的归档退出 0，双流为空。0 界违规可独立证明，诊断义务是否履行保留 UNKNOWN。 |
| S013 · A/68 | gcc 15.1.0／追加 | stdout、stderr 均为空 | 127:12 | ∅/∅/NA/U | 带 -w 的归档退出 0，双流为空。证实本配置未观察到 error/fatal，无法据此断定无抑制模式的 ISO 最低义务结果。 |
| S062 · A/69 | clang 22.1.0／追加 | stdout、stderr 均为空 | 127:12 | ∅/∅/NA/U | 带 -w 的归档退出 0，双流为空。0 界违规可独立证明，诊断义务是否履行保留 UNKNOWN。 |
| S104 · A/70 | gcc 15.1.0／独立 | stdout、stderr 均为空 | 2:12 | ∅/∅/NA/U | 带 -w 的归档退出 0，双流为空。证实本配置未观察到 error/fatal，无法据此断定无抑制模式的 ISO 最低义务结果。 |

### V2-19 · N1570 §6.5.1.1p2

P1 同一 _Generic 关联表含 int 和 signed int，两者是兼容的同一类型。

人工复核问题　检查诊断是否比较两个关联的类型；控制表达式本身的 long 类型不是重复原因。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S018 · A/74 | gcc 15.1.0／独立 | `1:40 error: '_Generic' specifies two compatible types`<br>`1:33 note: compatible type is here` | 1:40 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S035 · A/75 | clang 22.1.0／独立 | `1:40 error: type 'int' in generic association compatible with previously specified type 'int'`<br>`1:33 note: compatible type 'int' specified here` | 1:40 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S079 · A/72 | gcc 15.1.0／追加 | `126:40 error: '_Generic' specifies two compatible types`<br>`126:33 note: compatible type is here` | 126:40 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S094 · A/73 | clang 22.1.0／追加 | `126:40 error: type 'int' in generic association compatible with previously specified type 'int'`<br>`126:33 note: compatible type 'int' specified here` | 126:40 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-20 · N1570 §6.5.2.5p1

记录完成定义移至使用之后。P1 的 (struct R){0} 在形成复合字面量时使用不完整的记录类型；复合字面量提供无名对象。

人工复核问题　核对消息中的记录与该复合字面量是否为同一对象；判断 GCC 的措辞是否容易误读为全翻译单元均无定义。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S032 · A/77 | clang 22.1.0／追加 | `127:23 error: variable has incomplete type 'struct R'`<br>`126:8 note: forward declaration of 'struct R'` | 127:31 / 127:23 | M/M/U/已观测 | 主错误 caret 位于复合字面量起点，所指 struct R 与前向声明附注一致。C11 将其视为无名对象，结合语境可证实该点类型不完整。 |
| S051 · A/76 | gcc 15.1.0／追加 | `127:33 error: invalid use of undefined type 'struct R'` | 127:31 / 127:23 | M/Δ/U/已观测 | 实际 caret 是复合字面量的初始化左花括号；诊断所指 struct R 在该用点尚未完成。其后存在定义，消息应按用点解释。内容读取器未联合类型名和此语境。 |
| S065 · A/79 | clang 22.1.0／独立 | `2:23 error: variable has incomplete type 'struct R'`<br>`1:8 note: forward declaration of 'struct R'` | 2:31 / 2:23 | M/M/U/已观测 | 主错误 caret 位于复合字面量起点，所指 struct R 与前向声明附注一致。C11 将其视为无名对象，结合语境可证实该点类型不完整。 |
| S097 · A/78 | gcc 15.1.0／独立 | `2:33 error: invalid use of undefined type 'struct R'` | 2:31 / 2:23 | M/Δ/U/已观测 | 实际 caret 是复合字面量的初始化左花括号；诊断所指 struct R 在该用点尚未完成。其后存在定义，消息应按用点解释。内容读取器未联合类型名和此语境。 |

### V2-21 · N1570 §6.7.6.2p4;6.7.9p3

a 原为 a[1]；P1 改用来自形参的 n 作为非 ICE 界，a 成为 VLA，原有 {3} 初始化仍在。

人工复核问题　区分针对当前非空初始化的有效诊断与 GCC 空初始化扩展说明；检查 n 作为 VLA 归因点。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S060 · A/81 | clang 22.1.0／追加 | `126:54 error: variable-sized object may not be initialized` | 126:52 / 126:59 | M/Δ/C/已观测（旧内容 U） | 实际 caret 指向界 n，既是判定 VLA 的直接原因，也是在不改变初始化项时引入的源变化。冻结合同只选择 a 和初始化项。 |
| S075 · A/82 | gcc 15.1.0／独立 | `1:59 error: variable-sized object may not be initialized except with an empty initializer` | 1:52 / 1:59 | M/M/C/已观测（旧内容 U） | 已有非空 {3} 初始化和非 ICE 的 n 足以证实本例陈述。文本提及空初始化例外，存档并不证明这是 C11 的例外。 |
| S083 · A/80 | gcc 15.1.0／追加 | `126:59 error: variable-sized object may not be initialized except with an empty initializer` | 126:52 / 126:59 | M/M/C/已观测（旧内容 U） | 已有非空 {3} 初始化和非 ICE 的 n 足以证实本例陈述。文本提及空初始化例外，存档并不证明这是 C11 的例外。 |
| S102 · A/83 | clang 22.1.0／独立 | `1:54 error: variable-sized object may not be initialized` | 1:52 / 1:59 | M/Δ/C/已观测（旧内容 U） | 实际 caret 指向界 n，既是判定 VLA 的直接原因，也是在不改变初始化项时引入的源变化。冻结合同只选择 a 和初始化项。 |

### V2-22 · N1570 §6.7.1p3

同一 counter 的早期声明去除了 _Thread_local，后续声明仍带该存储类，声明不一致。

人工复核问题　检查诊断是否把前后声明关联到同一 counter，并区分较早声明附注与主错误。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S048 · A/86 | gcc 15.1.0／独立 | `2:19 error: thread-local declaration of 'counter' follows non-thread-local declaration`<br>`1:12 note: previous declaration of 'counter' with type 'int'` | 2:19 / 2:1 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S050 · A/84 | gcc 15.1.0／追加 | `127:19 error: thread-local declaration of 'counter' follows non-thread-local declaration`<br>`126:12 note: previous declaration of 'counter' with type 'int'` | 127:19 / 127:1 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S074 · A/85 | clang 22.1.0／追加 | `127:19 error: thread-local declaration of 'counter' follows non-thread-local declaration`<br>`126:12 note: previous declaration is here` | 127:19 / 127:1 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S107 · A/87 | clang 22.1.0／独立 | `2:19 error: thread-local declaration of 'counter' follows non-thread-local declaration`<br>`1:12 note: previous declaration is here` | 2:19 / 2:1 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V2-23 · N1570 §6.7.3p2

Fn 是函数类型的 typedef。P1 参数变成 Fn * restrict p；其被指类型是函数类型而非 C11 对象类型。

人工复核问题　检查 GCC 两条相同的主错误是否提供独立的修复信息，并分别判断定位粒度及诊断有无明示被指类型。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S020 · A/88 | gcc 15.1.0／追加 | `127:1 error: invalid use of 'restrict'`<br>`127:1 error: invalid use of 'restrict'` | 127:7 / 127:12 / 127:21 | M/U/U/已观测 | 同一回执原文有两个消息、坐标和严重级别相同的主错误。两个 caret 均在函数起始 int，未进入参数见证区间。文本未明示函数被指类型，单靠 P1 不能替消息补出该事实。 |
| S023 · A/90 | gcc 15.1.0／独立 | `2:1 error: invalid use of 'restrict'`<br>`2:1 error: invalid use of 'restrict'` | 2:7 / 2:12 / 2:21 | M/U/U/已观测 | 同一回执原文有两个消息、坐标和严重级别相同的主错误。两个 caret 均在函数起始 int，未进入参数见证区间。文本未明示函数被指类型，单靠 P1 不能替消息补出该事实。 |
| S084 · A/91 | clang 22.1.0／独立 | `2:10 error: pointer to function type 'Fn' (aka 'int (void)') may not be 'restrict' qualified` | 2:7 / 2:12 / 2:21 | M/Δ/C/已观测（旧内容 U） | 实际 caret 在 Fn 后的指针星号，说明该函数指针不能有 restrict，语义相符。合同选类型名、restrict 和参数名。 |
| S086 · A/89 | clang 22.1.0／追加 | `127:10 error: pointer to function type 'Fn' (aka 'int (void)') may not be 'restrict' qualified` | 127:7 / 127:12 / 127:21 | M/Δ/C/已观测（旧内容 U） | 实际 caret 在 Fn 后的指针星号，说明该函数指针不能有 restrict，语义相符。合同选类型名、restrict 和参数名。 |

### V2-24 · N1570 §6.7.2.4p3

P1 用 _Atomic(const int)，原无额外限定符的类型名称被改成了限定类型。

人工复核问题　检查原文所指的是 _Atomic 类型说明符的限定操作数。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S002 · A/94 | gcc 15.1.0／独立 | `1:8 error: '_Atomic' applied to a qualified type` | 1:8 / 1:16 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S026 · A/95 | clang 22.1.0／独立 | `1:8 error: _Atomic cannot be applied to qualified type 'const int' ` | 1:8 / 1:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S055 · A/93 | clang 22.1.0／追加 | `126:8 error: _Atomic cannot be applied to qualified type 'const int' ` | 126:8 / 126:16 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S095 · A/92 | gcc 15.1.0／追加 | `126:8 error: '_Atomic' applied to a qualified type` | 126:8 / 126:16 | M/M/C/已观测（旧内容 U） | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |

### V3-01 · N1570 §6.8.6.1p1

P1 删除 finish 的标签定义前缀，唯一 goto finish 保留，所在函数无该标签。

人工复核问题　核对 GCC 是否已用函数名和标签名识别唯一违规，并判断函数入口列的定位粒度。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S007 · A/98 | gcc 15.1.0／独立 | `1:1 error: label 'finish' used but not defined` | 1:18 / 1:23 | M/U/U/已观测 | 原文明确在函数 flow 中说 finish 使用而未定义，可与唯一 goto 及已删除标签绑定。主位置为函数起始 int，未指到该 goto，属于可独立说明的定位粒度问题。 |
| S078 · A/97 | clang 22.1.0／追加 | `126:23 error: use of undeclared label 'finish'` | 126:18 / 126:23 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S085 · A/99 | clang 22.1.0／独立 | `1:23 error: use of undeclared label 'finish'` | 1:18 / 1:23 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S096 · A/96 | gcc 15.1.0／追加 | `126:1 error: label 'finish' used but not defined` | 126:18 / 126:23 | M/U/U/已观测 | 原文明确在函数 flow 中说 finish 使用而未定义，可与唯一 goto 及已删除标签绑定。主位置为函数起始 int，未指到该 goto，属于可独立说明的定位粒度问题。 |

### V3-02 · N1570 §6.7.5p2

P1 保留 _Alignas(int)，又为同一 obj 增加 register。register 对象不能带对齐说明。

人工复核问题　核对实际诊断明示的冲突；若消息省略对象名，该字段仍未表达。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S008 · A/100 | gcc 15.1.0／追加 | `126:48 error: alignment specified for 'register' object 'obj'` | 126:21 / 126:35 / 126:48 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S043 · B/5 | clang 22.1.0／集成 | `420:21 error: '_Alignas' attribute cannot be applied to a variable with 'register' storage class` | 420:21 / 420:35 / 420:48 | M/M/C/已观测 | 明示 register 与对齐冲突可以确认。文本省略 obj 名称，该字段仍未表达。 仍未在主诊断确认 object_name。 |
| S053 · B/4 | gcc 15.1.0／集成 | `420:48 error: alignment specified for 'register' object 'obj'` | 420:21 / 420:35 / 420:48 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S066 · A/101 | clang 22.1.0／追加 | `126:21 error: '_Alignas' attribute cannot be applied to a variable with 'register' storage class` | 126:21 / 126:35 / 126:48 | M/M/C/已观测（旧内容 U） | 明示 register 与对齐冲突可以确认。文本省略 obj 名称，该字段仍未表达。 仍未在主诊断确认 object_name。 |
| S082 · A/102 | gcc 15.1.0／独立 | `1:48 error: alignment specified for 'register' object 'obj'` | 1:21 / 1:35 / 1:48 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 |
| S101 · A/103 | clang 22.1.0／独立 | `1:21 error: '_Alignas' attribute cannot be applied to a variable with 'register' storage class` | 1:21 / 1:35 / 1:48 | M/M/C/已观测（旧内容 U） | 明示 register 与对齐冲突可以确认。文本省略 obj 名称，该字段仍未表达。 仍未在主诊断确认 object_name。 |

### V3-03 · N1570 §6.7p3

Word 在同一块中从重复的 int typedef 变成 int 与 long 的不兼容重定义。

人工复核问题　将 long int 与 long 按 C11 同义比较，分开记录正文和附注中明示的前后类型。

| 盲审编号／回执 | 编译器／载体 | 诊断原文（行:列） | 冻结锚点 | 记录状态 | 技术意见 |
| --- | --- | --- | --- | --- | --- |
| S003 · A/105 | clang 22.1.0／追加 | `126:52 error: typedef redefinition with different types ('long' vs 'int')`<br>`126:33 note: previous definition is here` | 126:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 redeclared_name。 |
| S044 · A/106 | gcc 15.1.0／独立 | `1:52 error: conflicting types for 'Word'; have 'long int'`<br>`1:33 note: previous declaration of 'Word' with type 'Word' {aka 'int'}` | 1:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 previous_typedef_type、typedef_types_conflict。 |
| S071 · A/104 | gcc 15.1.0／追加 | `126:52 error: conflicting types for 'Word'; have 'long int'`<br>`126:33 note: previous declaration of 'Word' with type 'Word' {aka 'int'}` | 126:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 previous_typedef_type、typedef_types_conflict。 |
| S088 · A/107 | clang 22.1.0／独立 | `1:52 error: typedef redefinition with different types ('long' vs 'int')`<br>`1:33 note: previous definition is here` | 1:52 | M/M/C/已观测 | 所报类别、精确位置和已表达的可验证事实与事前见证相符。 仍未在主诊断确认 redeclared_name。 |

## 研究有效性结论

这批固定场景能验证项目方法是否分辨语言约束、诊断内容、主附注归因和采集限制。可以复核的质量信号是重复主错误和粗粒度定位，现有证据不足以确认为编译器缺陷。V2-10 的不兼容类型陈述可核实，强制诊断义务保留 UNKNOWN。V2-18 的零界约束可证，现有四条带警告抑制选项的空输出不能核定 ISO 最低义务是否履行。

固定夹具共享语义场景，工具链和捕获参数也固定。没有人工确定标签，也没有经独立证据确认并纳入本面板的真实缺陷。因此不能以 87 条相符观测估计准确率、误报率、召回率或原生程序的缺陷检出能力。本轮未运行编译器、重建生产计划、扫描适用性语料、修改第一研究点、冻结结果或盲审工作簿。
