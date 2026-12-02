# 阶段 6 当前状态：工程部分，真实 LLM 实验未完成

已增加 LLMProvider、真实源码语义投影、评分校验/缓存、融合与一次岭先验、恢复绑定和人工复核门。
当前没有真实 API 配置，真实请求/融合向量/两组100轮均未执行，不把测试替身当真实 LLM。
详见 [阶段 6 报告](docs/STAGE6_LLM_CONTEXT_AND_PRIOR.md)。以下原阶段说明保留。

# 阶段 5 当前状态

已新增共享线性模型的 LinUCB 式决策，复用冻结的 44 维 AST 特征与阶段 3/4 在线执行、奖励和 journal。
只用有效缺陷奖励 D 更新 b；有效 D=0 仍更新 A，E 直接由当前运行历史计算。无 LLM 或新 MR。
实际验收和单次工程对照见 [阶段 5 报告](docs/STAGE5_CONTEXTUAL_BANDIT.md)；下文保留既有阶段历史说明。

# EDGM 第二研究点：阶段 0–3

独立于 EDGM 的只读基础框架。已实现环境记录、合法候选 P0 加载与双编译器验证、主文件 AST 提取。
阶段 3 已实现统一动作/Oracle 适配、结构化诊断、精确匹配、异常模式历史和 TestFeedback；
实际回放与在线验证见[阶段 3 报告](docs/STAGE3_DIAGNOSTIC_FEEDBACK_FRAMEWORK.md)。尚未实现奖励或学习模块。
阶段 2H 新增第三条 `MR_MEMBER_CONST_AGGREGATE_WRITE`，冻结三条 MR 的初始库；
报告与真实全池执行结果见[阶段 2H 验收](docs/STAGE2H_CONST_AGGREGATE_MR.md)。尚未实现学习模块。
阶段 2G 已增加主动合法增强和两条既有 MR 的真实动作池，见[阶段 2G 验收](docs/STAGE2G_ACTIVE_SEMANTIC_ENRICHMENT.md)。
阶段 2A 已新增单条 typedef 依赖变换及独立约束见证；阶段 3 提供有界统一诊断比较，强化学习尚未实现。
阶段 2E 已实现受限的 `MR_MEMBER_BITFIELD_ADDRESSABILITY`，见
[位域 MR 验收](docs/STAGE2E_BITFIELD_MR_VALIDATION.md)。5 个既有增强 P0 均有安全候选，
固定前三个完成 P0→P1+Oracle 和双编译器目标 error 验证；真实关系属于简单局部增强。
本阶段真实结果见 [阶段 2A 验收](docs/STAGE2A_MR_VALIDATION.md)。方法和边界见 [设计文档](docs/RESEARCH_DESIGN.md)，
代码发现见 [阅读报告](docs/EDGM_CODE_REVIEW.md)，实测结果见 [验收记录](docs/STAGE1_VALIDATION.md)。

从 EDGM 仓库根目录运行，使用现有系统 Python，不需要安装此工程：

```bash
cd /home/pyx/edgm-experiment
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m unittest discover -s second_point/tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.cli --output second_point/evidence/my_run.json
```

指定一个现有 P0：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.cli \
  --seed data/seeds/diverse/clean_diversify_syntax/seed_0001_997117443.c \
  --output second_point/evidence/my_seed_run.json
