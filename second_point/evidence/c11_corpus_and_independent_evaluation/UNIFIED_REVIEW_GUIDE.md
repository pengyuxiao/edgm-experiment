# C11 统一盲审说明

请从仓库根目录取得 [统一盲审 CSV](unified_blind_review.csv)，在副本上填写。按 `object_id` 分组审阅同一源码对象，只需阅读一次源码。每个 `observation_id` 是需要分别核实的一种编译器版本与消息。同一对象在不同版本的措辞、主定位或附注可能不同。

先按 `source_path` 打开完整源码并核对 `source_sha256`。表内摘录供定位，`raw_diagnostic` 保留原始换行和附注。以独立规则说明判断依据，可从 [WG14 N1570](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) 的相应条款着手。证据不足时使用 UNKNOWN，并具体说明缺少哪个类型、目标、规则或定位信息。

| 维度 | 填写项 | 审核内容 |
|---|---|---|
| 类别 | `category_label`、`independent_category` | 用标准约束描述独立识别的错误类别，判断消息是否符合该类别 |
| 精确位置 | `position_label`、`independent_line_column` | 给出所用语义对象的物理行列及可接受的精确锚点，说明文本 caret 落在何处。无法确定稳定锚点时写 UNKNOWN，不放宽行列 |
| 内容 | `content_label` | 分别核对类型、值、声明身份及约束等实际陈述，必要时在理由中逐项列出 |

三项 `*_label` 可用 CORRECT、INCORRECT、UNKNOWN；诊断没有陈述所问的内容事实时，`content_label` 可填 NOT_EXPRESSED。在 `rationale` 分项写明独立理由和依据，`reviewer` 填真实审核身份，`disagreement` 供后续复核分歧。请保留标识、命令、诊断和源码字段。两位审核员各用同一初始 CSV 的独立副本，签署后再对照。

位置评价是研究合同，标准的诊断义务不会自动确定一个唯一 caret。接受控制、合成记录、公开案例的既有标注和自动预测均不在盲审诊断表中。历史导入工具对应旧表字段及行号，本表使用三个独立维度，请以本表副本提交，保留原始历史表。
