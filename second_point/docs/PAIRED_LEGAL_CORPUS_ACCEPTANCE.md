# 500 对合法扩充语料与 MR 静态适用性

## 语料、准入与交付

实际交付 **500 个不同 CsmithEdge 随机输入的配对语料**。归档有 500 个原始 `S.c` 和 500 个合法扩充 `P0.c`，逐份校验 SHA-256，原始侧和扩充侧各有 500 个不同的去注释及空白词元哈希。扩充侧保留独立来源标记和父源码身份。

- [源码包](../evidence/paired_legal_corpus/sources.tar.gz) 每个目录对应一对，成员为 `pair_编号/S.c` 与 `pair_编号/P0.c`。[配对清单](../evidence/paired_legal_corpus/pairs.json) 记录两个随机种子、原始及扩充文件的身份。
- [冻结生成计划](../evidence/paired_legal_corpus/plan.json) 记录生成器、固定生成参数、独立种子顺序、扩充器身份、工具链和头文件哈希。[完整准入回执](../evidence/paired_legal_corpus/admission.json.gz) 记录原始与候选检查命令、退出码、原始诊断、实际扩充命令、拒绝原因以及候选身份。
- [逐源码结构及静态检查](../evidence/paired_legal_corpus/per_source.json.gz) 保留 AST 和绑定关系计数、每规则合格字节位置及首次拒绝原因。[分组统计](../evidence/paired_legal_corpus/comparison.json) 保留全部分布和 27 条规则的汇总。

使用 [批量入口](../scripts/build_paired_legal_corpus.py) 将第一研究点 `01_gen_seeds.sh` 的 CsmithEdge 调用和两个 `02` 的双编译器筛选封装到隔离目录，避免使用历史脚本的固定输出路径。直接调用第一研究点 `00_mutate_diversify_syntax.py --force-all` 及其 `diversify_syntax.py`，通过 [prepare_legal_corpus.py](../scripts/prepare_legal_corpus.py) 核验头文件和结构增长。生成参数复用阶段 7B 受限配置，随机种子来自预先冻结的 SHA-256 序列，按计划顺序取首批 500 对通过双侧检查、且源码去重的结果。生成收录不依赖 MR 结果。

使用 GCC 15.1.0、Clang 22.1.0，参数为 `-std=c11 -fsyntax-only -I <runtime> -pedantic-errors`。924 个原始尝试全部运行了双编译器检查，其中 418 个原始输入因严格配置被两款编译器拒绝，未送入扩充阶段。两款编译器均记录了 621 条不同指针类型比较诊断和 251 条指针符号性诊断，每个输入可能有多条。其余 506 个原始程序完成实际扩充，全部通过双编译器和 AST 准入。收录前 500 对，批次尾部另有 6 对合格但超出目标，单列留存回执。总计 **2,860 次实际语法检查**，其中收录 500 对贡献 2,000 次。两个阶段均保留完整诊断。严格检查验证这两款工具的前端接受情况，仍有语料形状的筛选偏差和运行期行为未验证的边界。

## 主文件 AST 与语义关系

每侧均单独统计 500 份源码。表格单元为 **含该项的文件数 / 数量**。AST 节点、类型层、直接绑定和图关系的分母独立。枚举显式初始化和 case 操作数均来自已经准入的 AST，本轮未额外运行通用整数常量表达式求值器。

| 项目 | 原始侧 | 扩充侧 |
| --- | ---: | ---: |
| 全部 AST 节点 | 500 / 1,028,811 | 500 / 1,114,413 |
| 函数定义 | 500 / 2,494 | 500 / 2,494 |
| 变量声明 | 500 / 46,119 | 500 / 48,119 |
| 形参声明 | 500 / 9,850 | 500 / 9,850 |
| 定长数组类型层（变量） | 431 / 12,894 | 431 / 12,894 |
| 指针类型层（变量） | 436 / 25,069 | 436 / 25,069 |
| 结构体定义 | 178 / 323 | 178 / 323 |
| 联合体定义 | 176 / 335 | 176 / 335 |
| 数组下标 | 500 / 34,499 | 500 / 34,499 |
| 下标到基底的图关系 | 500 / 34,499 | 500 / 34,499 |
| 直接声明引用 | 500 / 177,470 | 500 / 181,434 |
| 实参到形参关系 | 500 / 53,332 | 500 / 53,332 |
| typedef 声明 | 0 / 0 | 500 / 3,500 |
| 主文件 typedef 引用 | 0 / 0 | 500 / 2,000 |
| enum 声明 | 0 / 0 | 500 / 1,000 |
| 枚举常量声明 | 0 / 0 | 500 / 3,000 |
| 枚举显式常量初始化 | 0 / 0 | 500 / 3,000 |
| 主文件枚举常量引用 | 0 / 0 | 500 / 500 |
| switch | 0 / 0 | 500 / 500 |
| case | 0 / 0 | 500 / 1,000 |
| default | 0 / 0 | 500 / 500 |
| while | 0 / 0 | 500 / 1,000 |
| do-while | 0 / 0 | 500 / 2,000 |
| 绑定到主文件标号的 goto | 153 / 253 | 153 / 253 |

## 27 条 MR 的只读静态结果

两侧共 1,000 份源码按同一关系定义、节点身份检查、限定类型和语义证明计数。每侧列出 **关系数 / 位置数 / 合格位置数 / 合格种子数**。关系和位置可一对多。同一真实位置只有通过现有规则前置条件才计入合格。逐节点检查只推导编辑范围与语义必要条件，未渲染、保存或编译任何非法变体。