```

输出文件必须尚不存在，且 resolve 后位于 second_point 内。CLI 退出 0 表示环境、P0 和 AST 均通过，
1 表示有明确失败记录，2 表示参数/输出边界错误。每次只检查一个种子。
配置为 `config/environment.json`，可用 `--config` 指定另一个 JSON；不改变系统环境。
默认先找 `data/seeds/clean`，再找已有 `clean_diversify_syntax`，所有输入都只读并重新验证。
两者均无数据时，在临时目录创建最小合法 C 样例并在报告中明确标识，绝不将其称为 CsmithEdge 结果。

依赖现有 GCC 15.1.0、Clang 22.1.0、Csmith runtime、Python clang 绑定及可加载 libclang。
当前 `/usr/bin/python3` 可用，仓库 venv 缺少绑定；未安装/升级任何组件。
当前默认 libclang 是 18.1.3，独立记录其版本和实际加载路径；它不同于被测 Clang 22.1.0。
框架对编译器版本不符合、缺 runtime、进程异常和 AST 解析错误显式失败。

模块接口：

- `inspect_environment(config)` 返回可 JSON 序列化的版本、路径和探测报告。
- `discover_seeds(config)` 返回只读路径与检查过的目录计数。
- `validate_seed(path, environment, timeout)` 保留命令、返回码、耗时、stdout/stderr 和源哈希。
- `extract_ast(path, runtime)` 返回节点列表、诊断、父 ID、深度、物理行/字节列及字节范围。

只使用 `-std=c11 -fsyntax-only -w` 编译约定并加现有 runtime include。
本阶段没有诊断类别匹配，P0 验证依据进程成功退出；错误 P0 仅用来测试失败状态。
超时保留已有部分输出，返回码为 null；不伪造编译器返回码。
AST 以 bytes 定位，头文件按完整路径排除，TU 无 file 仍遍历子节点；有 error/fatal 就拒绝上下文。
尚未处理完整宏展开位置映射、依赖图或标准合法性证明。

`evidence/stage1_run.json` 包含现有种子的真实验证和完整 AST；
`evidence/failure_run.json` 保存临时无效样例的真实双编译器 stderr；
`evidence/unittest.txt` 为实际测试输出，`readonly_check.json` 为旧文件哈希复核。
测试只在临时目录创建/删除样例，读取原种子，不调用旧生成器、变异链或在线服务。


阶段 2A 的唯一 MR：`MR_TYPEDEF_INDIRECT_STRUCT_ARG`。按 P0 AST 的 typedef 声明引用图
改变实参侧一条依赖边，保持成员回调参数类型不变；不适用就返回 NOT_APPLICABLE。
原型、引用闭合和支持子集详见验收报告。见证类型为 `ConstraintWitness`，其重放不调用编译器。

端到端冒烟（先最小夹具，再只读扫描一个已有种子；输出目录必须新建）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 second_point/tools/stage2a_smoke.py \
  --out-dir second_point/evidence/stage2a/my_smoke
```

检查 `P0_validation.json`、`witness.json`、`P1_validation.json`、原始 stderr、
`one_seed_scan.json`、`stage1_ast_audit.json` 和 `readonly_check.json`。
标准诊断义务与项目 error/fatal 验收条件分别记录，不把 warning 当通过，不声称标准规定唯一 caret。
当前没有一般 Oracle 比较、诊断差分或学习器。

阶段 2B 已完成真实库适用性评估：[适用性报告](docs/STAGE2B_APPLICABILITY_REPORT.md)。
现有合法目录提供 50 个不同种子；全部双编译通过且 AST 可解析，当前 MR 的候选为 0，适用率 0%。
未生成真实种子 P1。审计修复了受影响 typedef 多处声明的漏检，并将解析失败与不适用分开。

只读、可复现的有界扫描（每个 libclang 任务独立进程，输出目录必须不存在）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.applicability_run \
  --out-dir second_point/evidence/stage2b/my_corpus --limit 100 --random-seed 20261108 \
  --scan-timeout 30 --compiler-timeout 20
```

默认搜集既有配置中的全部合法目录并按内容哈希去重，不生成新种子。
若找到候选，此专用验证工具最多验证 3 个不同种子并完整保留结果；无候选正常退出。
`scan_candidates` 本身永不变异，返回全部候选调用位置及 AST 结构/原因清单；
候选数量是调用位置数量，每位置保留原 MR 的首个安全依赖边/替换目标，不是所有编辑组合数。
PARSE_FAILED、SCAN_FAILED、SCAN_TIMEOUT、WORKER_FAILED 等失败不计入适用率有效分母。
真实报告及逐种子 JSON/CSV 位于 `evidence/stage2b/corpus/`。


阶段 2C：已完成同一批 50 个种子的只读语义画像和最多三条 MR 的设计筛选。
见 [语义画像](docs/STAGE2C_SEMANTIC_PROFILE.md) 与 [候选比较](docs/STAGE2C_MR_CANDIDATES.md)。
优先建议研究已有成员的可取地址属性变化；它尚未正式实现，完整安全候选数和适用率仍未知。
没有将成员取地址等结构频率当成 MR 适用率。

复现画像（复用阶段 2B 原始清单与合法性回执，先校验源哈希；输出目录必须新建）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.semantic_profile_run \
  --out-dir second_point/evidence/stage2c/my_profile --timeout 90
```

