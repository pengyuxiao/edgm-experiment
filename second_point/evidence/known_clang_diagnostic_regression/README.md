# 已公开 Clang 诊断问题的本地回归

2026-12-17 对三个公开原始样本完成 8 次前端检查。指定驱动实际报告 GCC 15.1.0 与 Clang 22.1.0，完整输出、命令数组、工作目录、源码 SHA-256、退出码、未截断 stdout/stderr 及诊断分级见 [receipts.json](receipts.json)。工单状态、标签及完整讨论链接见 [issue_index.json](issue_index.json)。三个工单均为 Open，均有 `confirmed` 和 `rejects-valid` 标签。核对 GitHub 原描述、全部讨论（分别 7／3／8 条）及时间线，未核实与这三个原样症状绑定的修复提交或 PR。标签和复现结果分别记录。

| Issue | GCC 15.1.0 | Clang 22.1.0 | C11 依据 |
| --- | --- | --- | --- |
| #39491 | NOT_REPRODUCED，0，无诊断 | REPRODUCED，1，目标 typedef error 在 4:16，另有 1 error 和 1 note | N1570 §§6.7p3、6.7.6p3、6.7.6.1p2、6.7.6.2p4/p6、6.7.6.3p12/p15 |
| #39272 | NOT_REPRODUCED，0。原参数无输出，去掉 `-w` 后 2 warning | REPRODUCED，1。原参数 11:8 error、5:12 note。去掉 `-w` 后目标不变，另有 1 warning 和 1 error | §§6.2.1p4/p7、6.7.2.3p4–p6 |
| #28814 | NOT_REPRODUCED，0，无诊断 | REPRODUCED，1，1:40 error | §§6.7.2.4p2–p4、6.7.9p4/p11、7.17.2.1p1/p2，另见 DR 422、485 |

以上 `REPRODUCED` 表示同一公开源码的历史主诊断重现。所有本轮 stdout 为空、fatal error 数为 0。驱动统一加 `-fsyntax-only`，用 `LC_ALL=C` 捕获原始诊断。#39491 保留 `-Wall -Wextra -std=c11 -pedantic-errors`。#39272 保留原报告参数，并在同一源码上另作一次去掉 `-w` 的双编译器观测，用于保留 warning。#28814 原帖未列命令，本轮固定为 `-std=c11`，保留默认诊断。未显式增加 `-Werror`。Clang 自身把两次无原型 `main()` 诊断归入 `[-Werror,-Wstrict-prototypes]`，分别记录为额外诊断。§6.7.6.3p14 和 §6.11.6 区分定义中的空参数列表与该写法的过时地位。没有改写源程序以避开这两条消息。标准出处为 [WG14 N1570](https://www.sigbus.info/n1570)。

## #39491 · 原型数组的 typedef 重声明

最初记录为 2018 年 Clang trunk，Bugzilla 40144，未给出精确构建。报告预期两次相同写法的 typedef 应接受，实际报两个表面相同的类型不同。#39490 被标记为此问题的重复。Aaron Ballman 先基于 variably modified（VM）类型的解释认为拒绝合理，随后撤回该推断，认为参数里的 VM 派生不应使整个函数类型成为 VM，之后明确给出原例应接受的判断。最新讨论补充了兼容但写法不同的其他情形，未将其纳入本轮。§6.7p3 要求 typedef 重声明为同一且非 VM 类型。原例的两条函数类型声明返回 `void`，参数均为指向元素为 `int`、以 `[*]` 表示未指定大小 VLA 的指针。原型允许这种数组记法，现有函数和指针兼容规则支持兼容，但“同一”与“兼容”的区别不能由类型打印相同推出。作为历史症状的独立回归样本可以纳入。严格 C11 自动金标仍需明确采用的标准解释，WG14 #1013 留有相近的措辞问题。 [原样源码](39491/prog.c) · [官方工单](https://github.com/llvm/llvm-project/issues/39491) · [修正后的维护者判断](https://github.com/llvm/llvm-project/issues/39491#issuecomment-1598678521) · [WG14 #1013](https://open-std.org/JTC1/SC22/WG14/issues/c23/issue1013.html)

