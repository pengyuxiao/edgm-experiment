# 阶段 9A-4 · MR05 V2 公共类型迁移与静态验证

基准为 `b8a2b8a60048c53b5ba83298ca71fe3ed7e61a13`。新入口 `MR05StaticAnalysis` 将遗留 A 的受限类型关系迁移到 9A-3 公共 AST 及 C11 类型事实。它接收合法源码和一个指定的声明身份，返回局部类型推导证据。遗留实现继续承担其原有档案身份。本阶段没有迁移源码生成、候选选择、历史 Oracle 重放或实验执行入口。 [静态入口](../src/edgm_second/mr05_v2_semantics.py#L17) · [9A-3 公共规则](STAGE9A3_ARRAY_TYPE_INFERENCE.md)

## 约束边界与历史分类

| 关系 | C11 规则和本阶段口径 |
| --- | --- |
| 数组派生、衰变和下标 | §6.7.6.2 区分数组派生与数组界，§6.3.2.1p3 决定表达式何时衰变为元素指针。MR05 的目标是 §6.5.2.1p1：保留下标时须有一个指向完整对象的指针和一个整数。 |
| 遗留原生 A | `subscript_plan:129` 合并最后两个数组维度，保留原下标链。受限的整型叶与完整原下标链可使最后一级失去指针操作数，归属 MR05。 |
| 遗留增强 B | `enhancement:256` 追加接收原数组的调用，`parameter_plan:201` 改变形参内界。§6.7.6.3p7/p15 的形参调整移除外界，内界留在被指数组。已知常量内界的兼容性依 §6.7.6.2p6，实际调用的赋值约束依 §6.5.2.2p2 和 §6.5.16.1p1。该机制属于调用实参兼容问题，和 MR07 的规则族相关。 |
| 数组重声明 | §6.2.7 和 §6.7.6.2p6 涉及同一实体及类型兼容，独立于使用点下标。修订工作簿将这类问题列在 MR19。 |

修订工作簿分别登记了 MR05 下标主规则和遗留 B 的独立依据。271 个遗留 V2 动作中的 238 个 A、33 个 B 保留原实验分类和记录。这里的规则归属用于解释实现边界，未改变 MR07 或 MR19 的既有策略。 [修订工作簿](../蜕变策略_语义规范修订版.xlsx) · [N1570](https://www.sigbus.info/n1570) · [遗留档案审计](STAGE9AR_EXISTING_ARRAY_IMPLEMENTATION_AUDIT.md)

## 调用迁移和兼容边界

| 遗留实现 | 迁移后的事实、函数及范围 |
| --- | --- |
| `mr05_v2_ast.py` 的 `identity:16`、`ArrayGraph.__init__:65`、`inventory:171` 分别维护 USR、游标表与引用 | 新入口使用同一 `ArrayQueries` 图及 `declaration`、`direct_uses`。声明和 canonical 声明的图内身份、作用域和 typedef 边来自公共 AST。新增边字段仅保存剥离包装后的直接基节点、操作数方向及消费者语法类别。 |
| `type_tree:24`、`shape:39`、`contains_array:48` 使用另一套类型树 | 新入口只接收公共 `levels` 事实，用 `array_bounds`、`base_type` 和 `qualifiers` 查询。未建立第二套类型模型。假设类型直接用原事实的派生层构造，不把原来的 AST 拼写当作修改后拼写。 |
| `subscript:109`、`use:122` 与 `mr05_v2.py` 的 `binding_uses:35`、`subscript_plan:129` 由引用跟踪及数组维数推定末级结果 | `mode_a(declaration_id)` 对同一声明的直接引用逐链读取公共 `subscript_operands`。`_path` 先用 `structural_equality` 核对原操作数，再用 `subscript_type` 计算原始和假设类型。只有每个已记录的完整路径都表现为前级合法、末级因缺少指针而违反约束，才返回 `PROVED_LOCAL`。 |
| `adjusted:217` 与 `call_sites:171` 以调整字典及相等谓词做实参筛选 | `call_argument(argument_id)` 读取公共形参绑定及调整后的签名事实，`argument_relation(actual, signature_parameter)` 分别调用 `array_conversion`、`compatibility` 和 `assignment_conversion`。兼容性和赋值合法性各有状态及原因，UNKNOWN 原样返回。此入口不作为 A 的下标证据。 |

[公共 AST 图与下标查询](../src/edgm_second/native_array_analysis.py#L343) · [A 语义迁移](../src/edgm_second/mr05_v2_semantics.py#L23) · [逐级推导](../src/edgm_second/mr05_v2_semantics.py#L79) · [实参关系](../src/edgm_second/mr05_v2_semantics.py#L112)

新模块在调用路径中替换了重复的树构造、数组维数遍历、形参调整近似和类型字符串／字典相等判断。未删除工作区中的旧模块。已存的 `ArrayGraph` API、`build_oracle`、`replay` 和回执格式没有变动。新入口使用图内声明 ID，只有类型与关系证据，没有源码编辑、字节映射或历史见证的兼容承诺。公共图保留此前入口，新增字段为声明存储类别、基表达式根节点和消费者上下文。 [公共查询方法](../src/edgm_second/native_array_analysis.py#L470)

## 验证结果与能力边界

- A 沿用遗留的二维至五维、正的常量界、整数叶及合并最后两维机制。合法夹具验证了二维和三维、正向及反向书写、同一声明多用点与同名遮蔽。指针数组、指向数组的指针及一维数组可由公共事实区分，均未扩为 A 的适用形态。
- 原始书写、canonical 层次和有效限定符分别保留。三维 typedef 夹具验证了合并后仍保留 `const` 元素。指针数组的中间指针限定由公共事实保留，未向所指对象错误传播。
- `sizeof`、取址和数组字符串初始化的例外使用公共转换接口。存在局部未能证明的语法使用、宏、交叉包含的下标链或 VLA 界时，分析保留 UNKNOWN 和原因。已知外部对象、重声明及不在旧形状范围的已知结构标为不适用。
- 外界不参与形参签名兼容，内界继续参与。独立描述测试证明了不同常量内界的实参不兼容，且 `int *` 与 `const int *` 的兼容性和允许的赋值转换是不同判断。缺少直接原型绑定和复杂 VLA 兼容性仍返回 UNKNOWN。
- `PROVED_LOCAL` 的范围是公共图中枚举的直接语法关系。跨过程别名、头文件外部使用、运行期影响、复杂初始化器、源码可编辑性和整体等价不由该状态判断。当前接口没有实际候选资格状态或 P1 诊断证据。复杂指针类型、VLA 和不完整类型由公共接口给出已知事实或未知原因。

**32 项测试通过**，其中 9 项为新增静态及接口验证，12 项为 9A-3 公共类型测试，11 项为公共数组 AST 历史测试。预期按 C11 独立定义。新增夹具为合法 C 或独立类型描述，没有生成 P1。历史公共测试内置的双编译器合法夹具语法检查按原样运行。没有启动遗留 V2 测试生成路径、运行器、候选搜索或诊断实验。 [新增用例](../tests/test_mr05_v2_semantics.py)

```bash
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -q \
  test_mr05_v2_semantics test_c11_type_queries test_native_array_analysis
```

## Oracle 验证的前置条件与历史保护

下一阶段若获授权接入 Oracle，需要将指定合法 P0 的声明身份和完整字节快照绑定到明确的计划编辑，并核对修改后语法、初始化器重排、直接影响范围、双端合法对照及精确目标锚点。未建模的指针逃逸和外部使用应保守拒绝。语言义务是翻译单元诊断；error/fatal、分类和精确位置属于项目合同。独立见证和屏障必须先于 P1 观测持久化。此报告没有执行这些步骤。 [9A-2 审查](STAGE9A2_ARRAY_TYPE_RULES_REVIEW.md) · [N1570 §5.1.1.3](https://www.sigbus.info/n1570#5.1.1.3)

第一研究点、V1/V2 历史产物、种子分区、历史 Oracle 及诊断合同、学习器和奖励均无本轮提交变更。旧未跟踪实现的核对值如下，开始与结束一致。

| 路径 | SHA-256 |
| --- | --- |
| `src/edgm_second/mr05_v2.py` | `00a55b0f6c9dce84db2b72fe274f40a857ae409842cebb665fd6c3aee37e2658` |
| `src/edgm_second/mr05_v2_ast.py` | `14487296dc7f98e1e25eaaef96e55793fff3ee2f9bf71722ac2c72e9e97b8225` |
| `tests/test_mr05_v2.py` | `607959509cd0f4431eefc32774839c6a596a5960c5d05195013fb5f1f064015c` |
