# C11 诊断独立盲审表

请先根据给定源码和条款判断原程序与变体，再审阅对应消息。分别填写类别、主定位和消息明示事实。每行可填 `正确 / 不正确 / 无法判断 / 未表达`，并用一句话写出条款、所指的源码对象或证据缺口。若消息无列的规范义务，请评价其定位是否指向合理的源码对象，并标明采用的标准或项目政策。相同源码的两条观测共用一份程序判断，但各自填写。未展示的原程序其余部分保持原样。

审核员 ______　日期 ______　所用标准版本 ______

## 程序甲

原程序相关部分，原有 `g_3` 定义在第 40 行，追加结构在第 372–373 行。

```c
static const int32_t g_3 = 0xA88E00F6L;
/* 中间源码省略。 */
enum { edgm_bound_ice_062c1dd335d0 = sizeof(g_3) };
_Static_assert(edgm_bound_ice_062c1dd335d0, "existing scalar size");
```

变体将追加的枚举声明换为下列普通对象声明，断言使用保持原样。

```c
static int edgm_bound_ice_062c1dd335d0=sizeof(g_3);
_Static_assert(edgm_bound_ice_062c1dd335d0, "existing scalar size");
```

相关条款 §6.5.3.4p2、§6.6p6、§6.7.10p2、§5.1.1.3p1。请评估两个程序中断言操作数的性质，以及主坐标实际指向哪个对象。 [N1570](https://www.sigbus.info/n1570)

| 编号 | 真实诊断与物理坐标 | 类别 | 主定位 | 内容 | 依据 |
|---|---|---|---|---|---|
| B01 | GCC 15.1.0，373:16，`error: expression in static assertion is not constant` | ____ | ____ | ____ | ____ |
| B02 | Clang 22.1.0，373:16，`error: static assertion expression is not an integral constant expression` | ____ | ____ | ____ | ____ |

## 程序乙

原程序相关部分，原有 `g_2` 在第 15 行，追加结构在第 517–518 行。

```c
static int32_t g_2 = (-1L);
/* 中间源码省略。 */
enum { edgm_bound_ice_ea79c8bd5595 = sizeof(g_2) };
_Static_assert(edgm_bound_ice_ea79c8bd5595, "existing scalar size");
```

变体相关部分。

```c
static int edgm_bound_ice_ea79c8bd5595=sizeof(g_2);
_Static_assert(edgm_bound_ice_ea79c8bd5595, "existing scalar size");
```

相关条款 §6.5.3.4p2、§6.6p6、§6.7.10p2、§5.1.1.3p1。请分别评价诊断对断言的分类、定位角色及明示事实。 [N1570](https://www.sigbus.info/n1570)

| 编号 | 真实诊断与物理坐标 | 类别 | 主定位 | 内容 | 依据 |
|---|---|---|---|---|---|
| B03 | GCC 15.1.0，518:16，`error: expression in static assertion is not constant` | ____ | ____ | ____ | ____ |
| B04 | Clang 22.1.0，518:16，`error: static assertion expression is not an integral constant expression` | ____ | ____ | ____ | ____ |

## 程序丙

原程序相关部分，原有 `g_2` 在第 17 行，追加结构在第 59–60 行。

```c
static int32_t g_2 = 1L;
/* 中间源码省略。 */
enum { edgm_bound_ice_dd01cbb01571 = sizeof(g_2) };
_Static_assert(edgm_bound_ice_dd01cbb01571, "existing scalar size");
```

变体相关部分。

```c
static int edgm_bound_ice_dd01cbb01571=sizeof(g_2);
_Static_assert(edgm_bound_ice_dd01cbb01571, "existing scalar size");
```

相关条款 §6.5.3.4p2、§6.6p6、§6.7.10p2、§5.1.1.3p1。请分别评价诊断类别、位置及断言内容。 [N1570](https://www.sigbus.info/n1570)

| 编号 | 真实诊断与物理坐标 | 类别 | 主定位 | 内容 | 依据 |
|---|---|---|---|---|---|
| B05 | GCC 15.1.0，60:16，`error: expression in static assertion is not constant` | ____ | ____ | ____ | ____ |
| B06 | Clang 22.1.0，60:16，`error: static assertion expression is not an integral constant expression` | ____ | ____ | ____ | ____ |

## 程序丁

原程序与变体均为两行。原程序第一行为 `struct R {unsigned int m;};`，变体如下。

```c
struct R {unsigned int m:1;};
int f(void){struct R r={0}; return sizeof(r.m);}
```

第二行等宽坐标辅助，数字表示 1 起算的列。

```text
         1         2         3         4
1234567890123456789012345678901234567890123456
int f(void){struct R r={0}; return sizeof(r.m);}
                                         ^
```

相关条款 §6.7.2.1p4–5、§6.5.3.4p1、§5.1.1.3p1。请说明主坐标实际指向的对象、该对象能否用于表达这项诊断，以及还有哪些可能的语义归因位置。项目精确列政策建议可另填。 [N1570](https://www.sigbus.info/n1570)

| 编号 | 真实诊断与物理坐标 | 类别 | 主定位 | 内容 | 依据 |
|---|---|---|---|---|---|
| B07 | GCC 15.1.0，2:42，`error: 'sizeof' applied to a bit-field` | ____ | ____ | ____ | ____ |
| B08 | Clang 22.1.0，2:42，`error: invalid application of 'sizeof' to bit-field` | ____ | ____ | ____ | ____ |

可选的项目位置合同意见 ________________________
