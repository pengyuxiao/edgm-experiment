# 第二研究点合法语料复用

## 第一研究点调用关系

核查 `scripts/` 中 88 个 Python 和 6 个 Bash 源文件，沿 Python 导入、子进程命令和目录数据流核对。脚本编号与执行次序独立。以下区分显式调用与由文件衔接的手工流水线。

| 环节 | 实际入口、调用与产物 |
| --- | --- |
| 原始生成 | [01_gen_seeds.sh](../../scripts/01_gen_seeds.sh) 从 `/dev/urandom` 取 uint32，调用 `src/csmithedge/csmith/build/src/csmith --seed`，将源码和种子元数据分别写到 `data/seeds/raw`、`data/seeds/meta`。当前脚本的输出名为 `seed_0001.c` 形式。历史本地文件另含随机种子后缀，文件头记录 `--safe-math`，因此脚本当前版本不足以证明历史完整执行命令。 |
| 原始入口筛选 | [02_filter_seeds.py](../../scripts/02_filter_seeds.py) 读取 `raw/*.c`，分别执行 GCC 和 Clang 的 `-std=c11 -I<runtime> -fsyntax-only`。两者退出 0 时复制到 `data/seeds/clean`。保留普通 warning，未持久化原始回执。 |
| 合法结构扩充 | [00_mutate_diversify_syntax.py](../../scripts/00_mutate_diversify_syntax.py) 为单输入、单输出 CLI，调用 [DiversifyConfig 与 diversify_syntax](../../src/edgm/mutators/diversify_syntax.py)。显式传入随机种子可复现。同系列脚本没有直接调用 01 或 02。历史目录 `diverse/diversify_syntax` 作为下一步的默认输入。 |
| 扩充后筛选 | [02_filter_diverse_seeds.py](../../scripts/02_filter_diverse_seeds.py) 调用 PATH 上的 GCC 和 Clang，使用与原始筛选相同的语法检查命令。两个退出码均为 0 才复制到 `diverse/clean_diversify_syntax`。支持输入、输出与 glob 参数，运行时路径历史代码写死。 |
| AST 探测 | [00_probe_lang_features.py](../../scripts/00_probe_lang_features.py) 调用 [parse_c_file](../../src/edgm/ast/parse.py) 和 [_is_from_main_file](../../src/edgm/ast/ast_utils.py)，默认读取 `clean`。它先对无文件位置的翻译单元根执行主文件筛选，导致早退，并向期望 `Path` 的 helper 传入字符串。已在一份有扩充内容的档案上复现空 `Counter`。`03_ast_smoketest.py` 和 `04_ast_nodes.py` 分别调用 `list_functions` 和 `collect_interesting_nodes`。 |
| 后续种子消费 | [65_next_seed.py](../../scripts/65_next_seed.py) 默认从已筛选扩充目录选取并更新游标，`85_chain_run_fixed_m.sh` 内联同类选种逻辑。 `92_corrected_eidetic.py` 使用显式种子或目录，比较模式核对已筛选扩充目录身份。上述入口不负责合法结构扩充。 |

完整的后续执行链按共享入口归并如下。编号为表中的实际脚本前缀，两种 31 及两种 86 分属不同文件。

| 路径 | 调用与文件衔接 |
| --- | --- |
| 独立策略 | `05–47`（含两个 31）、`54–59`、`66–69`、`71` 直接导入各自的 `edgm.mutators` 模块。42–47 使用 `src.edgm.mutators` 导入。总调度 [60_run_arm_one.py](../../scripts/60_run_arm_one.py) 从命名包装文件解析导入与函数，必要时走模块名和入口推断，随后直接调用。该路径的 `--require-error` 检查是下游非法样本筛选。 |
| 单步与链式调度 | `63_one_round.sh → 62、60、61`，`64_big_run.sh → 52、65、62、60、61`，`70_multi_mutate_one.py → 60`。`80_chain_big_run.sh → 52、65、62、70、81`，`85_chain_run_fixed_m.sh → 52、62、70、81`。`86_chain_run_rq4.sh → 52、88、65、87、70、90`，另引用本工作区不存在的 `53_reward_one_c_rq4.py`。`87` 的 TS 分支调用 `52`。 |
| 归档与奖励 | `62` 加载 `52_ts_state.py`。`61 → 72、53`，`81 → 53`，`53 → 72` 并使用既有嵌入与奖励模块。`82` 读取 81 写出的 reward JSON 更新归档。`50` 负责批处理嵌入，`51` 读取嵌入结果统计多样性。`88/90` 初始化或更新 RF 状态。`84、86_rq3_report_multi_vs_single.py、91` 消费已有实验数据。 |
| 诊断与分析 | `48_compile_diff_errors_norm.py` 读队列做 GCC/Clang 诊断差分，`49_review_inconsistent.py` 读取已有诊断归档。`83_compile_diff_opt_errors_norm.py` 读最终样本，做同一工具链的优化级别比较。这些脚本独立于 02 合法性筛选。 |
| 修订版 EIDETIC | `92_corrected_eidetic.py` 加载 `52`，调用 `70` 与 `53`，按其内部配置执行诊断比较。`93` 汇总 92 的运行目录，`94` 加载 `93` 进行策略对照。`95` 负责离线奖励计算，`96` 加载 `95` 做运行核对，`97` 加载 `95` 和 `52` 做离线基准。 |

## 实际结构与语料复用

扩充器在文件及块作用域插入 typedef 链、enum，在函数内插入枚举值引用、switch/case/default、while、do/while、break、continue。插入点由文本扫描筛选，部分表达式使用原程序词法识别到的全局标量或指针，其余使用常量、`sizeof`、`__LINE__` 等。仅满足生成器的词法条件不足以证明任意位置安全。 `--force-all` 找不到符合其函数排版模式的函数时可只插入文件作用域内容。[扩充实现](../../src/edgm/mutators/diversify_syntax.py)

