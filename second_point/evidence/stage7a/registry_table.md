# MR01—MR60最终状态

| 编号 | 原策略 | 状态 | 完整验收 | 说明 |
|---|---|---|---|---|
| MR01 | 位域地址属性传播 | REUSED_EXISTING_IMPLEMENTATION | 是 |  |
| MR02 | typedef间接调用冲突 | REUSED_EXISTING_IMPLEMENTATION | 是 |  |
| MR03 | 聚合可修改性传播 | REUSED_EXISTING_IMPLEMENTATION | 是 |  |
| MR04 | 多级指针解引用失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR05 | 多维数组维度传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR06 | 函数参数数量传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR07 | 函数形参类型传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR08 | 函数返回值传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR09 | 结构体身份重定向 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR10 | 聚合条件表达式冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR11 | 隐式赋值转换失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR12 | 算术操作类型传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR13 | goto作用域侵入 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR14 | switch作用域侵入 | IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED | 否 | Target error reported; minimal/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; minimal/clang:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/clang:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH. Exact raw positions retained; no compiler defect confirmed. |
| MR15 | case整数转换碰撞 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR16 | 不完整类型时序传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR17 | 递归记录包含冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR18 | 静态初始化常量失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR19 | 跨声明复合数组冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR20 | 指定初始化类型传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR21 | 泛型关联类型碰撞 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR22 | 泛型匹配丢失 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR23 | 泛型关联不完整化 | IMPLEMENTED_ERROR_ONLY_LIMITED | 否 | C11 incomplete generic association is accepted as a later-standard extension under the fixed error-only flags. |
| MR24 | 泛型关联VM化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR25 | 泛型结果可调用性变化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR26 | 泛型结果可修改性变化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR27 | 泛型结果的成员属性变化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR28 | 泛型未选分支语义失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR29 | 静态断言尺寸传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR30 | 静态断言对齐传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR31 | 静态断言ICE属性丢失 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR32 | case常量表达式失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR33 | 数组界限负值传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR34 | 枚举可表示性破坏 | IMPLEMENTED_ERROR_ONLY_LIMITED | 否 | Int-out-of-range enumerator accepted without error under -std=c11 -w; do not force an invalid oversized literal or add -pedantic-errors. |
| MR35 | 合法位宽依赖失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR36 | 位域宽度ICE失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR37 | 位域尺寸查询失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR38 | 对齐值合法性传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR39 | 自然对齐约束冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR40 | 对齐与存储类别冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR41 | 寄存器地址属性传播 | IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED | 否 | Target error reported; minimal/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH. Exact raw positions retained; no compiler defect confirmed. |
| MR42 | VM类型链接属性冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR43 | VM类型文件作用域冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR44 | VLA静态存储期冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR45 | VLA初始化约束冲突 | IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED | 否 | Target error reported; minimal/clang:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/clang:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH. Exact raw positions retained; no compiler defect confirmed. |
| MR46 | VLA记录成员传播 | IMPLEMENTED_ERROR_ONLY_LIMITED | 否 | GCC accepts VM record members as a documented GNU extension; Clang rejects. Error-only dual validation is not available. |
| MR47 | VLA复合字面量冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR48 | 数组元素类型不完整化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR49 | 数组元素函数化 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR50 | 函数返回数组传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR51 | 函数返回函数传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR52 | 原子类型重复限定 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR53 | 原子数组类型冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR54 | 原子函数类型冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR55 | restrict限定属性失效 | IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED | 否 | Target error reported; minimal/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH. Exact raw positions retained; no compiler defect confirmed. |
| MR56 | restrict函数指针冲突 | IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED | 否 | Target error reported; minimal/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH; enriched/gcc:MISSING_TARGET_DIAGNOSTIC,TARGET_LOCATION_MISMATCH. Exact raw positions retained; no compiler defect confirmed. |
| MR57 | 复合字面量完整性失效 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR58 | 线程存储期跨声明冲突 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR59 | 多约束位域属性传播 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
| MR60 | 多机制泛型与常量约束组合 | IMPLEMENTED_STRICT_VALIDATED | 是 |  |
