# 阶段 9C：五组策略适配与语言一致性验证

五个实施组均有可运行的局部语义适配及实际夹具验证。原有 60 条 MR 全部登记：**10 条具备本阶段独立规则适配，8 条完成配对编译夹具验证，另 2 条完成规则级测试；其余 50 条保留历史实现或原有隔离状态**。本阶段新增 5 个原生语义关系回查，新增原生变换和编译验证计为 **0**。独立夹具和原生观察采用不同的证据口径。 [60 条状态表](MR_SEMANTIC_IMPLEMENTATION_STATUS_V3.csv) · [分组记录](../evidence/stage9c/group_status.json)

## 五组实际完成情况

| 9B 既定分组 | 总数 | 局部适配并独立验证 | 实际诊断夹具 | 无新适配 |
|---|---:|---|---|---:|
| 1 数组和操作数派生 | 8 | MR04、MR05 | 2 | 6 |
| 2 聚合、记录、函数和转换 | 13 | MR03、MR07 | 2 | 11 |
| 3 位域、对齐和目标整数属性 | 9 | MR01、MR35、MR36、MR37 | 2（MR35、MR37） | 5 |
| 4 VM、作用域、存储和常量语境 | 16 | MR31 | 1 | 15 |
| 5 泛型、原子及组合规则 | 14 | MR22 | 1 | 13 |

