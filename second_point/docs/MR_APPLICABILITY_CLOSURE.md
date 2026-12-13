# 500 对合法语料的 MR 适用性修复闭环

以本地 `077114e6d1f217c5062de7adefd907f385319494` 为入场基准。对同一归档的 500 份原始 S.c 与 500 份合法扩充 P0.c 实际执行了两次全量只读检查。两轮均核验全部源码身份、使用冻结运行时及目标位宽模型、对全部 27 条规则逐源码扫描。得到的 1,000 份 AST 均可解析。逐文件比较确认，所有规则的原始节点数、语义关系数和候选位置数与冻结证据一致。

**本轮实际新增 V2-12 的静态适用位置。** 原始侧和扩充侧各新增 1 个位置，来自同一原始随机输入 pair_0822。原始侧静态合格规则从 1 条变为 2 条（V2-01、V2-12），覆盖种子从 303/500 变为 304/500。扩充侧从 2 条变为 3 条（V2-01、V2-12、V2-14），覆盖种子仍为 500/500。V2-01 与 V2-14 的合格位置集合保持一致。

077114e6 初次全量复验也给出了上一轮公共 AST 修复在这批语料上的实际效果。以最早的[500 对冻结统计](../evidence/paired_legal_corpus/comparison.json)为对照，扩充侧 V2-14 的 500 个位置由此前已验收的 unsigned switch 修复恢复。进一步对照[该次专项证据](../evidence/legal_relation_matching/results.json.gz)，其余适用性计数没有变化，因此未观察到上一轮带括号调用、sizeof 注释和坐标修复在此语料上新增合格位置。

## 发现、修复、独立验证和全量复验

| 工程问题 | 保留的证明及独立检查 | 同一语料复验 |
| --- | --- | --- |
| V2-12 对通过 canonical UINT 检查的 FieldDecl 再强制逐字写成 unsigned int，误拒真实 typedef。 | [V3 的 V2-12 入口](../src/edgm_second/mr_v3/integration.py) 允许等价说明符及单一真实 typedef 引用。核对 TYPE_REF、canonical typedef 声明、底层 UINT 与同一字段唯一成员引用。只选原字段名区间，保留主文件及分号检查。用合法对照确认 typedef、unsigned、int unsigned，带限定符、额外使用和共享多声明继续拒绝。 | 原始和扩充侧各 1 个新增，分别位于 pair_0822/S.c 的 183:26（字节 5929）和 pair_0822/P0.c 的 218:26（字节 7149）。两者均是同一原始随机输入中的 FieldDecl，在原类型路径上实际绑定 uint32_t→unsigned int。 |
| 公共宣告范围检查把合法的字段或声明尾部空白当成缺少分号。 | [分号定位](../src/edgm_second/mr_v2/fixed_shapes.py) 仅跳过 C 空白，再要求紧随的 token 为分号。逗号、多声明、其他 token 和未匹配的注释继续拒绝，不扩大源码身份范围。 | 独立合法样本恢复，未另外改变两侧语料的合格位置。 |
| V2-05 误将已核验的 Csmith include 节点计为额外翻译单元声明。 | [位域规则](../src/edgm_second/mr_v2/v2_05_bitfield_width.py) 只排除预处理 cursor，保留唯一隔离记录、底层类型、目标位宽和主文件范围。一个带已绑定运行时头的隔离结构通过，加入实际全局对象或移除位宽模型会拒绝。 | 原始与扩充侧各 539 个相关位域均仍缺当前要求的隔离声明形状。 |