| 规则 | 原始侧 | 扩充侧 | 两侧均有合格位置的配对数 | 扩充侧主要首次拒绝原因 |
| --- | ---: | ---: | ---: | --- |
| V2-01 | 20,237 / 6,050 / 872 / 303 | 20,237 / 6,050 / 872 / 303 | 303 | `LEGACY_ARRAY_SHAPE_RESTRICTION` 4,708；`EXTENDED_OR_ADDRESS_USE` 470 |
| V2-02 | 13,028 / 13,028 / 0 / 0 | 13,028 / 13,028 / 0 / 0 | 0 | `DIRECT_RETURN_CONTEXT_REQUIRED` 12,630；`SHARED_OR_NONLOCAL_DECLARATION` 152；`POINTER_HAS_OTHER_USES` 127 |
| V2-03 | 257 / 224 / 0 / 0 | 257 / 224 / 0 / 0 | 0 | `SINGLE_FIXED_DIRECT_ARGUMENT_REQUIRED` 197；`REFERENCE_IDENTITY_UNPROVED` 19；`SHARED_OR_NONLOCAL_DECLARATION` 5 |
| V2-04 | 290 / 290 / 0 / 0 | 290 / 290 / 0 / 0 | 0 | `REFERENCE_IDENTITY_UNPROVED` 254；`DIRECT_DISTINCT_PLAIN_RECORD_OBJECTS_REQUIRED` 19；`PRIVATE_ASSIGNMENT_BODY_UNPROVED` 13 |
| V2-05 | 539 / 539 / 0 / 0 | 539 / 539 / 0 / 0 | 0 | `ISOLATED_UNSIGNED_BITFIELD_REQUIRED` 539 |
| V2-06 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-07 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-08 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-09 | 1,990 / 1,990 / 0 / 0 | 1,990 / 1,990 / 0 / 0 | 0 | `LAST_SIMPLE_ARGUMENT_REQUIRED` 1,159；`NO_ARGUMENT_TO_REMOVE` 500；`SOLE_SIMPLE_ARGUMENT_REQUIRED` 331 |
| V2-10 | 356 / 356 / 0 / 0 | 356 / 356 / 0 / 0 | 0 | `SHARED_OR_NONLOCAL_DECLARATION` 148；`REFERENCE_IDENTITY_UNPROVED` 103；`RETURN_SCOPE_HAS_INTERVENING_EFFECTS` 60 |
| V2-11 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-12 | 1,073 / 1,073 / 0 / 0 | 1,073 / 1,073 / 0 / 0 | 0 | `UNIQUE_UNSIGNED_ORDINARY_FIELD_REQUIRED` 1,072；`SIMPLE_UNSIGNED_FIELD_REQUIRED` 1 |
| V2-13 | 253 / 253 / 0 / 0 | 253 / 253 / 0 / 0 | 0 | `SAME_BLOCK_GOTO_LABEL_REQUIRED` 253 |
| V2-14 | 0 / 0 / 0 / 0 | 500 / 500 / 0 / 0 | 0 | `PROMOTED_INT_SWITCH_REQUIRED` 500 |
| V2-15 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-16 | 178 / 178 / 0 / 0 | 178 / 178 / 0 / 0 | 0 | `COMPLETE_RECORD_ELEMENT_WITHOUT_INITIALIZER_REQUIRED` 133；`FILE_SCOPE_FIXED_ARRAY_REQUIRED` 45 |
| V2-17 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-18 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-19 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-20 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-21 | 2,166 / 2,166 / 0 / 0 | 2,166 / 2,166 / 0 / 0 | 0 | `FIXED_INT_ARRAY_REQUIRED` 2,060；`BOUND_AND_INITIALIZER_REQUIRED` 106 |
| V2-22 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-23 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V2-24 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V3-01 | 253 / 253 / 0 / 0 | 253 / 253 / 0 / 0 | 0 | `SAME_BLOCK_GOTO_AND_LABEL_REQUIRED` 253 |
| V3-02 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |
| V3-03 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 | 未观测到相关结构 |

- 扩充增加 85,602 个 AST 节点，全部 500 份扩充程序都新增 typedef、enum 和 switch。主文件 typedef 直接引用增加 2,000 处，枚举常量直接引用增加 500 处。函数定义、定长数组和指针类型层、数组下标及原有 goto 的总数保持一致。
- 可观测相关结构从 12 条规则增加到 13 条。唯一增加的是 V2-14 的 500 处成对 case 位置。扩充模板的 switch 控制对象为 `unsigned int`，V2-14 当前的独立证明实现要求 `int`，全部以 `PROMOTED_INT_SWITCH_REQUIRED` 拒绝。新增枚举常量引用并未出现在已有规则要求的数组界、case 标签或文件静态初始化器位置。
- 两侧均只有 V2-01 通过完整静态前置检查，各有 872/6,050 个位置（14.41%），位于同一批 303/500 个种子（60.6%）。扩充得到的结构覆盖有实际增长，现有规则的合格种子集合保持相同。上述结果限于当前合法扩充模式、严格准入的生成配置及既有规则支持域。

独立解包核对了 1,000 个归档成员的字节与词元哈希、500 个配对随机种子、每个入选程序的 GCC 与 Clang 回执以及 27 条规则逐源码的位置计数恒等式。归档 SHA-256 为 `45433e1a771480c81ae5f649f863cbee9caaf16656f4de60c4b60458210caf05`。原 500 份冻结种子的 SHA-256 全部与旧分区一致。第一研究点、历史语料、MR V3 与 Oracle 没有变更。

可直接解包，构建命令使用独立的新输出路径。

```bash
destination=$(mktemp -d)
tar -xzf second_point/evidence/paired_legal_corpus/sources.tar.gz -C "$destination"
PYTHONPATH=second_point/src python3 second_point/scripts/build_paired_legal_corpus.py /tmp/paired-legal-corpus-rebuild --workers 5
```
