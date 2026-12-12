# 诊断判定修复与 EIDETIC 离线回归

## 回执重放

在仓库根目录执行 `PYTHONPATH=second_point/src python3 second_point/scripts/replay_mr_v2_diagnostic_quality.py`。输出与 [replay.json](replay.json) 一致。重放核对事前计划和变体哈希，使用已存档的诊断，新增编译 0 次。旧解析规则及 `inspect_observation` 保留给冻结回放。当前自动判定使用版本 v2。

| 32 份固定 P1 回执 | 结果 |
|---|---|
| 综合 | 22 MATCH、8 MISMATCH、2 UNKNOWN |
| 类别 | 28 匹配、2 未设可判 Oracle、2 无可见 error/fatal |
| 精确位置 | 22 匹配、6 差异、2 未设可判 Oracle、2 无可见 error/fatal |
| 内容 | 4 CORRECT、26 NOT_MODELED、2 无可评价诊断 |
| ISO C 最低诊断义务 | 28 观察到诊断、4 UNKNOWN |

两份综合 UNKNOWN 均为 V2-10（强制义务未证实）。V2-09 GCC 与 Clang 明示的数量均可独立核验，Clang 仍有位置差异。V2-14 的 GCC 诊断只表明 case 重复，具体数值保留 NOT_EXPRESSED。另 16 份较早变体回执仍为 13 MATCH、2 MISMATCH、1 UNKNOWN。所有匹配与差异是项目会计结果，均没有独立正确/缺陷标签。

24 条规则均有受限源码场景和固定配对证据。在其事前证明范围内，10 条有可用于内容核验的事实模型（V2-01 至 V2-09、V2-14），14 条当前内容判定为未建模。V2-09 的形参与实参数量和 V2-14 的重复 case 转换值来自预存语义事实。词句模板只提取实际诊断的明示陈述。其余规则保留基础类别和精确位置评价，V2-10 不具有已证强制诊断义务。规范诊断范围与逐条事实见 JSON 的 `rule_content_coverage`。ISO C 的最低义务与项目的严重性、类别和坐标合同分别记录。[WG14 N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)

## EIDETIC 标注来源与共同分母

候选正例来自本地 EIDETIC 论文《Detecting Error Diagnostic Defects in C Compiler via Invalid Program Mutation》第 9 页表 III 的七条 Confirmed 记录。核读版本 PDF SHA-256 为 `c20c9f81de80b6a32c03a6ad1a400369fdf9a11525f18ea669a871267c4b0672`。表中的确认标签仅作来源记录。下列 C11 理由与 MR 适用判断从条款与实现范围推导，未将缺陷标签传给判定器。

| 论文记录 | 事前可用的独立依据及当前覆盖 | 回归资格与阻塞 |
|---|---|---|
| [Clang 171283](https://github.com/llvm/llvm-project/issues/171283) | 动态分配对象的运行期越界，V2-01 只处理下标操作数不再满足数组或指针类型约束 | 超出 MR 及 C11 强制诊断范围。公开工单标为 question |
| [Clang 179454](https://github.com/llvm/llvm-project/issues/179454) | §6.5.16.1 的嵌套指针赋值兼容约束。V2-03 限于直接原型的记录实参，V2-04 针对聚合可修改性 | 可推导约束，不推出必须报 error。超出当前 MR。工单标为 question，给出的输出是近似措辞 |
| [Clang 180429](https://github.com/llvm/llvm-project/issues/180429) | §6.8.4.2p3 约束 switch 的 default 唯一性。V2-14 只分析整数 case 转换值 | 上游有 confirmed 标签。共享条款但缺 default 语义模型、类别及归因 Oracle。报告描述了主位置，未取得同输入的双侧完整回执 |
| [GCC 123232](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123232) | 论文条目涉及 printf 格式类型与不可抑制的诊断。V2-09 限于非可变参数固定原型的实参个数 | 超出 MR。没有可绑定的回执，Bugzilla 未能读取正文 |
| [GCC 123395](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123395) | §6.7.9p11 和 §6.5.16.1p1 支持检查无显式转换的指针到整数初始化。现有初始化规则处理常量性和 VLA 等其他约束 | 超出 MR。GCC 邮件归档有警告与 Clang 拒绝的片段，首帖状态为 UNCONFIRMED，缺完整配对回执或独立负标签。[GCC Bugs 邮件归档](https://www.mail-archive.com/gcc-bugs%40gcc.gnu.org/msg890839.html) |
| [GCC 123928](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=123928) | 论文条目涉及宿主环境的 main 声明及警告配置。§5.1.2.2.1 留有实现定义形式。V2-23 针对 restrict 对象指针规则 | 超出 MR。缺具体实现约定、完整输入及回执，Bugzilla 未能读取正文 |
| [GCC 124017](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=124017) | §6.8.6.1 要求标签在相同函数中存在。V2-13 的 goto 分析要求真实目标，处理进入变长修改类型的作用域 | GCC 邮件归档记录 NEW / Ever confirmed。超出 MR。标准最低义务不能决定重复引用应逐个定位，缺可绑定的双侧完整回执。[GCC Bugs 邮件归档](https://www.mail-archive.com/search?f=1&l=gcc-bugs%40gcc.gnu.org&o=newest&q=date%3A20260207) |

以论文列出的 7 条为范围，现有 24 条 MR 对这七种实际机制的完整覆盖为 0/7，未取得可双法比较的独立标注正例。阶段 3 的八对 EIDETIC 存档用原差分函数重放，八对均一致。八对均缺独立 Oracle、可靠历史版本或源码与回执绑定以及正负人工标签，两个方法未将其用于计分。可读工单中的正常诊断片段不能替代满足同输入、版本及配置身份要求的独立签署负样本。阶段 13 留出集、统一盲审表及 MR V2 试点表也没有签署的独立判断。

因此，同一批双法可评价的标注集合为空。已知缺陷识别率、正确诊断误报率和各维度真实准确率均不可估计。固定 P1 的 2/32 综合 UNKNOWN 属于工程回放口径。相比按最早诊断行及对应行类别集合比较的 EIDETIC，独立 Oracle 能对单编译器的诊断与事前源码事实做精确检查，即使多个编译器给出同样错误的数量或描述也可标记矛盾。这个能力已由独立文本验证，真实缺陷上的增量收益暂无同分母证据。