机器结果为 JSON/CSV，当前正式结果在 `evidence/stage2c/final_corpus/`。
解析失败、工作进程异常和超时单列；PROFILED 只表示画像完成，不表示任何新 MR 可用。

## 阶段 2D：合法种子预处理

[验证报告](docs/STAGE2D_ENRICHMENT_VALIDATION.md)区分原生安全候选与增强后的潜在入口。
只实现普通 int 只读参数经成员地址/解引用返回原运算的合法预处理，不生成 P1。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.enrichment_run \
  --out-dir second_point/evidence/stage2d/reproduction --scan-timeout 45
```

输出目录必须不存在；只读扫描原阶段 2B 清单，固定前五个真实种子作合法增强。
报告中的 0 原生候选是当前保守证明子集的结果，不是语言层面的穷尽结论。

## 阶段 2F：原生依赖范围与布局独立性

本阶段固定复用阶段 2B 的 50 个原始种子，先运行默认阶段 2E 检查器，
再仅启用“无关 sizeof/_Alignof 的可重放独立性证明”。其他原生闭合限制不变。
实际统计、零结果及下一步建议见[阶段 2F 验收](docs/STAGE2F_NATIVE_DEPENDENCY_VALIDATION.md)。
语义上下文记录包括被拒绝字段，不将原始结构复杂性当作安全 MR 动作空间。

新克隆仓库先运行 `python3 second_point/tools/restore_evidence.py`，恢复无损归档的历史 JSON。
以下输出目录都必须尚不存在；不要直接覆盖已保存的阶段结果：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.native_dependency_run \
  --phase baseline --out-dir second_point/evidence/stage2f/reproduce_baseline
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.native_dependency_run \
  --phase manual --out-dir second_point/evidence/stage2f/reproduce_manual
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.native_dependency_run \
  --phase extended --out-dir second_point/evidence/stage2f/reproduce_extended
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m unittest discover -s second_point/tests -v
```

阶段 2F 不新增增强模板、不实现其他 MR、Bandit、LLM 或奖励函数；默认阶段 2E 接口保持原有行为。

## 阶段 2G：主动合法增强和有效动作池

[验收报告](docs/STAGE2G_ACTIVE_SEMANTIC_ENRICHMENT.md)记录固定 50 个 S 的真实实验。
S 为原始程序，P0 为合法增强程序，P1 为已有正式 MR 的非法结果；全部候选标为 Enriched。
三个受控结构族连接原始只读 int/unsigned int 参数与原计算：同作用域指针、嵌套块双地址、typedef 回调值传递。
默认原生检查器保持原有保守行为；新支持范围必须显式启用。

从仓库根目录运行以下命令；复现目录必须不存在，旧结果禁止覆盖。先恢复前述历史 JSON，
并保证固定的原始种子路径、runtime 和指定工具链可用。`source_snapshots/` 保存本次 50 个 S 的精确副本，
`source_snapshot_index.json` 给出其原路径与 SHA256；不会自动写回原种子目录。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m edgm_second.active_run --phase init --out-dir second_point/evidence/stage2g_reproduction
python3 second_point/tools/stage2g_manual.py --out-dir second_point/evidence/stage2g_reproduction
python3 -m edgm_second.active_run --phase prepare --out-dir second_point/evidence/stage2g_reproduction
python3 -m edgm_second.active_run --phase verify --out-dir second_point/evidence/stage2g_reproduction
python3 second_point/tools/stage2g_audit.py --out-dir second_point/evidence/stage2g_reproduction
python3 -m unittest discover -s second_point/tests -v
```

准备阶段每个 S/结构族最多保留两个位置，优先不同函数；验证前先按 S+MR+规范化上下文去重。
验证阶段按预定轮转规则，每族最多选择 10 个不同种子；Oracle 保存并重放后才编译 P1。
原始位置枚举、排除原因、所有 P0、去重排除项和全部实验结果均保留，不依据诊断补选。
这是受控局部语义保持与闭合约束证明，不是任意 C11 程序的全局等价或无 UB 证明。
阶段 2G 不实现学习模块或新 MR；const 方向留待另行授权的阶段 2H。

## 阶段 2H：const 聚合赋值 MR 与全池验证

本阶段显式支持局部普通整型字段，以及经一层真实结构体包含边递归传播 const 的受控子集。
正式 MR 通过 AST 身份扫描 P0，仅给叶字段声明增加 const；初始化和远端整体赋值保持原字节。
全部 2G 动作和去重后的新增动作均执行，不根据诊断抽样或补选。Oracle 先保存、重放，再编译 P1。
历史证据保持只读，旧 P0 引用路径和 SHA，不复制。每个动作有本批次的 P0 准入和双编译诊断原文。

以下目录须不存在；从仓库根运行，先恢复历史归档 JSON，并准备固定原种子和指定工具链路径。
阶段 2G 的 source_snapshots 可核对 S；脚本不自动覆盖原种子目录。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
mkdir second_point/evidence/stage2h_reproduction
python3 -m edgm_second.aggregate_run --phase setup --out-dir second_point/evidence/stage2h_reproduction
python3 second_point/tools/stage2h_manual.py --out-dir second_point/evidence/stage2h_reproduction
python3 -m edgm_second.aggregate_run --phase prepare --out-dir second_point/evidence/stage2h_reproduction
python3 -m edgm_second.aggregate_run --phase execute --out-dir second_point/evidence/stage2h_reproduction
python3 second_point/tools/stage2h_audit.py --out-dir second_point/evidence/stage2h_reproduction
python3 -m unittest discover -s second_point/tests -v
```

