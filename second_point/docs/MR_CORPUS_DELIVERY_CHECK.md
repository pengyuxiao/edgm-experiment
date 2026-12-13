# 00 扩充与固定诊断验收

## 正式入口与固定对照

正式 00 入口是[第一研究点 CLI](../../scripts/00_mutate_diversify_syntax.py)，第二研究点通过 [prepare_legal_corpus.py](../scripts/prepare_legal_corpus.py)调用它。它插入全局及局部 typedef、枚举、switch、while 和 do/while。上轮的 27 个片段来自固定 MR 对照，在验收脚本内附加到种子。正式 00 命令不会生成这批片段。本轮将附加器移至[测试夹具模块](../tests/mr_v2/legal_fragment.py)，与生产入口共享 AST 投影，保留禁止片段跨界绑定的测试约束。

[生产保留检查](../src/edgm_second/legal_source_preservation.py)调用第一研究点既有插入规划函数重新核对 00 输出字节。它用插入映射比较原节点的 canonical 类型、父级作用域、声明位置和引用绑定，核对新声明是否复用既有身份，并验证新增 typedef 链、枚举引用与 switch 控制变量的绑定。保留双方严格 C11 准入及头文件依赖一致性检查。独立合法反例表明，新增一个同类型 typedef 重声明或引入合法遮蔽，仍会被保留检查拒绝。该检查依赖第一研究点当前插入规划接口，只证明输入字节和所记录 AST 关系的保留，未证明运行期行为等价。

## 三份事前选定的种子

选用冻结清单的零基索引 1、249、499。种子、扩充随机参数与后续固定规则在第一次编译前落盘。原始程序重生成后逐字节匹配归档；每份运行两遍 00，结果均匹配之前冻结的扩充版本。

| 固定归档种子 | CsmithEdge 随机种子 | 保留 AST 节点 | 新增关系 | 接入 MR |
| --- | ---: | ---: | --- | --- |
| pair_0003 | 2618529339 | 185 | 4 条 typedef 链边、1 条枚举引用、1 条 switch 控制绑定 | V2-16 |
| pair_0462 | 2704565842 | 3,170 | 4 条 typedef 链边、1 条枚举引用、1 条 switch 控制绑定 | V3-02 |
| pair_0913 | 2396261420 | 4,401 | 4 条 typedef 链边、1 条枚举引用、1 条 switch 控制绑定 | V2-09 |

三组固定对照的 6 次 P0 严格 C11 检查全部通过。新取得 6 次 P1 观测，类别和已明示内容均为 6/6，精确位置 5/6。Clang 的 V2-16 仍为精确位置合同差异。保存了前置 Oracle、命令和原始诊断。无新增已确认缺陷。

## 27 条固定对照的实现身份

[验收脚本](../scripts/verify_mr_corpus_delivery.py)在不编译 P1 的情况下，给 27 份合法固定输入统一加上两行源文，再用正式 discovery 和 prepare 入口验证目标 AST 身份。27 条均重建了相应的预期字节编辑，V2-10 仍保留诊断义务 UNKNOWN。[归档结果](../evidence/mr_corpus_delivery.json.gz)逐项提供实际调用模块、函数入口行、原偏移及换算后的偏移。

原测试确实使用了固定选点、合法控制文本、期望编辑字节及个别固定诊断坐标。它们用于指定或校验测试，不参与生产策略的结论推导。额外的两行测试覆盖了绝对偏移依赖，未证明所有相近语法形状都可用。正式实现仍有明确的形状限制，例如 V2-05 的隔离 unsigned 位域、V2-08 的有限泛型控制结构和 V2-21 的 VLA 界模型。支持域以原有逐规则验收为准。

## 108 条既有诊断复核

每条原始回执都有类别、精确位置、内容及技术原因记录。固定来源与原先判分文件未改动，两组固定样本分别计数。

| 维度 | 完整归因 |
| --- | --- |
| 类别 | 100 条 MATCH，0 条类别 MISMATCH。4 条 V2-10 为标准诊断义务未证，因此未建立可比较的类别预期。4 条 V2-18 在带 -w 的捕获里没有可见 error/fatal，证据不足以判断 ISO C 最低诊断义务是否满足。 |
| 位置 | 88 条精确 MATCH，8 条精确位置合同差异，4 条已解析坐标在现有见证范围外，4 条因义务未证没有位置模型，4 条未见诊断。范围外为 V2-23 和 V3-01 的 GCC 结果。合同差异属于项目归因政策，未重写冻结锚点。 |
| 内容 | 从 68 条 CORRECT 增至 88 条。20 条属于文字变体或等价类型拼写未识别。仍有 8 条的措辞不能独立建立被建模事实，4 条因见证归因范围不足保留 UNKNOWN，另有 4 条未建模、4 条不适用。 |

当前 [内容读取器](../src/edgm_second/mr_v3/additional_claims.py)补上有明确主张的受限文本形式，包含不完整数组元素、泛型关联兼容、VLA 初始化、函数指针 restrict、原子类型限定符和 register 对齐。泛型控制类型使用 C11 类型说明符规范化，能确认 long 与 long int 等价。无法解析的拼写和非穷尽事实的不同拼写仍弃权。旧归档重放显式选择原读取器，当前比较直接使用冻结事实和坐标。C11 §5.1.1.3 的最低义务与项目精确位置合同继续独立报告。[WG14 N1570](https://www.sigbus.info/n1570)

未解决事项集中在三类。V2-13 的通用 goto 文字及 V2-15、V2-20 的部分文字还缺少有把握的事实对象归因。V2-23、V3-01 的范围外诊断和 8 条项目位置差异需要在既有语义模型之外独立审查。V2-10 和 V2-18 各自缺少可靠的标准义务判定或无抑制的诊断捕获。没有生成独立人工标签或重跑原 54 个 P1。

## 复现

[原始回执分类、三个种子的两遍 00 记录、27 条实现身份和新集成验收](../evidence/mr_corpus_delivery.json.gz)均可离线复核。第一研究点、历史归档与盲审材料保留。定向回归 67 项通过，历史 62 条回执重放逐字节一致。

```bash
out=$(mktemp -d)
PYTHONPATH=.:second_point/src:second_point/tests python3 second_point/scripts/verify_mr_corpus_delivery.py --output "$out/results.json.gz"
PYTHONPATH=.:second_point/src:second_point/tests python3 second_point/scripts/verify_mr_corpus_delivery.py --replay second_point/evidence/mr_corpus_delivery.json.gz
```
