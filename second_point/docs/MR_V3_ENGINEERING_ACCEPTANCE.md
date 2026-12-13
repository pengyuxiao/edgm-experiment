# MR V3 工程修复与验收

本轮基于 `527aa468`。现有 27 条规则全部通过固定合法输入的 V3 入口检查。检查包括节点选择、声明绑定、源码哈希、编辑结果的独立重建和无效位置拒绝。26 条规则在各自受限子域内具有约束依据及已建模的位置与内容字段。V2-10 能重建受限的记录返回变换，强制诊断义务与诊断位置仍为 `UNKNOWN`，内容为 `NOT_MODELED`。

## 工程修复

| 根因 | 实际修复及验证 |
| --- | --- |
| V3 入口无法接收 Csmith 运行时头文件身份。简单的预处理字符检查还会误拒含 `#` 的注释和字面量。 | [source_analysis.py](../src/edgm_second/mr_v3/source_analysis.py) 的 `source_policy` 支持可证明物理坐标的 ASCII 源码及单个直接书写的 `csmith.h` 引入。固定验证覆盖带注释的引入、CRLF、同名遮蔽头、缺少哈希、错误哈希、宏跨度、行号重映射和孤立 CR。保留原始字节供 libclang 解析，分离词法检查与 AST 坐标，记录实际依赖读集和头文件哈希。 |
| V2-09 调用的 AST 外层节点可能没有 `referenced`。以外层节点为必需条件会拒绝带括号的直接调用，间隔中的注释又可能干扰逗号识别。 | [v2_call_arity_extension.py](../src/edgm_second/mr_v3/v2_call_arity_extension.py) 的 `propose` 从实际调用设计器取得声明，校验 canonical 身份及调用处的可见固定原型。仅在 AST 实参范围和词法分隔符都已验证时形成编辑。测试区分带括号的直接调用、遮蔽同名函数的指针、后续才出现的原型及宏参数。位置依据分别绑定到函数设计器和实参列表结束符。 |
| 等价的 typedef 类型说明符顺序可能使内容比较弃权。 | [diagnostic_content_v2.py](../src/edgm_second/diagnostic_content_v2.py) 为扩展内容分析中的 typedef 底层类型启用受限说明符多重集比较。独立文本验证 `long signed int` 与 `long` 一致，`int signed` 与 `long` 矛盾。未知 typedef、复杂声明符及支持集外的类型继续弃权。依据为 N1570 §6.7.2p2。[WG14 N1570](https://www.sigbus.info/n1570) |
| AST 无法加载、节点绑定不明和本规则不适用在入口不可区分。 | [integration.py](../src/edgm_second/mr_v3/integration.py) 提供 `discover_positions`、带原因的 `prepare` 及同入口 `verify`。解析不可用或证据不足返回 `UNKNOWN`，规则子域不匹配返回 `NOT_APPLICABLE`。`offsets` 只是可定位 AST 节点，由 `prepare` 单独核验完整前置条件。旧 V2 入口保留原行为。 |

额外在冻结工程种子 [seed_0002_1034165428/S.c](../evidence/stage7b/seeds/seed_0002_1034165428/S.c) 上复现入口修复。读入的源码 SHA-256 与前轮归档相符。缺头文件哈希时返回 `PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED`。传入本地实际运行时头文件的哈希后，V3-01 定位到字节 10823 和 14100 的两个节点。该检查只调用 `discover_positions`，未建立原生规则资格，未重复统计 132 份原生源码。

## 27 条规则的工程验收范围

各行对应一个固定合法正控。测试逐条从源码的冻结偏移重新定位，验证绑定与源码身份，比较重建编辑结果，再检查无效偏移拒绝。各规则自己的负对照同时由既有测试执行。范围取自 [V2 独立规则](../src/edgm_second/mr_v2/) 和 [V3 适配实现](../src/edgm_second/mr_v3/)。

| 规则 | 已验证的受限语义子域 |
| --- | --- |
| V2-01 | 直接书写的定长多维数组声明与绑定的多级下标。支持合并首两维及已证明可调整的初始化。扩展或取址用法、父表达式传播和跨过程影响仍受现有证明限制。 |
| V2-02 | 绑定到同块整型对象的局部指针，在直接 `return` 中单次解引用。复杂父节点和多用点需另证。 |
| V2-03 | 主文件固定单实参原型调用，直接传入局部记录对象。同块可唯一绑定另一个已初始化且类型不兼容的记录对象。 |
| V2-04 | 两个同类型局部记录对象的整体赋值，含已绑定的按值嵌套记录及可识别的字段读取。任意聚合消费者和经过指针的影响未纳入。 |
| V2-05 | 隔离的直接 `unsigned int` 位域宽度。以已核验的目标模型判定位宽，模型或文件身份不明时弃权。 |
| V2-06 | 直接 `sizeof` 普通成员，限定单字段记录、初始化和受支持的返回语境。 |
| V2-07 | 文件作用域静态断言直接绑定枚举常量。补充路径要求已验证的标量 `sizeof` 及唯一直接使用。 |
| V2-08 | `return` 中受限的 `_Generic` 控制转换、整数结果和已枚举的类型关联。 |
| V2-09 | 主文件非可变参的直接原型调用，可验证的整数末实参与实际分隔边界。保留旧式无原型、复杂实参和间接调用限制。 |
| V2-10 | 同块直接返回局部记录并可唯一找到已初始化的异型记录时，能重建替换。§6.8.6.4p3 与 §6.5.16.1p1 在该路径下尚不足以封存强制诊断结论。 |
| V2-11 | 同一文件实体的两次直接 `extern int` 一维定长数组声明。 |
| V2-12 | 隔离记录上的直接普通 `unsigned int` 字段取地址，能绑定字段身份并核验现有使用限制。 |
| V2-13 | 同一复合语句中直接 goto、相邻变长数组声明及绑定标号。复杂作用域进入和控制流闭合未证明。 |
| V2-14 | 同一 `switch` 中受限的整型控制表达式及可证明转换值的成对 `case`。 |
| V2-15 | `case` 直接绑定枚举常量，按现有局部关系改为对象读取。 |
| V2-16 | 文件作用域无初始化的定长数组，元素为可绑定且在原用点完整的记录。其他记录消费者需另证。 |
| V2-17 | 文件作用域 `static int` 的直接枚举常量初始化。 |
| V2-18 | 文件作用域定长数组的界直接绑定正值枚举常量。 |
| V2-19 | `long` 控制表达式下直接书写的固定 `int`、`short`、`long` 类型关联。 |
| V2-20 | 直接取地址的完整结构体复合字面量，所属函数内可证明目标类型引用唯一。 |
| V2-21 | 已初始化的窄定长 `int` 数组形状和可唯一辨识的既有变长数组界。 |
| V2-22 | 同一文件实体的两次直接 `extern _Thread_local int` 声明。 |
| V2-23 | 带 `restrict` 的受限对象指针形参、唯一可见函数 typedef 及受支持的使用语境。 |
| V2-24 | 文件作用域直接书写且没有其他引用的受限 `_Atomic` 对象声明。 |
| V3-01 | 同一复合语句内唯一直接 goto 绑定的标签，标签语句为直接 `return` 或空语句。间接跳转和跨块关系继续拒绝。 |
| V3-02 | 自然对齐的自动 `int`，单一整数初始化且唯一直接返回值使用。取址和其它用点拒绝。 |
| V3-03 | 同一作用域无类型消费者的两次直接 `int` typedef，可识别等价 signed int 说明符顺序。 |

## 诊断评价与保护核验

- 100 项定向与既有回归测试通过，其中 [工程验收测试](../tests/mr_v2/test_mr_v3_engineering_acceptance.py) 覆盖全部 27 个固定源码正控和独立负控。已有 [位置与内容功能测试](../tests/mr_v2/test_mr_v3_native_evaluation.py) 对 26 个已建模规则检查精确坐标、归因范围外及内容信息不足，21 条有明确语义反证文本，另外 5 条反证输入保持弃权。
- [位置评价测试](../tests/mr_v2/test_position_evaluation.py) 独立检查规范诊断义务、可证语义矛盾、项目位置合同差异及信息不足。C11 §5.1.1.3 的最低义务按翻译单元判断，项目另行比较 error/fatal 与精确文件、行、列。相差一列仍为合同差异或证据不足。人工反证文本和合同差异均未计入真实缺陷。[WG14 N1570](https://www.sigbus.info/n1570)
- 48 份历史 V2 P1、6 份 V3 初始 P1 及 8 份扩展 P1 的已有证据离线重放，与 [严格补充验收存档](../evidence/mr_v3_strict_review/results.json) 逐字节相同。旧版 [位置重放](../evidence/mr_v2_position_attribution/replay.json) 也逐字节相同。本轮新增 GCC/Clang 调用为 0，未确认新缺陷。
- 第一研究点、原始种子、旧规则业务模块、冻结回执及人工盲审工作簿未纳入变更。7 项已有删除及其他用户改动保留。核对盲审工作簿，48 个样本的人工标签仍为空，真实准确率、误报率及漏报率无法估计。

仍缺少宏展开和通用头文件依赖的安全坐标证明。V2-02／12 缺少复杂指针及不同父表达式中完整的引用影响证明，V2-04／16／21 缺少更广的聚合和数组使用闭合，V2-03／09 对超出已证明的原型及调用关系继续拒绝。前轮未观察到相关结构的 15 条规则仍需相应合法语料。本轮结果只证明指定子域中的功能，不更新原生合格率，也不支持推断缺陷检测能力。

复现命令在仓库根目录执行，重放仅写入临时目录。

```bash
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest discover -s second_point/tests/mr_v2 -t second_point/tests
replay_dir=$(mktemp -d)
PYTHONPATH=second_point/src:second_point/tests python3 second_point/scripts/validate_mr_v3_review.py \
  "$replay_dir/review.json" --replay-extended second_point/evidence/mr_v3_strict_review/results.json
cmp "$replay_dir/review.json" second_point/evidence/mr_v3_strict_review/results.json
PYTHONPATH=second_point/src:second_point/tests python3 second_point/scripts/replay_mr_v2_position_attribution.py > "$replay_dir/position.json"
cmp "$replay_dir/position.json" second_point/evidence/mr_v2_position_attribution/replay.json
```
