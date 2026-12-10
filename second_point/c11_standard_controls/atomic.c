#include <stdatomic.h>
static _Atomic(int) value = ATOMIC_VAR_INIT(0);
int atomic_example(void) { return atomic_load(&value); }