`combined_candidate_pool.json` 保留稳定身份和规范化上下文；`selection_before_compilation.json` 冻结执行顺序。
异常候选按同环境重复编译并保留两次证据；Oracle 无效、worker 超时、编译器超时/崩溃与普通诊断差异分开记录。
这不是完整 C11 验证器或通用诊断比较器。阶段 2H 后停止，不自动增加第四条 MR、奖励、Bandit 或 LLM。

## 阶段 3：统一检测与反馈

`CandidateAction` 沿用冻结 action_id；`MRRegistry` 适配三个已有 MR 和原独立重放器。
`diagnostic_parser` 输出带来源、坐标单位和类别规则版本的诊断；`diagnostic_comparison` 只按精确字节锚点匹配，
对重复/多目标歧义保留完整边关系。`unified_execution.online` 是后续选中一个有效动作后的统一调用入口。
`TestFeedback` 为 JSON 数据，正常在线结果可 reward_eligible，但这不是发现缺陷或计算奖励。
历史回放、人工夹具和历史缺陷索引不能直接成为在线奖励数据。

以下目录必须新建且为空；固定工具链、原始 S 路径及历史归档应先准备好。
stage3_setup.py 保存环境、保护哈希和隔离的坐标校准回执，prepare 再核对本机列单位转换。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
mkdir second_point/evidence/stage3_reproduction
python3 second_point/tools/stage3_setup.py --out-dir second_point/evidence/stage3_reproduction
python3 -m edgm_second.framework_run --phase prepare --out-dir second_point/evidence/stage3_reproduction
python3 -m edgm_second.framework_run --phase offline --out-dir second_point/evidence/stage3_reproduction
python3 -m edgm_second.framework_run --phase online --out-dir second_point/evidence/stage3_reproduction
python3 second_point/tools/stage3_validate_fixtures.py --out-dir second_point/evidence/stage3_reproduction
python3 second_point/tools/stage3_historical_index.py --out-dir second_point/evidence/stage3_reproduction
python3 -m edgm_second.framework_run --phase index --out-dir second_point/evidence/stage3_reproduction
python3 second_point/tools/stage3_audit.py --out-dir second_point/evidence/stage3_reproduction
python3 -m unittest discover -s second_point/tests -v
```

输出 `test_feedback.jsonl` 明确分 evidence_kind，历史/在线/人工/历史解析回归的证据分别存目录。
每次在线实验使用独立 run_id 与 history 文件，不能用整个离线池的未来异常预热历史。
异常固定三次观察，自动状态最多到 REPRODUCIBLE_CANDIDATE；CONFIRMED_DEFECT 要有经人工审查的依据。
初步模式签名不是根因去重；query(reward_eligible_only=True) 只筛数据资格，也不意味着确认缺陷。
阶段 3 不增加 MR、LLM、D/E 奖励、Bandit 或正式策略对比；后续阶段 4 需另行开展。

## 阶段 5：共享 LinUCB、受控学习与真实在线更新

策略使用 `theta=solve(A,b)`、`U=sqrt(x^T solve(A,x))` 和
`Score=0.8*(x^T theta+1.0*U)+0.2*E`；初始 A=I、b=0，更新为 A+=xx^T、b+=D*x。
采用标准库 Cholesky 和三角求解，无显式逆或新增依赖。预测值不是缺陷概率。
候选无放回，精确最高分并列时按固定种子随机选择；失败不更新模型。
奖励 journal 为提交点，模型快照从事件前缀重建并核验，避免中断导致重复更新。

先恢复旧归档、准备既有 S/runtime/工具链路径；使用新输出根，保持阶段 4 特征与历史只读：

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m edgm_second.bandit_evaluation --phase setup --root second_point/evidence/stage5_reproduction
python3 -m edgm_second.synthetic_bandit second_point/evidence/stage5_reproduction/synthetic_bandit
python3 -m edgm_second.bandit_run --root second_point/evidence/stage5_reproduction/contextual_bandit --budget 100 --seed 20261130 --weight 0.8 --kappa 1.0
python3 -m edgm_second.bandit_evaluation --phase audit --root second_point/evidence/stage5_reproduction
python3 -m edgm_second.bandit_evaluation --phase compare --root second_point/evidence/stage5_reproduction
python3 -m unittest discover -s second_point/tests -v
```

