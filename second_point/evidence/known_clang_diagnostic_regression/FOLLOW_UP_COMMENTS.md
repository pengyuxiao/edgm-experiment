# Follow-up comments for three existing Clang diagnostics

Each section is a separate comment draft for the linked LLVM issue. The examples are variants of the published reproducers. The captures below use LC_ALL=C.

## LLVM #39491

This still reproduces with Clang 22.1.0. The variant uses an int-returning function typedef with a pointer to a char VLA as its parameter. The containing function has a prototype, so the output isolates the typedef diagnostic. [Original report](https://github.com/llvm/llvm-project/issues/39491)

**Minimal Reproducible Example (`test_typedef_vla.c`)**

```c
void check(void)
{
    typedef int callback(char (*)[*]);
    typedef int callback(char (*)[*]);
}
```

**Tested Compilation Configuration**

```bash
/opt/llvm-22.1.0/bin/clang-22 -std=c11 -fsyntax-only -Wall -Wextra -pedantic-errors test_typedef_vla.c
/opt/gcc-15.1.0/bin/gcc -std=c11 -fsyntax-only -Wall -Wextra -pedantic-errors test_typedef_vla.c
```

**Actual Results**

```text
Clang 22.1.0
Exit code: 1
stdout: empty
stderr:
test_typedef_vla.c:4:17: error: typedef redefinition with different types ('int (char (*)[*])' vs 'int (char (*)[*])')
    4 |     typedef int callback(char (*)[*]);
      |                 ^
test_typedef_vla.c:3:17: note: previous definition is here
    3 |     typedef int callback(char (*)[*]);
      |                 ^
1 error generated.

GCC 15.1.0
Exit code: 0
stdout: empty
stderr: empty
```

**Expected Result**

Accept the repeated typedef for this case, consistent with the maintainer’s follow-up interpretation.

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

This still reproduces with Clang 22.1.0 for an explicit nonzero initializer of an atomic int. [Original report](https://github.com/llvm/llvm-project/issues/28814)

**Minimal Reproducible Example (`test_atomic_initializer.c`)**

```c
static _Atomic(int) count = { 7 };
```

**Tested Compilation Configuration**

```bash
/opt/llvm-22.1.0/bin/clang-22 -std=c11 -fsyntax-only test_atomic_initializer.c
/opt/gcc-15.1.0/bin/gcc -std=c11 -fsyntax-only test_atomic_initializer.c
```

**Actual Results**

```text
Clang 22.1.0
Exit code: 1
stdout: empty
stderr:
test_atomic_initializer.c:1:29: error: illegal initializer type '_Atomic(int)'
    1 | static _Atomic(int) count = { 7 };
      |                             ^
1 error generated.

GCC 15.1.0
Exit code: 0
stdout: empty
stderr: empty
```

**Expected Result**

Accept the braced single-expression initializer in this front-end check.
