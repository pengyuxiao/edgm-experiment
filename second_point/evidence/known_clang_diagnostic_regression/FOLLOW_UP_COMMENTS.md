# Follow-up comments for three existing Clang diagnostics

Each section is a separate comment draft for the linked LLVM issue. The examples are variants of the published reproducers. The captures below use LC_ALL=C.

## LLVM #39491

Clang 22.1.0 also reproduces the diagnostic when a single file-scope declaration has two comma-separated declarators for the same function-pointer typedef. The function takes a pointer to a VLA of unspecified size. [Original report](https://github.com/llvm/llvm-project/issues/39491)

**Minimal Reproducible Example (`test_typedef_callback.c`)**

```c
typedef int (*RowHandler)(short (*)[*]),
            (*RowHandler)(short (*)[*]);
```

**Tested Compilation Configuration**

```bash
/opt/llvm-22.1.0/bin/clang-22 -std=c11 -fsyntax-only -Wall -Wextra -pedantic-errors test_typedef_callback.c
/opt/gcc-15.1.0/bin/gcc -std=c11 -fsyntax-only -Wall -Wextra -pedantic-errors test_typedef_callback.c
```

**Actual Results**

```text
Clang 22.1.0
Exit code: 1
stdout: empty
stderr:
test_typedef_callback.c:2:15: error: typedef redefinition with different types ('int (*)(short (*)[*])' vs 'int (*)(short (*)[*])')
    2 |             (*RowHandler)(short (*)[*]);
      |               ^
test_typedef_callback.c:1:15: note: previous definition is here
    1 | typedef int (*RowHandler)(short (*)[*]),
      |               ^
1 error generated.

GCC 15.1.0
Exit code: 0
stdout: empty
stderr: empty
```

**Expected Result**

Accept the two identical function-pointer typedef declarators under the same interpretation discussed for the original case.

## LLVM #39272

This still reproduces with Clang 22.1.0. The variant uses a named parameter and has no main function. [Original report](https://github.com/llvm/llvm-project/issues/39272)

**Minimal Reproducible Example (`test_prototype_tag.c`)**

```c
struct Node;

void register_node(struct Argument {
    struct Node {
        char byte;
    } *head;
} arg);

struct Node {
    long count;
};
```

**Tested Compilation Configuration**

```bash
/opt/llvm-22.1.0/bin/clang-22 -std=c11 -fsyntax-only -pedantic-errors -w test_prototype_tag.c
/opt/gcc-15.1.0/bin/gcc -std=c11 -fsyntax-only -pedantic-errors -w test_prototype_tag.c
```

**Actual Results**

```text
Clang 22.1.0
Exit code: 1
stdout: empty
stderr:
test_prototype_tag.c:9:8: error: redefinition of 'Node'
    9 | struct Node {
      |        ^
test_prototype_tag.c:4:12: note: previous definition is here
    4 |     struct Node {
      |            ^
1 error generated.

GCC 15.1.0
Exit code: 0
stdout: empty
stderr: empty
```

**Expected Result**

Accept the translation unit. The tag defined inside the function prototype has prototype scope. The later file-scope definition completes the file-scope forward declaration under C11 6.2.1p4 and 6.7.2.3p4–p6.

## LLVM #28814

Clang 22.1.0 also reproduces the diagnostic when a designated aggregate initializer initializes an atomic struct member. [Original report](https://github.com/llvm/llvm-project/issues/28814)

**Minimal Reproducible Example (`test_atomic_member.c`)**

```c
struct Meter {
    _Atomic(int) samples;
};

struct Meter meter = { .samples = { 7 } };
```

**Tested Compilation Configuration**

```bash
/opt/llvm-22.1.0/bin/clang-22 -std=c11 -fsyntax-only test_atomic_member.c
/opt/gcc-15.1.0/bin/gcc -std=c11 -fsyntax-only test_atomic_member.c
```

**Actual Results**

```text
Clang 22.1.0
Exit code: 1
stdout: empty
stderr:
test_atomic_member.c:5:35: error: illegal initializer type '_Atomic(int)'
    5 | struct Meter meter = { .samples = { 7 } };
      |                                   ^
1 error generated.

GCC 15.1.0
Exit code: 0
stdout: empty
stderr:
test_atomic_member.c:5:8: warning: braces around scalar initializer
    5 | struct Meter meter = { .samples = { 7 } };
      |        ^~~~~
test_atomic_member.c:5:8: note: (near initialization for 'meter.samples')
```

**Expected Result**

Accept the braced single-expression initializer for the atomic scalar member.
