# Clang 23 与 LLVM main 诊断回归复核

2026-12-18 在 Ubuntu 24.04.4 LTS、Linux x86-64 上完成六次本地前端验证。两套 LLVM 官方软件包均使用临时目录中的隔离安装，target 为 `x86_64-pc-linux-gnu`。同时对同一组源码完成三次 Compiler Explorer 前端验证。 [LLVM 官方 23.1.8 发布](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.8) · [LLVM 官方 Ubuntu 软件包](https://apt.llvm.org/)

## 开发者反馈

- **#253780** 仍为 Open，报告的是 `test_prototype_tag.c` 的标签重定义。读完原工单及三条评论。EugeneZelenko 建议在 23 或 main 上重试，并指出 Compiler Explorer 可用于核验，维护范围限于最新发行分支。 [工单](https://github.com/llvm/llvm-project/issues/253780) · [开发者回复](https://github.com/llvm/llvm-project/issues/253780#issuecomment-7818423216)
- **#253790** 仍为 Open，报告的是 `test_atomic_member.c` 的原子成员初始化错误。读完原工单及两条评论。zwuis 要求用 clang-23 或 main 测试，并说明只维护最新发行分支。 [工单](https://github.com/llvm/llvm-project/issues/253790) · [开发者回复](https://github.com/llvm/llvm-project/issues/253790#issuecomment-7826831564)

两条开发者回复都是版本复测要求，尚无缺陷裁决。#253780 工单中粘贴的展示版省略了空白行，本轮以归档中实际产生 9:8 和 4:12 的 11 行文件为准。#253790 的示例标题误写文件名，复测使用其步骤和诊断所指的 `test_atomic_member.c`。 [Clang 22.1.0 历史记录](../FOLLOW_UP_COMMENTS.md)

## 实测版本

| 环境 | 实际构建 | 版本关系 |
| --- | --- | --- |
| Clang 23 | Ubuntu clang 23.1.8，`8bd1f7f0e77138b8a5a310dd1d74e74510aa32a3` | 2026-12-15 发布，查询时最新正式版。软件包版本的提交前缀与官方 tag 解引用结果一致。 |
| LLVM main | Ubuntu clang 24.0.0，`938f89e126589c09a48a35384633d9620ebb0af9` | 2026-12-17 的官方 main 软件包快照。查询时 main 顶端是 `18539b25f9dfca6337da29c5c02e61e93af42cf1`，比实测快照晚 228 个提交。该顶端提交未编译验证。 |
| Compiler Explorer | clang 24.0.0git，`db883809348f472bc5f16f29015581e4e2978af1`，target `x86_64-unknown-linux-gnu` | CE 的 2026-12-13 x86-64 trunk 构建。它早于本地 main 快照。分享链接会随 CE 的 trunk 更新，JSON 保存本次版本与原始响应。 |

[正式版提交](https://github.com/llvm/llvm-project/commit/8bd1f7f0e77138b8a5a310dd1d74e74510aa32a3) · [实测 main 提交](https://github.com/llvm/llvm-project/commit/938f89e126589c09a48a35384633d9620ebb0af9) · [main 提交比较](https://github.com/llvm/llvm-project/compare/938f89e126589c09a48a35384633d9620ebb0af9...18539b25f9dfca6337da29c5c02e61e93af42cf1)

## 实际结果

| 测试文件 | Clang 22.1.0 历史结果 | Clang 23.1.8 实际结果 | LLVM main 快照实际结果 | 行为变化 |
| --- | --- | --- | --- | --- |
| [test_typedef_callback.c](sources/test_typedef_callback.c) | 退出 1，2:15 error，1:15 note | 退出 1，同一 typedef 类型冲突，1 error、1 note | 退出 1，同一 typedef 类型冲突，1 error、1 note | stdout、stderr 和退出码均一致 |
| [test_atomic_member.c](sources/test_atomic_member.c) | 退出 1，5:35 error | 退出 1，同一 `illegal initializer type '_Atomic(int)'`，1 error | 退出 1，同一原子成员初始化错误，1 error | stdout、stderr 和退出码均一致 |
| [test_prototype_tag.c](sources/test_prototype_tag.c) | 退出 1，9:8 error，4:12 note | 退出 1，同一 `Node` 重定义及前定义附注，1 error、1 note | 退出 1，同一标签重定义及前定义附注，1 error、1 note | stdout、stderr 和退出码均一致 |

本地六次运行中 stdout 均为空，stderr 与归档逐字节相同，warning、fatal error 数均为 0。原始 `-w` 仅用于标签用例。每个文件的源码以原临时文件、历史 Markdown 代码块和 CE 短链源码三方核对，未作任何字符或空行变更。各编译调用沿用历史选项，只有驱动路径变化。完整版本、target、命令数组、退出码、诊断原文、统计和源码及软件包 SHA-256 见 [local_receipts.json](local_receipts.json)。

Compiler Explorer 在三例都报相同的主诊断，编译退出码均为 1。保留其 API 返回的编译选项、诊断行记录和 ANSI 原始文本。服务自身的驱动选项与本地不同。 [CE 原始回执](compiler_explorer_receipts.json) · [typedef 短链](https://godbolt.org/z/fxYMz11dc) · [原子成员短链](https://godbolt.org/z/7b5b9ehWo) · [标签短链](https://godbolt.org/z/741sjePM4)

[两份英文回复](REPLY_DRAFTS.md)分别标明 AI 草拟，供人工核验后提交。 [LLVM AI Tool Use Policy](https://llvm.org/docs/AIToolPolicy.html)