组 1 复用下标派生、转换和实参级 AST 位置，MR04 检查一元解引用的指针要求，MR05 检查下标的指针及整数要求。复杂 VLA、同实体数组复合类型及外部声明闭合仍待扩展。组 2 直接复用聚合递归规则和原型实参转换，分别检查左值与兼容记录。未解析指针目标、跨 TU、完整调用签名传播等原有限制保留。 [C11 解引用](https://www.sigbus.info/n1570#6.5.3.2) · [下标](https://www.sigbus.info/n1570#6.5.2.1) · [左值](https://www.sigbus.info/n1570#6.3.2.1) · [调用](https://www.sigbus.info/n1570#6.5.2.2)

组 3 将真实字段绑定、ICE、目标位宽、取址及 sizeof 的规则分别接入。MR01 和 MR36 验证了独立规则判断，尚无本阶段新增诊断配对。MR59 的共享字段双用点和两个独立规则证据仍是必要前置条件。组 4 新增可确认的普通对象读取、字面量和枚举常量语境，支持静态断言判断；没有实现通用 ICE 求值或 VM 作用域穿越。组 5 只适配类型已明确且关联项完整、非 VM 的有限泛型匹配，没有支持多重匹配、结果值类别传播或原子构造。 [位域](https://www.sigbus.info/n1570#6.7.2.1) · [sizeof](https://www.sigbus.info/n1570#6.5.3.4) · [ICE](https://www.sigbus.info/n1570#6.6) · [静态断言](https://www.sigbus.info/n1570#6.7.10) · [泛型](https://www.sigbus.info/n1570#6.5.1.1)

## 统一接口与证据

| 接口 | 输入与输出 |
|---|---|
| `judge(mr, facts, record_fields=…, source=…, uses=…, declaration=…, root=…)` | 从显式本地事实返回 ALLOWED、DISALLOWED 或 UNKNOWN、原因、条款、声明和物理范围、相关使用、根因、递归记录成员快照。标记 `LOCAL_C11_RULE`，不授权编辑或推断运行期影响。 [规则及统一封装](../src/edgm_second/semantic_adaptation.py#L57) |
| `integer_expression(atom)`、`generic_selection(control,associations,context_proven=…)` | 枚举常量、整数字面量及可明确识别的普通对象值读取分别返回已知、非 ICE 或未知。有限泛型比较复用 C11 类型兼容，明确输入要求，无证据时返回 UNKNOWN。 [实现](../src/edgm_second/semantic_adaptation.py#L19) |
| `unsigned_int_width(profile,bound_identity,current_identity,clang_size=…)` | 复用目标编译器预定义宏证据，要求 GCC/Clang 模型一致、环境身份一致，并与 libclang 对象大小交叉检查。环境绑定包括工具链、libclang、runtime 的文件哈希及实际参数。只证明本轮默认目标的 unsigned int 对象宽度为 32。本轮与抽象的 16 位测试分开，缺证直接 UNKNOWN。 [实现](../src/edgm_second/semantic_adaptation.py#L139) · [实际目标证据](../evidence/stage9c/target_profile.json) |
| `scalar_type_name_operand(expressions,id)`、`declaration_scope(queries,id)` | 第一项覆盖无宏的单一内建标量类型名，判断 sizeof/_Alignof 操作数类别及完整性，数值没有推断。第二项保存同一主文件图里的 canonical 声明、词法/语义父级及链接。复杂声明器、宏、头文件和跨 TU 保持边界。 [实现](../src/edgm_second/semantic_adaptation.py#L162) |
| `checked_fixture_edit(path,sha,edit,site)` | 先校验完整字节哈希、非宏 AST 区间及原字节，调用既有 ByteEdit。只用于固定夹具的一处确定编辑，未知别名和外部影响不会因此获得准入。 [实现](../src/edgm_second/semantic_adaptation.py#L126) |

夹具的合法基线经公共 AST 确认。负向事实由固定改编辑和 C11 规则推导，在编译前保存身份、物理精确锚点、对照、推导理由和目标类别。先校验计划及全部源码，再运行预先冻结的组合。原语言规则和实验诊断类别分别组织；历史 Oracle、解析器和比较器未修改。另做完全离线的重放，重新核对 16 个文件身份、16 次语义预期、实际 byte edit、精确锚点和执行回执。 [冻结计划](../evidence/stage9c/frozen_plan.json) · [编译前屏障](../evidence/stage9c/pre_execution.json) · [离线复核](../evidence/stage9c/offline_verification.txt)

## 诊断实测

工具链为 GCC 15.1.0、Clang 22.1.0、libclang 18.1.3，参数固定为 `-std=c11 -fsyntax-only -w`。全部 16 次合法对照正常退出、通过现有严格比较。16 次违反样例均以 1 退出并观察到预期 error 类别，其中 **14 次**通过严格位置合同、**2 次**进入复核。参数没有使用 Werror，位置没有 ±1 容忍。 [完整原始诊断与解析](../evidence/stage9c/observations.json) · [汇总](../evidence/stage9c/summary.json)

| 案例 | 独立推导及实际观察 |
|---|---|
| MR04 / MR05 | 标量解引用违反指针要求；降为一维后，第二级下标失去指针操作数。两款编译器匹配预期类别及冻结精确位置。 [MR04 原件](../evidence/stage9c/MR04/constraint.c) · [MR05 原件](../evidence/stage9c/MR05/constraint.c) |
| MR03 / MR07 | 递归包含 const 字段导致整体赋值左侧不可修改；同布局异标签的按值结构体不能经该原型转换。两款编译器均匹配。 [MR03 原件](../evidence/stage9c/MR03/constraint.c) · [MR07 原件](../evidence/stage9c/MR07/constraint.c) |
| MR35 / MR37 | 33 超过已证明的 32 位目标上限，两款编译器均匹配。MR37 的实际类别均为 sizeof 位域限制，但两者都落在 **2:42**，冻结锚点为 **2:36、2:45**。保留 TARGET_LOCATION_MISMATCH 及缺少匹配目标的合同分类，未调整锚点。 [MR35 原件](../evidence/stage9c/MR35/constraint.c) · [MR37 原件](../evidence/stage9c/MR37/constraint.c) |
| MR31 / MR22 | 普通对象的读取不具有所需 ICE 资格；转换后泛型控制类型没有兼容关联和默认项。两款编译器均匹配。 [MR31 原件](../evidence/stage9c/MR31/constraint.c) · [MR22 原件](../evidence/stage9c/MR22/constraint.c) |

MR37 的消息内容与独立语言规则一致；报告列与实验合同不一致。C11 §5.1.1.3 规定翻译单元的诊断义务，未规定这个报错列或每处违反必须收到独立 error。本批结果支持所选夹具的局部语义验证，两个位置差异不足以证明编译器缺陷。 [诊断义务](https://www.sigbus.info/n1570#5.1.1.3)

## 原生结构和历史准入

对 9B 已记录的真实位置重新核对冻结字节和 AST 身份：种子 `seed_0001_2674696963` 第 108 行的解引用、第 48 行的下标、第 180 行的聚合整体赋值、第 9 行的位域宽度；以及种子 `seed_0004_2048069654` 第 97 行直接调用的按值结构体实参。5 个局部判断均为 ALLOWED，原生编辑资格保持未证明。60 条的原生结构、历史 A–E 条件、实测与待补能力逐条列于 V3。 [原生局部证据](../evidence/stage9c/native_local_proofs.json) · [9B 准入审计](../evidence/stage9b_complete/admission_audit.json)

MR03 文件作用域定义在独立夹具中仍产生递归限定效果，支持把旧函数局部条件理解为工程隔离。MR07 同布局作为历史控制，异标签身份才决定本例的转换冲突；没有放宽 9B-2 的工程样本筛查。MR05 的历史三维外侧验证与本轮二维夹具属于不同来源。MR01 保留字段引用和地址逃逸限制，MR59 保留同字段的两条实际使用及相互独立的约束证据。新增接口没有修改任何历史策略的准入。

## 回归、保护与阶段 10 前置条件

新增 7 项单元测试，连同公共表达式、位域、聚合、函数、数组及 MR05 静态回归共 **64 项通过**。实际夹具比 V1 回归模板多保存了标准规则推导、共享类型事实及独立来源；相较历史 MR05，统一封装覆盖了五组的代表机制。当前具备统一框架的局部语义证据接口、夹具执行和离线复核基础。阶段 10 若要接入原生策略执行，还需要分别完成编辑传播、复杂类型/ICE、跨作用域及外部使用证据，并确认哪些策略可以通过真实原生准入。尚未验证学习效果或诊断搜索能力。 [测试记录](../evidence/stage9c/unit_tests.txt) · [实现入口](../scripts/validate_stage9c_fixtures.py) · [状态表生成](../scripts/build_stage9c_status.py)

只提交本阶段明确文件。第一研究点、原始工作簿、历史实现及证据、用户工作区内容、冻结分区和学习模块均保持原样。仅访问指定的工程分区和独立样例。未执行历史批次、正式搜索、LLM 或训练，也未启动阶段 10。