**goto 与 label 来自 CsmithEdge 原生生成。** CsmithEdge 自己选择跳转目的语句并分配标签。合法扩充器未提供 goto、label 或 union 生成分支，原有这类节点继续保留。旧 `00_probe` 监测其中部分结构。第一研究点 13、33、37、57 分别用于未定义标签、非法作用域跳转或删除标签等策略，独立于合法扩充分支。[CsmithEdge StatementGoto.cpp](../../src/csmithedge/csmith/src/StatementGoto.cpp) · [原始跳转概率配置](../../src/csmithedge/csmith/src/Probabilities.cpp)

下表为本轮只读主文件 AST 画像，单元格为 **含该结构的文件数 / 节点数**。50 份历史 raw 与扩充文件按同名和相同 Csmith seed ID 配对，AST 解析均成功。50 份扩充文件 SHA-256 各异，逐一与未筛选扩充副本及阶段 2B 双编译器准入回执中的 SHA-256 相符。原始 50 份 raw 的本轮证据限于来源和 AST，`data/seeds/clean` 目前没有文件。阶段 7B 三个分区 500 份源码哈希全部相符，本次只画像其中 100 份工程种子。[阶段 2B 选择及准入](../evidence/stage2b/corpus/selection.json) · [阶段 7B 分区](../evidence/stage7b/seed_pool_partition.json)

| 结构 | 第一研究点原生 raw（50） | 第一研究点筛选后扩充（50） | 第二研究点原生工程（100） |
| --- | ---: | ---: | ---: |
| union | 17 / 28 | 17 / 28 | 32 / 48 |
| typedef | 0 / 0 | 50 / 1,301 | 0 / 0 |
| enum 声明 | 0 / 0 | 50 / 337 | 0 / 0 |
| 枚举常量 / 直接引用 | 0 / 0；0 / 0 | 50 / 1,011；43 / 287 | 0 / 0；0 / 0 |
| goto / 可绑定 goto | 38 / 137；38 / 137 | 38 / 137；38 / 137 | 41 / 71；41 / 71 |
| label | 38 / 121 | 38 / 121 | 41 / 64 |
| switch / case / default | 0 / 0；0 / 0；0 / 0 | 47 / 468；47 / 936；47 / 468 | 0 / 0；0 / 0；0 / 0 |
| while / do-while | 0 / 0；0 / 0 | 50 / 1,060；50 / 1,815 | 0 / 0；0 / 0 |
| break / continue | 39 / 403；38 / 220 | 50 / 2,399；50 / 1,280 | 61 / 166；35 / 60 |

原生语料优先复用已有 100 份工程种子和 [192 份归档合法程序](../evidence/c11_corpus_and_independent_evaluation/corpus_observations.json)。带 goto 的样本可在这些原生池内按真实绑定挑选。需要 enum、typedef 或 switch 时可复用已确认来源与合法准入回执的 50 份扩充程序，单列扩充分组。配对文件只对应一个随机输入，结构节点数不等于独立语义机制数。保留八份标准正控的单独用途。需要新增原生程序时复用 01 所用二进制及第二研究点已有的 [stage7b_seeds](../src/edgm_second/stage7b_seeds.py) 和 [build_c11_legal_corpus](../scripts/build_c11_legal_corpus.py) 的生成器身份、显式 seed、哈希和准入记录方式。本轮未重新生成原生种子。

## 兼容实现与固定验证

[prepare_legal_corpus.py](../scripts/prepare_legal_corpus.py) 通过原包装脚本调用扩充逻辑。原程序和临时候选在指定 C11 配置下分别由 GCC 与 Clang 检查，同时使用已有 `ast_extract` 统计主文件结构和声明绑定。候选在目标目录的临时文件中验证，核对输入和候选的头文件路径与内容哈希，检查实际结构增长，使用独占创建发布。记录标明 `origin=enriched`，保留输入与输出哈希、扩充随机种子、命令、驱动版本及原始输出。文件已存在、候选不合格、结构扩充不完整或包含上下文改变时拒绝发布。该入口适用于现有扩充器覆盖的语法布局，包含上下文迁移失败时保留拒绝。

[固定测试](../tests/test_legal_corpus_reuse.py) 使用预定义的两个合法小程序，其中一个带已绑定 goto 与 Csmith 头，一个使用标准头。两对扩充前后源码在 GCC 15.1.0、Clang 22.1.0 的 `-std=c11 -fsyntax-only -pedantic-errors` 下共通过 8 次实际语法检查。每个候选独立核验新增 7 个 typedef、2 个 enum、6 个枚举常量、1 个 switch、2 个 case、2 个 while 和 4 个 do-while，已有 goto 数量和绑定保持一致。另测试了只有全局插入时拒绝、已存在输出时拒绝、头文件上下文变化时拒绝及模拟编译未验收时不发布。以上检查覆盖前端语法与约束，运行期等价性或行为未验证。

从项目根目录复现。

```bash
PYTHONPATH=second_point/src python3 -m unittest discover -s second_point/tests -p test_legal_corpus_reuse.py -v
PYTHONPATH=second_point/src python3 second_point/scripts/prepare_legal_corpus.py profile data/seeds/raw/*.c
PYTHONPATH=second_point/src python3 second_point/scripts/prepare_legal_corpus.py profile data/seeds/diverse/clean_diversify_syntax/*.c
```

只新增第二研究点适配脚本、固定测试及本说明。第一研究点代码、历史语料、冻结证据和 MR V3 未改动。
