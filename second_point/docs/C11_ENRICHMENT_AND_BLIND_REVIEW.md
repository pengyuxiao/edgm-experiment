# 独立 C11 合法扩充与诊断盲审

## 生产入口与边界

第一研究点 00 的实际生成能力覆盖全局和局部 typedef 链、枚举及值引用、switch/case、while 和 do/while；原有 goto/label 是输入保留项。上轮放在测试夹具里的 27 个语义片段仍由固定验收入口使用。它们不参与生产覆盖统计。[第一研究点 00 实现](../../src/edgm/mutators/diversify_syntax.py) · [固定片段暂存器](../tests/mr_v2/legal_fragment.py)

[第二研究点正式入口](../scripts/prepare_legal_corpus.py)新增可选的 c11-relations 模式。默认 force-all 继续调用原 00。新模式从主文件 AST 取得已定义的文件作用域整数对象，追加与该真实声明绑定的 C11 结构。它验证枚举 ICE、静态断言、使用该枚举作界的数组 typedef、控制表达式绑定到原对象的泛型选择、结构体复合字面量和对象对齐。检查范围包括新声明的身份与作用域、原程序的字节前缀和 AST 引用投影、头文件读集以及 GCC/Clang 严格 C11 前端准入。已支持的 canonical 类型为 int、unsigned int、long、unsigned long。该入口不创建 MR 动作。现有证据只覆盖这些新增结构，不代表所有 C11 特征或运行期等价。[生产实现](../src/edgm_second/legal_c11_enrichment.py)

| 预定合法输入 | 生产绑定 | 准入及重复性 |
| --- | --- | --- |
| 文件作用域 int 与函数局部同名对象 | 文件作用域 value，int | 两次通过，扩充源码和语义记录一致 |
| 使用 typedef 的 volatile 整数对象 | sample，unsigned long | 两次通过，扩充源码和语义记录一致 |
| 冻结 CsmithEdge pair_0003 的原始源码 | g_5，unsigned int | 两次通过，扩充源码和语义记录一致 |
| 只有记录对象的合法程序 | 无此模式支持的对象 | 原程序通过准入，模式拒绝，未发布扩充文件 |

最终面板共 26 次合法侧编译调用，未编译任何 MR P1，也未扫描旧 500 对归档。可复验的输入、输出、随机种子和完整准入回执见 [合法面板证据](../evidence/mr_independent_diagnostic_review/legal_c11_enrichment.json.gz)。

## 人工盲审与评分

[打开盲审工作簿](../evidence/mr_independent_diagnostic_review/MR_DIAGNOSTIC_BLIND_REVIEW.xlsx)，在「标注」表点击每一行的「打开样本」。114 行由 108 条既有观测和 6 条后续观测组成。每行含完整 P0/P1、C11 阅读条款、原始命令和诊断、修改区间、编译器原始行列及可换算的物理字节坐标。自动判分、冻结期望及交叉映射不在工作簿内。所有人工字段通过校验，均为空。来自同一配对的不同载体或编译器观测保留分行，后续统计不得把 114 行视为 114 个独立语义机制。

另存标注工作簿后，使用单独的[评分映射](../evidence/mr_independent_diagnostic_review/scoring_mapping.json)。以「错误」为正类。类别、位置和内容分别报告准确率、Precision、Recall、F1 及自动弃权率。二分类指标的主分母限定为人工与自动均能确定的观测；另列将错误样本上的弃权计入的召回率。未标注、未表达和不适用单独记录。项目位置合同差异在评分映射中作为机器负面判定参与位置对照；人工可按语义证据接受另一个精确归因点，分歧须记录其依据。以空白工作簿实测，三个维度人工确定标签均为 0，准确率、Precision、Recall、F1、弃权率全部不可估计。

从仓库根目录执行，Python 环境需要已有依赖 openpyxl。

```bash
python3 second_point/scripts/mr_diagnostic_review.py score /path/to/已标注.xlsx
```

## 遗留诊断证据

- **V2-10。** 独立 P1 返回的是与函数声明结果不兼容的结构体。C11 §6.8.6.4p1 的明列约束涉及 void 与有无返回表达式，p3 在 Semantics 中规定返回值按赋值转换。§6.5.16.1p1 可用于识别结构体赋值的类型不相容，但本例没有实写赋值表达式。现有证据没有证明如何由 p3 把该约束转移成 §5.1.1.3 的强制诊断触发条件。四份真实回执均拒绝并输出不兼容返回的诊断，标准义务继续为 UNKNOWN。[WG14 N1570 §§5.1.1.3、6.5.16.1、6.8.6.4](https://www.sigbus.info/n1570#6.8.6.4)
- **V2-18。** 正常数界的必要条件来自 §6.7.6.2p1。四份 P1 命令都含 -w，退出码均为 0，stdout 与 stderr 均为空。GCC 将零长度数组记录为 GNU 扩展，Clang 也记录相应扩展诊断。这些说明不能证明某条已存回执在无抑制配置下会实际发出何种诊断。保留项目 error/fatal 未观察到及 ISO 最低诊断义务履行状态 UNKNOWN。[WG14 N1570 §6.7.6.2](https://www.sigbus.info/n1570#6.7.6.2) · [GCC 零长度数组](https://gcc.gnu.org/onlinedocs/gcc/Zero-Length.html) · [GCC -w](https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html) · [Clang 扩展诊断](https://clang.llvm.org/docs/DiagnosticsReference.html#wzero-length-array)
- **12 条内容 UNKNOWN。** 下表每行代表两种载体、同一编译器。原始措辞可供人工进一步归因，未改写旧判。

| 规则及编译器 | 保留 UNKNOWN 的理由 |
| --- | --- |
| V2-13 Clang | 主诊断只说跳转不可达指定标签；附注明确提到绕过 VLA 初始化。附注是相关证据，现有主诊断读取器未将它与原主诊断及目标作用域联合归因。 |
| V2-15 Clang | 有明确的 ICE 否定措辞和目标坐标，但句子只说 expression。人工可结合 case 操作数验证主语，现有文字模型没有绑定该角色。 |
| V2-20 GCC、Clang | 消息分别指未定义记录类型或不完整类型变量。结合复合字面量可以复核，但原文没有直接指出该记录是复合字面量的类型。这两款各计两条。 |
| V2-23 GCC、V3-01 GCC | 精确坐标分别落在函数或声明开头，超出当前见证区间。V2-23 的 restrict 文本未显式确认被指类型；V3-01 报出了标签名，但现有规则没有跨到函数入口为该主张归因。这两组各计两条。 |

8 条位置合同差异来自四个编译器/规则组合，每组在独立及追加载体各一次。独立载体上，V2-16 Clang 实际 2:17，合同 2:8/2:10；V2-20 GCC 实际 2:33，合同 2:23/2:31；V2-21 Clang 实际 1:54，合同 1:52/1:59；V2-23 Clang 实际 2:10，合同 2:7/2:12/2:21。追加载体各位置的物理坐标记录在盲审样本及原回执中。它们是不同精确归因点，不能依项目合同差异确认编译器缺陷。统计仍为 0 个新确认缺陷。 [诊断分类证据](../evidence/mr_corpus_delivery.json.gz)

新生产模式和评分器通过 13 项定向检查。没有重新编译 MR 固定样本、重放历史诊断判定、扫描 500 对归档或自动填入人工标签。第一研究点及原冻结证据保留。
