# 第二研究点基础工程收尾

## 合法扩充与运行合同

[正式入口](../scripts/prepare_legal_corpus.py)现可选 force-all、c11-relations 或 combined，默认 force-all 保持原入口。combined 采用固定顺序 force-all → c11-relations。两个阶段都需要通过 GCC 和 Clang 的严格 C11 检查、文件身份和 AST 关系核验。发布前在目标目录再次核对头文件读集并双端准入。任一阶段失败即返回失败阶段及原回执，目标 P0 保持未发布。组合条件是两个模式支持范围的交集，源代码随附的局部头文件如果不能在暂存或发布目录一致解析，组合入口会保守拒绝。

先冻结两份正对照和一份合法负对照。正对照包含文件对象和函数局部同名遮蔽，以及 volatile typedef 对象。两个单独模式都通过，每个组合模式各执行两次且产物字节一致。负对照只有记录对象，force-all 通过，c11-relations 因缺少受支持的文件作用域整数定义而拒绝。每次发布前均核对原文件未变化。两阶段沿用原 AST 类型、声明身份、作用域、引用投影证明，合法性依据限于前端约束和已建模关系。面板实际 62 次合法侧编译调用，无非法变体或旧语料扫描。[固定合法面板与运行回执](../evidence/mr_foundation_close/legal_pipelines.json.gz)

| 模式 | 每份正对照实际增加 |
| --- | --- |
| force-all | 7 个 typedef、2 个枚举、6 个枚举常量、1 次枚举引用、1 个 switch、2 个 case、1 个 default、2 个 while、4 个 do/while，及 break/continue |
| c11-relations | 1 个枚举和常量、2 次枚举引用、1 个使用该常量作界的数组 typedef、1 条静态断言、1 个泛型选择、1 个记录复合字面量和 1 个对齐声明 |
| combined | 上述两套结构均出现。通过语义证据确认第二阶段仍绑定原文件作用域的 g_value 或 g_count，canonical 类型分别为 int、unsigned long；原有遮蔽、volatile 和 typedef 信息保留 |

这里的生产面板没有使用 MR 固定夹具。第二阶段是按实际输入对象追加关系，未证明程序全部运行期行为的等价性。

## 第一研究点公开历史案例

用 EIDETIC 论文表 III 锁定标为 Confirmed 的 7 个报告，核对 LLVM 工单及 GCC Bugzilla 公开元数据和评论。两个 GCC 报告 123232、123395 都指向固定为 FIXED 的 PR106416，归并后有 6 个公开关联组。其中 3 组具有可核实的上游确认或修复，涵盖重复 default 定位、同一未定义标签多次使用的定位，以及 GCC 整型转换严重性策略。此处的确认对象以工单原文为准。报告没有变成新诊断观测。[逐项机器可读评价及原证据索引](../evidence/mr_foundation_close/public_eidetic_cases.json)

