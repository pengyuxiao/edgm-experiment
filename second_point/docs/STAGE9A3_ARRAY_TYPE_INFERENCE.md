# 阶段 9A-3 · C11 公共 AST 查询与数组类型推导

本阶段在 `5b71b2efb9fd812b58cfa1338f8f14d6d184d2a3` 的公共 AST 实现上新增类型查询。输入是合法翻译单元的 AST 事实或独立的类型描述对象，输出是可检查的类型、约束结果和原因。未接入 MR05 变换器、Oracle 执行器或诊断比较器。 [9A-2 审查](STAGE9A2_ARRAY_TYPE_RULES_REVIEW.md) · [WG14 N1570](https://www.sigbus.info/n1570)

## 类型事实与接口

沿用公共 `type_fact` 的字典。 `written` 与 `canonical` 是 libclang 提供的展示值，精确书写范围和 typedef 引用通过 AST 位置及关系边查询。 `levels` 按外层至基础类型排列，数组使用 `ARRAY_ELEMENT_TYPE`，指针使用 `POINTER_POINTEE_TYPE`。常量数组记录数值界，VLA 和不完整数组保留各自 kind 及空界。数组连续层数为 `rank`。`reported_qualifiers` 保留 libclang 原始结果，`const`、`volatile`、`restrict` 记录 C11 生效层。经 typedef 引入的数组限定传给元素；元素为指针时限定作用于该指针，未继续传给所指类型。结构体、联合体和枚举的终端类型记录 canonical 声明的种类、USR、文件及偏移。 [类型事实实现](../src/edgm_second/native_array_analysis.py#L21) · [N1570 §6.7.3](https://www.sigbus.info/n1570#6.7.3)

| 接口 | 参数及返回 | C11 依据 |
| --- | --- | --- |
| `kind(fact)`、`array_element(fact)`、`array_bounds(fact)`、`pointee(fact)`、`base_type(fact)`、`qualifiers(level)` | 传入已有类型事实或单层数据。返回顶层 kind、数组下一层类型、连续数组界的 kind/value、被指类型、最终层和有效限定符集合。无相应派生时，元素／被指类型查询返回 None。 | §6.2.5p20、p22，§6.7.3p9，§6.7.6.1–2 |
| `array_conversion(fact, context='value', register=False)` | 返回 `status/before/after/reason`。普通数组表达式转为元素指针，`sizeof`、`alignof`、`address`、`string_initializer` 保留操作数类型。已知 register 数组发生转换时记录 UNDEFINED。C11 的 `_Alignof` 实际操作数为类型名。 | §6.3.2.1p3，§6.5.3.4 |
| `subscript_type(left, right)` / `ArrayQueries.subscript(node_id)` | 按书写顺序传入两侧类型或图内下标 ID。分别计算两侧转换，识别正常或反向书写，要求指向完整对象的指针和整数，返回 VALID、INVALID 或 UNKNOWN，及合法时的基操作数方向、结果左值类型和是否仍为数组。连续下标可将上一级结果作为下一级输入。 | §6.5.2.1p1–p3，§6.3.2.1p3 |
| `parameter_types(written, bracket_qualifiers=(), static_minimum=False)` / `ArrayQueries.parameter(node_id)` | 保留书写类型、调整后的形参对象类型、签名比较类型和单独的访问要求。已知的 `static` 常量界是最小数目；未知时不补造数值。调整丢弃最外层数组界，保留内层数组及元素限定。方括号限定作用于形参指针对象，签名比较移除顶层限定。 | §6.7.6.3p7、p8、p15 |
| `structural_equality(left, right)` | 比较规范派生结构、本层限定、数组 kind 与已知界、记录身份。返回 EQUAL、DIFFERENT 或 UNKNOWN。类型拼写不参与。 | §6.2.5、§6.7.3、§6.7.6 |
| `compatibility(left, right, same_translation_unit=True)` | 返回 `Decision(status, reason)`，状态为 COMPATIBLE、INCOMPATIBLE、UNKNOWN。递归比较元素或被指类型并核对每层限定。两个常量界不同可证明不兼容；不完整数组与元素兼容的常量数组可兼容。已知同一翻译单元内不同声明身份的记录类型不兼容。 | §6.2.7、§6.7.3p10、§6.7.6.1p2、§6.7.6.2p6 |
| `function_compatibility(left_return, right_return, left_params, right_params, ...)` | 接收两个已知原型的返回类型、形参列表和变参标志。先调整形参再逐个比较。形参列表用 None 表示没有可证明的原型，空列表表示原型明确没有形参。 | §6.7.6.3p15 |
| `assignment_conversion(destination, source, null_pointer_constant=False)` | 返回 ALLOWED、DISALLOWED 或 UNKNOWN，判断受支持的类型转换条件。支持算术转换及指针到布尔、同层添加被指限定、对象指针与 void 指针、调用方已证明的空指针常量。左值可修改性、数值转换后果和运行期 UB 需另外判断。 | §6.5.16p2、§6.5.16.1p1、§6.3.2.1p3 |

[独立查询实现](../src/edgm_second/c11_type_queries.py) · [AST 接口](../src/edgm_second/native_array_analysis.py#L448) · [N1570 语言条款](https://www.sigbus.info/n1570#6)

结构相等、兼容和转换回答不同问题。以 `int []` 与 `int [3]` 为例，结构不同但元素类型相同，只有一方有常量界，兼容查询返回 COMPATIBLE。 `int *` 与 `const int *` 的被指类型限定不同，兼容查询返回 INCOMPATIBLE，赋值方向从前者到后者仍可返回 ALLOWED。源码书写不同的 `typedef` 和对应类型通过规范事实相比较。 [N1570 §6.7.6.2](https://www.sigbus.info/n1570#6.7.6.2) · [N1570 §6.5.16.1](https://www.sigbus.info/n1570#6.5.16.1)

## 声明查询与缓存

`ArrayQueries(path, runtime)` 在公共 `ArrayAnalysis` 中创建新图。 `declaration(id)` 返回声明及类型事实，`canonical_declaration(id)` 返回图内 canonical 声明，`direct_uses(id)` 返回按关系类别分组的边及源码位置。关系涵盖 typedef 引用、直接声明引用、下标基、转换、形参与实参绑定以及其他已记录的直接操作。匹配依据是 AST 身份及 canonical 位置，遮蔽作用域使用不同身份。图中找不到头文件声明节点时仍可保存引用方记录的外部身份。`direct_uses` 对未知 ID 抛出 KeyError，返回范围标记 `MAIN_FILE_DIRECT_SYNTAX` 与 `NOT_COMPUTED`。旧 `analyze_file` 继续保留数组相关清点入口及字段。 [声明查询](../src/edgm_second/native_array_analysis.py#L483)

```python
from edgm_second.native_array_analysis import ArrayQueries
from edgm_second.c11_type_queries import array_bounds, compatibility

query = ArrayQueries(source_path, runtime_path)
declaration = query.declaration(array_id)
uses = query.direct_uses(array_id)["relations"]["SUBSCRIPT_BASE"]
inferred = query.subscript(uses[0]["edge"]["source"])
assert inferred["status"] == "VALID"
bounds = array_bounds(inferred["result"])
comparison = compatibility(declaration["type"], other_type_fact)
parameter = query.parameter(parameter_id)
```

新入口每次从主文件字节快照重新解析，且报告 `ast_cache.reuse = DISABLED`。完整身份需要关联编译参数、libclang、相关头文件和 runtime。目前尚未绑定全部依赖。`validate_cached_source` 继续用于 schema、路径和主文件哈希核验，调用方不能以该核验通过授权复用 AST。头文件变化测试在主文件 SHA-256 保持不变时重新解析并取得新界值。 [公共快照](../src/edgm_second/native_array_analysis.py#L81) · [源码核验](../src/edgm_second/native_array_analysis.py#L437)

## 已解决的问题与剩余边界

9A-2 指出的公共问题已在受限范围内处理：原始书写和有效类型层可分别读出；每一级下标可从操作数类型独立推导；数组形参对象与函数签名可分别查询；直接关系有声明身份入口；AST 复用因依赖身份不全而关闭。遗留 V2 的类型树和变换器保持原样，后续 MR05 可从公共声明、下标基和每级结果取得类型链，再为计划编辑独立重算。其他类型相关策略可复用限定层、参数签名和受限兼容性接口。 [9A-2 审查](STAGE9A2_ARRAY_TYPE_RULES_REVIEW.md)

复杂 VLA 的兼容性求值、依赖界、跨翻译单元、旧式函数、缺失或不完整的类型描述、缺少标签身份、枚举实现所选兼容整数及未建模类型返回 UNKNOWN 并附带原因。VLA 界未知与类型不完整分别表示，已知 VLA 元素完整时仍可推导下标。对结构体或联合体的下标，输入缺少该使用点的完整性证据时返回 UNKNOWN。一般的函数指针兼容需要显式原型事实。函数查询只证明给定原型关系，不寻找间接调用目标。宏精确来源、跨过程别名、运行期影响及越界证明仍待研究。

## 验证和保护

**25 项通过**，包括 12 项新查询测试、11 项历史公共数组分析测试和 2 项已有共享 AST 入口测试。新增类型预期独立依据 C11 规则定义，源码夹具使用合法声明，类型不兼容等边界通过类型描述对象检查。既有合法样例测试沿用其 GCC/Clang 语法核验。本阶段未运行遗留 MR05 V2 执行器、P1 批次或新的诊断检测。 [新增用例](../tests/test_c11_type_queries.py) · [已有公共用例](../tests/test_native_array_analysis.py)

```bash
PYTHONPATH=second_point/src:second_point/tests python3 -m unittest -v \
  test_c11_type_queries test_native_array_analysis \
  test_foundation.FoundationTests.test_ast_utf8_byte_positions_and_depth \
  test_foundation.FoundationTests.test_header_same_basename_filtered_and_tu_traversed
```

任务变更仅限公共分析、独立查询、测试及本报告。工作区中遗留的未跟踪重构代码和准备产物未被使用或纳入提交。