类型同义词的依据是 N1570 §6.7.8p3。符合 §6.7.2.1p4–5 的 unsigned int 位域与 §6.5.3.2p1 的取址约束分开检查。这个证明局限于既有 V2-12 静态目标，未评价布局变化的运行期影响。[WG14 N1570](https://www.sigbus.info/n1570)

## 每条 MR 全量比较

每个单元为 **语义关系数 / 相关位置数 / 合格位置数 / 合格种子数**。左侧数值是 077114e6 的实际基线，箭头后的值来自工程修复后的全量复验。无箭头表示两轮逐规则汇总一致。首次拒绝原因完整保存在逐源码证据中，表中列出扩充侧主要原因。

| MR | 500 原始源码 | 500 扩充源码 | 扩充侧主要首次拒绝 |
| --- | ---: | ---: | --- |
| V2-01 | 20,237 / 6,050 / 872 / 303 | 20,237 / 6,050 / 872 / 303 | `LEGACY_ARRAY_SHAPE_RESTRICTION` 4,708；`EXTENDED_OR_ADDRESS_USE` 470 |
| V2-02 | 13,028 / 13,028 / 0 / 0 | 13,028 / 13,028 / 0 / 0 | `DIRECT_RETURN_CONTEXT_REQUIRED` 12,630；`SHARED_OR_NONLOCAL_DECLARATION` 152 |
| V2-03 | 257 / 224 / 0 / 0 | 257 / 224 / 0 / 0 | `SINGLE_FIXED_DIRECT_ARGUMENT_REQUIRED` 197；`REFERENCE_IDENTITY_UNPROVED` 19 |
| V2-04 | 290 / 290 / 0 / 0 | 290 / 290 / 0 / 0 | `REFERENCE_IDENTITY_UNPROVED` 254；`DIRECT_DISTINCT_PLAIN_RECORD_OBJECTS_REQUIRED` 19 |
| V2-05 | 539 / 539 / 0 / 0 | 539 / 539 / 0 / 0 | `ISOLATED_UNSIGNED_BITFIELD_REQUIRED` 539 |
| V2-06 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-07 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-08 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-09 | 1,990 / 1,990 / 0 / 0 | 1,990 / 1,990 / 0 / 0 | `LAST_SIMPLE_ARGUMENT_REQUIRED` 1,159；`NO_ARGUMENT_TO_REMOVE` 500 |
| V2-10 | 356 / 356 / 0 / 0 | 356 / 356 / 0 / 0 | `SHARED_OR_NONLOCAL_DECLARATION` 148；`REFERENCE_IDENTITY_UNPROVED` 103 |
| V2-11 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-12 | 1,073 / 1,073 / 0→1 / 0→1 | 1,073 / 1,073 / 0→1 / 0→1 | `UNIQUE_UNSIGNED_ORDINARY_FIELD_REQUIRED` 1,072 |
| V2-13 | 253 / 253 / 0 / 0 | 253 / 253 / 0 / 0 | `SAME_BLOCK_GOTO_LABEL_REQUIRED` 253 |
| V2-14 | 0 / 0 / 0 / 0 | 500 / 500 / 500 / 500 | 全部相关位置合格 |
| V2-15 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-16 | 178 / 178 / 0 / 0 | 178 / 178 / 0 / 0 | `COMPLETE_RECORD_ELEMENT_WITHOUT_INITIALIZER_REQUIRED` 133；`FILE_SCOPE_FIXED_ARRAY_REQUIRED` 45 |
| V2-17 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-18 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-19 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-20 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-21 | 2,166 / 2,166 / 0 / 0 | 2,166 / 2,166 / 0 / 0 | `FIXED_INT_ARRAY_REQUIRED` 2,060；`BOUND_AND_INITIALIZER_REQUIRED` 106 |
| V2-22 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-23 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V2-24 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V3-01 | 253 / 253 / 0 / 0 | 253 / 253 / 0 / 0 | `SAME_BLOCK_GOTO_AND_LABEL_REQUIRED` 253 |
| V3-02 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |
| V3-03 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 未探测到对应语义关系 |

保留的限制包括字段或声明实际受影响用点的闭合、记录类型身份、同一块内的特定 goto/VLA 关系、原型和实际参数证明。若本批没有枚举参与数组界、静态断言或 case，缺的是目标语义关系。已经出现的枚举、typedef 等节点不足以替代这些用点。V2-10 仍无强制诊断义务证明。其余具体规则边界见[源码核查](MR_SOURCE_INFRASTRUCTURE_AUDIT.md)。

## 验收证据与复现

- [基线汇总](../evidence/mr_applicability_closure/before_comparison.json) 和 [基线逐源码](../evidence/mr_applicability_closure/before_per_source.json.gz)
- [修复后汇总](../evidence/mr_applicability_closure/comparison.json) 和 [修复后逐源码](../evidence/mr_applicability_closure/per_source.json.gz)
- [独立合法对照](../tests/test_mr_applicability_closure.py) 和 [归档复验入口](../scripts/build_paired_legal_corpus.py)

两次全量扫描只读分析局部事实及计划范围，没有构造或编译非法变体。补充的 6 份合法对照通过 12 次 GCC/Clang 严格 C11 语法检查，39 项相关测试通过，历史 62 份诊断回执离线重放逐字节一致。第一研究点、冻结语料、Oracle、历史评分及用户已有工作区改动保持原样。新增位置证明的是局部静态适用性，没有产生真实诊断结果或缺陷证据。

从仓库根目录复验，输出地址应是尚不存在的目录。

```bash
out=$(mktemp -d)
PYTHONPATH=second_point/src python3 second_point/scripts/build_paired_legal_corpus.py \
  "$out/recheck" --replay-archive second_point/evidence/paired_legal_corpus --workers 5
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest test_mr_applicability_closure -v
```