## #39272 · 原型作用域标签

最初记录为 2018 年 Clang trunk，Bugzilla 39925，未给出精确构建。原报告预期合法接受，实际报 `redefinition of 'T'`。Aaron Ballman 确认 Clang 16.0.0 仍复现，并将声明合并列为可能原因。第 1 行的前向声明与第 11 行的定义处于文件作用域，属于同一标签，第 5 行的带成员定义则声明了原型作用域内的另一个标签，该作用域在函数声明符末端结束。11:8 的错误将 5:12 错误归为先前定义。原参数下只有这一条主错误，故适合作为第二研究点独立合法性、标签归属和误拒评价的正例。位置原文可核验主附注分别指了什么，不据此设置标准强制坐标。 [原样源码](39272/prog.c) · [官方工单](https://github.com/llvm/llvm-project/issues/39272) · [维护者复现](https://github.com/llvm/llvm-project/issues/39272#issuecomment-1598895877)

## #28814 · 原子标量的显式初始化

最初记录为 2016 年 Clang 3.7，Bugzilla 28440。报告预期接受，原诊断在 1:40 称原子类型初始化非法。Aaron Ballman 将问题指向 `InitListChecker` 没有恰当处理原子类型，2026 年又确认 Clang 22 仍存在该问题。讨论中的 C17 赋值表达式、C23 空初始化器及其他关联票据不属于本轮样本。完整原始 Gist 包含 `int main(void)` 和空函数体，旧项目归档只保存了诊断涉及的第一行。本轮原封不动使用 Gist 四行，未沿用旧截短例。 [原样源码](28814/main.c) · [固定 Gist 版本](https://gist.github.com/clockley/eb42964003a2e4fe6de97d5b192d61d3/043cb4e47d9866e59f54548b8d26d41124906ff9) · [官方工单](https://github.com/llvm/llvm-project/issues/28814) · [维护者分析](https://github.com/llvm/llvm-project/issues/28814#issuecomment-1516635580) · [Clang 22 回复](https://github.com/llvm/llvm-project/issues/28814#issuecomment-3885110008)

这是静态存储期对象，底层为 `unsigned long long`，初始化仅包含整数常量 `0`。§6.7.9p4 的常量要求满足，p11 支持用可含花括号的单表达式初始化标量。须结合原子说明符与库初始化规则阅读。C11 §7.17.2.1p2 对未用宏显式初始化的自动对象以及静态或线程存储对象的默认初始化分别作规定。WG14 DR 422 又讨论获得已知原子初值的宏要求，DR 485 记录后续措辞方向。二者涉及对象初始状态和可移植保证。这里实测只判断前端对显式花括号初始化的接受及诊断，未读取对象或验证原子表示。可作为上游确认的初始化前端诊断回归样本；若金标要求只以 C11 文本证明无条件合法性，保留规范解释边界。 [WG14 DR 422、485](https://www.open-std.org/JTC1/SC22/WG14/issues/c11c17/log.html)

## 历史归档与计数

三例均在 [8A 案例库](../stage8a/historical_bug_catalog.md)登记。#39491 与 #39272 有 [8A 实际回执](../stage8a/reproduction/)，#39272 与 #28814（截短版）另有[后续配置观测](../c11_followup/text_receipts.json)和[历史解释](../../docs/C11_FOLLOWUP_EVIDENCE_ACCEPTANCE.md)。因此当前结果为 **3 个历史症状复现，0 个新发现**。三个案例均可保存为外部历史回归，直接作为标准独立正例优先选 #39272。#39491 与 #28814 可作有上游依据的回归材料，按不同标准证据等级处理。已有 Oracle 自动识别能力与独立标签均未在本轮计量。既有历史证据和任务外工作区改动保持原样。
