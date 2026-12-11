# 第二研究点人工裁决材料

裁决针对历史诊断的归因、下一版定位合同和正式协议批准。下文列出可以独立推出的语言事实及真正需要裁决的问题。审核员、日期、判断和理由均留空。

## A. V2-01 的编辑、父表达式和共享根因

本轮已核实 24 件的声明编辑及 70 个实际下标用点。以下是按五种即时父角色选取的代表摘录，声明初始化器省略；完整源码和回执可点开。V2-01 合并前两层数组界并保留实际下标文字。原声明的末级访问原本合法，合并后相同下标多出一层，最后一次下标缺少对象指针操作数。这个局部约束可由 N1570 §6.3.2.1p3 和 §6.5.2.1p1 判定。 [逐动作映射及各自证据目录](../evidence/mr_v2_finalization/native_review_and_features.json) · [C11 N1570](https://www.sigbus.info/n1570)

| 即时父角色 | P0 声明、目标摘录和历史诊断 |
|---|---|
| 二元表达式 | `int32_t l_169[3][3][3]`，实际子表达式 `l_169[2][2][1]`。两款编译器均在 P1 的 `248:88` 报非法下标。 [P0](../evidence/stage9a5/actions/f6788fd960cf467aae35/P0.c) · [P1](../evidence/stage9a5/actions/f6788fd960cf467aae35/P1.c) · [回执](../evidence/stage9a5/actions/f6788fd960cf467aae35/receipts.json) |
| 复合赋值 | `int32_t l_276[3][4][2]`，语句左侧 `l_276[1][0][1] ^= …`。两款编译器均在 `211:24` 报非法下标。 [P0](../evidence/stage9a5/actions/b8df246b735acc693c79/P0.c) · [P1](../evidence/stage9a5/actions/b8df246b735acc693c79/P1.c) · [回执](../evidence/stage9a5/actions/b8df246b735acc693c79/receipts.json) |
| 调用和二元表达式共因 | `int32_t l_74[4][4][1]`，包括调用内的 `l_74[2][0][0]`。两款编译器在 `322:27`、`325:255` 报非法下标。 [P0](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/P0.c) · [P1](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/P1.c) · [回执](../evidence/stage9a5/actions/7b190bb7bce663e8a96d/receipts.json) |
| 条件 | `int32_t l_141[3][4][1]`，例 `if (l_141[1][3][0])`。两款编译器在 `278:89`、`282:28` 报非法下标。 [P0](../evidence/stage9a5/actions/a9d8d40ef2255e232d82/P0.c) · [P1](../evidence/stage9a5/actions/a9d8d40ef2255e232d82/P1.c) · [回执](../evidence/stage9a5/actions/a9d8d40ef2255e232d82/receipts.json) |
| 返回 | `static int32_t g_4[1][2][3]`，例 `return g_4[0][1][0];`。同一声明有五个非法下标观测，两款位置一致。 [P0](../evidence/stage9a5/actions/974a878046e587371303/P0.c) · [P1](../evidence/stage9a5/actions/974a878046e587371303/P1.c) · [回执](../evidence/stage9a5/actions/974a878046e587371303/receipts.json) |

**请裁决。** 对父运算、调用、条件和返回，是否存在可以独立成立的额外约束，或者只能从已失效的下标继续恢复？请给出额外语义对象、条款和证据。若认为受影响用点已经足够，说明所依据的静态范围。若还有未证别名、声明依赖或外部语义，请记录未知范围。共享声明编辑可触发多个用点，审核结果影响根因统计与后续动作的影响范围规则。历史动作仍只用于复核。在标准层面，出现一条诊断已经满足该翻译单元的最低诊断义务，不能要求每个用点单独报错。 [N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)

审核员 ______　日期 ______　判断与依据 __________________________________

## B. V2-06 的完整操作数定位

合法 P0 的字段为 `unsigned int m;`。历史 P1 只在字段声明加宽度，保留同一字段身份和直接操作数：

```c
struct R {unsigned int m:1;};
int f(void){struct R r={0}; return sizeof(r.m);}
```

N1570 §6.7.2.1p4–5 允许这个一位字段声明，§6.5.3.4p1 禁止 `sizeof` 直接作用于指定位域的表达式。GCC 15.1.0 报 `'sizeof' applied to a bit-field`，Clang 22.1.0 报 `invalid application of 'sizeof' to bit-field`，均定位 `2:42`，即操作数 `(r.m)` 的起点。历史模型登记了 `sizeof` 的起点 `2:36`、内部成员访问基底 `2:43` 与字段 `2:45`。历史类别和消息明示内容支持目标事实，精确位置仍为原比较结果。 [合法 P0](../evidence/stage9c/MR37/control.c) · [P1](../evidence/mr_v2_integration/V2-06.c) · [诊断原件与坐标](../evidence/mr_v2_native_eligibility/v2_06_location_review.json) · [N1570 §6.5.3.4](https://www.sigbus.info/n1570#6.5.3.4)

**请裁决。** 下一版前瞻合同是否将直接操作数的完整 AST 源码起点纳入可接受锚点？若同意，在新样本上事前冻结角色与精确坐标，再检验；若保留原政策，位置差异仍是项目合同观测；若依据不足，继续 UNKNOWN。无需选择 GCC 或 Clang 谁违反 C11。V2-08 同义类型拼写可由 §6.7.2p2 独立确定，无需特派人工裁决拼写本身，历史自动 UNKNOWN 保留。 [V2-08 原始诊断](../evidence/mr_v2_integration/observations.json) · [N1570 §6.7.2](https://www.sigbus.info/n1570#6.7.2)

审核员 ______　日期 ______　下一版位置政策及依据 __________________________

## C. 启动协议与来源分层

新 V2-07 的第一份合法源码包含实际既有声明及新增断言：

```c
static const int32_t g_3 = 0xA88E00F6L;
/* 原程序其余部分未改动。 */
enum { edgm_bound_ice_062c1dd335d0 = sizeof(g_3) };
_Static_assert(edgm_bound_ice_062c1dd335d0, "existing scalar size");
```

局部推导依赖真实对象绑定及标量 `sizeof`。封存编辑将枚举项换为由同一 `sizeof(g_3)` 初始化的普通静态 `int`，断言引用普通对象后失去整数常量表达式资格。P0 的双编译器准入和三件可重放静态 Oracle 已保存，没有目标诊断可供裁决。 [合法源码](../evidence/mr_v2_finalization/seed_0001_2674696963-legal-P0.c) · [准入回执](../evidence/mr_v2_finalization/legal_admission.json) · [封存 Oracle](../evidence/mr_v2_finalization/pre_observation_oracles.json) · [N1570 §§6.6、6.7.10](https://www.sigbus.info/n1570)

**请决定。** 是否批准把这类样本设为独立的种子绑定补充层，并批准有限前瞻协议、对照和预算？若批准，先冻结协议，再按门槛执行；若仅批准作为规则对照，继续保持正式资格未授予；若暂缓，保持合法性和静态资格的已验证状态。后续的研究结论应继续分别报告原生、绑定补充、独立插入和人工夹具。 [拟议协议](MR_V2_FINAL_METHOD_AND_EXPERIMENT_PROTOCOL.md)

批准人 ______　日期 ______　批准范围或限制 __________________________________