| 公开条目 | 上游状态与已存现象 | C11 依据及现有 Oracle 的阻塞 |
| --- | --- | --- |
| [Clang 171283](https://github.com/llvm/llvm-project/issues/171283) | question。报告称运行期动态数组越界时无预期消息，公开讨论涉及 ASan 与是否应提前警告。无绑定的完整空流。 | §§6.5.2.1、6.5.6 的运行期越界与 V2-01 的下标操作数类型是不同关系；该报告没有证明 §5.1.1.3 的编译期义务。 |
| [Clang 179454](https://github.com/llvm/llvm-project/issues/179454) | question。原贴提供近似的多级指针限定符 warning，开发者说明了兼容性和严格选项策略。 | §§6.5.16.1、6.7.6.1 支持检验嵌套指针兼容性。该赋值超出记录实参及聚合赋值模型；warning 本身可以满足最低诊断义务。 |
| [Clang 180429](https://github.com/llvm/llvm-project/issues/180429#issuecomment-3868803391) | 有 confirmed 标签和公开确认。报告主诊断指向第一个 default，缺可独立绑定的 C11 版本及原始双侧回执。 | §6.8.4.2p3 的 default 唯一性可判，V2-14 处理 case 值碰撞。标准没有为这类状况规定唯一主坐标。 |
| [GCC 123232](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123232) | 重复到已修复 PR106416。报告描述 GCC 13.1 的整型转换 warning 及抑制捕获。 | 按 §§6.5.2.2p2、6.5.16.1，样例是 printf 固定格式形参收到整型；V2-09 的实参数量模型无法评价。 |
| [GCC 123395](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123395) | 同一重复根因。报告有 GCC 5:16 warning、退出 0 及 Clang error 的片段。开发者指出 GCC 14 已改变默认严重度。 | §§6.7.9p11、6.5.16.1 可证无显式转换的指针到整型初始化违反约束。V2-17 与 V2-21 检查其他初始化关系。 |
| [GCC 123928](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123928) | UNCONFIRMED。报告描述 main 签名的 GCC warning 和 Clang error，缺完整回执。 | §5.1.2.2.1p1 允许实现定义的 main 形式。现有合同没有实现约定和 main 签名模型。 |
| [GCC 124017](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=124017#c1) | NEW、已确认定位改进，类别为 enhancement。原报告列出 13:5 的 error，开发者未规定应诊断首次、末次或全部引用。 | §6.8.6.1p1 要求同一函数中存在标签；V3-01 要求唯一直接引用。至少一条诊断的义务无法推出每个 goto 的定位。 |

这 7 条是独立于当前夹具的历史评价材料。能同时绑定原始回执、适用域及冻结 Oracle 的条目为 0，暂不可估计已知缺陷识别率；保留位置、严重性和标准义务的区分。上游 FIXED 及公开修复策略见 [GCC PR106416](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=106416) 和 [GCC 14 移植指南](https://gcc.gnu.org/gcc-14/porting_to.html#int-conversion)。标准条款见 [WG14 N1570](https://www.sigbus.info/n1570)。

## 盲审分母与使用方式

[原 114 条盲审工作簿](../evidence/mr_independent_diagnostic_review/MR_DIAGNOSTIC_BLIND_REVIEW.xlsx)和[原映射](../evidence/mr_independent_diagnostic_review/scoring_mapping.json)保持原样。评分器核对归档 SHA、回执指针、P0/P1 完整文件哈希，并按经过验证的共同前缀剥离载体，之后用 MR 编号与 P0/P1 片段字节身份归组。得到 **114 次诊断观测、57 对不同完整源码、27 组语义夹具**。其中 24 组各 4 次观测，3 组各 6 次。分组用于防止载体和重复编译给案例额外权重，未证明统计独立性。

继续报告单观测的类别、位置、内容准确率、Precision、Recall、F1 和弃权率。另按每组等权报告宏准确率与宏弃权率，以及具有人工确定标注的案例数。已用人工字段全空的工作簿运行评分，确定标签数均为 0，指标均为空。 [空白评分证据](../evidence/mr_foundation_close/unlabeled_scoring.json)

## 入口及记录约定

从仓库根目录运行。扩充使用 [环境配置](../config/environment.json)选择编译器、版本及运行时；显式随机 seed、生产模式、输入和目标路径。工作簿评分需要 openpyxl。

```bash
PYTHONPATH=second_point/src python3 second_point/scripts/prepare_legal_corpus.py \
  prepare /path/to/S.c /path/to/P0.c --seed 177 --mode combined \
  --config second_point/config/environment.json --record /path/to/admission.json
python3 second_point/scripts/mr_diagnostic_review.py score /path/to/已标注.xlsx
```

扩充 JSON 记录 input/candidate 源码 SHA、头文件读集、特征分布、真实准入命令与退出码、源码保持和绑定证据。combined 的 stages 依序记录中间身份与最终发布目录复核；日志中的临时路径只标识当次运行，关联以哈希和阶段为准。原诊断回执继续独立存放。引用诊断时保留源对哈希、编译器版本、实际命令、原始流、项目位置合同与人工标注来源。验证命令 [verify_legal_pipelines.py](../scripts/verify_legal_pipelines.py) 仅接受代码所列的三个合法输入，不调度 MR。

V2-10 的强制诊断义务、V2-18 的抑制捕获、既有内容 UNKNOWN 及位置差异保留证据边界。基础工程的可执行能力已验证；研究有效性仍需独立人工标签和可绑定的历史可评价材料。未重放旧诊断、运行 MR 固定 P1、扫描旧 500 对或修改人工字段。