相同参数、相同根重运行执行入口将重放并恢复，已完成动作不会重编译；配置或模型损坏时失败关闭。
人工环境标记 SYNTHETIC_BANDIT_ENVIRONMENT，不调用编译器，其状态从不用于真实初始化。
真实运行是旧工程输入的重新编译，阶段 4 Random 仅只读比较，不重新执行。
即使语义覆盖或 E/R 更高，也不能声称已证明真实缺陷发现能力、统计显著性或 LLM 的价值。
阶段 5 完成后停止，不自动开展阶段 6。

## 阶段 6 服务配置和复现

复制 `.env.example` 为忽略的 `second_point/.env`，在本地填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL。
不要在聊天、日志或 Git 中提供密钥。先核对服务和模型官方协议；默认 prompt_json 不发送 response_format，
只有已确认支持时才显式选择 json_object/json_schema。token 参数和是否发送温度也可配置，不能假定兼容标签代表全部能力。
本实现遵循 [OpenAI Chat Completions 结构化输出格式](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat)，
初始验收未验证实际服务/model。百炼 Qwen 的真实补充实验位于独立目录 `evidence/stage6_qwen_real/`，
入口为 `PYTHONPATH=second_point/src python3 second_point/scripts/run_stage6_qwen_real.py`。
该入口安全读取忽略的 `.env`，显式采用 JSON Object、非思考模式及完整输出字段契约；
依据[百炼官方结构化输出协议](https://www.alibabacloud.com/help/en/model-studio/qwen-structured-output)逐项做本地校验。
最多3次固定重试、等待1/2秒，首份有效主响应固定，重复请求只评估稳定性。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
# Optional, after filling the ignored local file:
# set -a; source second_point/.env; set +a
python3 -m edgm_second.bandit_evaluation --phase setup --root second_point/evidence/stage6_reproduction
python3 -m edgm_second.llm_preparation --phase prepare --root second_point/evidence/stage6_reproduction
python3 -m edgm_second.llm_preparation --phase collect --root second_point/evidence/stage6_reproduction
```

没有配置时 collect 只记录未执行。人工管道可另跑 `--phase test-double`，结果始终放 test_double/，不得用于生产。
真实评分和固定人审完成后调用 `llm_frozen.freeze(root, review_json_path)`，生成绑定响应/Prompt/schema/共同池/融合向量/先验的 bundle。
再运行以下两个独立组；相同设置恢复不会重新请求 LLM 或每轮拟合先验：

```bash
python3 -m edgm_second.llm_bandit --root second_point/evidence/stage6_reproduction --group feature_only --budget 100
python3 -m edgm_second.llm_bandit --root second_point/evidence/stage6_reproduction --group feature_and_prior --budget 100
```

四项语义特征按 score/4 追加到原44维；优先级仅作一次 mean-loss ridge 先验拟合，Score 无第四个 LLM 项。
零先验对照与先验组共享同一完整可用池。真实异常可在 COMPLETE 前等独立复核；不能让 LLM 定义 Oracle 或真实奖励。
详细评分规则、冻结人审格式、缺失策略、先验衰减与尚未完成的真实验收项见阶段6报告。

真实收集后运行 `PYTHONPATH=second_point/src python3 second_point/scripts/prepare_stage6_real_review.py`，
查阅补充目录 `human_review/README.md` 的15项固定材料。模板没有人审结论；独立实质审查完成之前，
不拟合真实先验、不冻结最终融合维度、不执行两组在线实验。原 `evidence/stage6/` 保持只读。
真实调用、稳定性限制和审查入口见 [百炼真实补充验收](docs/STAGE6_QWEN_REAL_CONTINUATION.md)。
新克隆需先执行 `python3 second_point/tools/restore_evidence.py --manifest second_point/evidence/stage6_qwen_real/archive_manifest.json`，
以字节精确恢复无损压缩的响应索引，再进行缓存复用或人审冻结。

原固定15项的分类合同v2修正及新旧对照见 [阶段6分类合同v2验证](docs/STAGE6_CATEGORY_CONTRACT_V2.md)。
独立目录为 `evidence/stage6_categories_v2/`；入口 `PYTHONPATH=second_point/src python3 second_point/scripts/run_stage6_categories_v2.py`，
仅固定15项及各两份重复，已完成后重运行会复用回执。用 `python3 -m edgm_second.llm_category_review --root second_point/evidence/stage6_categories_v2`
生成审查材料时也需设置 `PYTHONPATH=second_point/src`。本轮未通过语义可用性验收，不冻结特征、不拟合先验或启动Bandit。

## 阶段7A：60项策略清单

[验收报告](docs/STAGE7A_SEMANTIC_MR_LIBRARY_EXPANSION.md)及[更新策略表](evidence/stage7a/蜕变策略_阶段7A更新.xlsx)：
旧3项复用；新57项均有受限实现和最终状态，其中49项严格通过、5项位置待复核、3项受固定error-only合同限制。
`MRRegistry(include_stage7a=True)`显式启用57项，默认旧三MR行为保留。
识别范围是经证明的封闭片段及合法增强，不能据此宣称任意原生源码已支持。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m edgm_second.stage7_audit --reuse-source-replay
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=second_point/src python3 -m unittest discover -s second_point/tests -v
```

证据位于`evidence/stage7a/`，包含114个最终动作的最小/真实增强验证，以及原始失败尝试。
源程序或Oracle绑定字节改变会阻止复用源码重放证书；重放不调用LLM或启动Bandit。

## 阶段7B：工程候选空间与新上下文接口

[验收报告](docs/STAGE7B_LARGE_SEMANTIC_CANDIDATE_SPACE.md)对应独立目录`evidence/stage7b/`。
新增500个CsmithEdge原始种子，先划分100个工程、100个预实验、300个正式储备；仅工程池构建候选。
正式白名单`stage7b-enabled-mrs-v1`包含52项，与安装全部60项代码的`include_stage7a=True`分别管理。
工程池共10,325个合法增强动作，使用独立的85维`ast-context-stage7b-v2`；旧44维和旧默认三MR保持原样。
当前识别仍限于已证明的片段及合法值路由，并不等同于任意原生源码识别能力。

新克隆先恢复大体积证据；恢复验证每个文件的哈希并拒绝覆盖不同内容：

```bash
python3 second_point/tools/restore_evidence.py --manifest second_point/evidence/stage7b/archive_manifest.json
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=second_point/src
python3 -m edgm_second.stage7b_audit
python3 -m unittest discover -s second_point/tests -v
```

`python3 -m edgm_second.stage7b_integration smoke`及`policies`使用已冻结的工程池、白名单和schema；
完成后的重运行从日志恢复，不重新编译已完成动作。Random/LinUCB各10轮为工程接口验证，不是正式方法对比。
新池若未显式传入`Stage7BRegistry`会在策略驱动入口拒绝，避免误用旧默认注册表。
种子和候选生成入口分别为`stage7b_seeds`、`stage7b_pool`；现有划分和在线冻结后禁止覆盖重建。
封存的400个预实验/正式储备种子没有用于候选增强、P1编译、LLM或学习。本阶段不调用LLM。
