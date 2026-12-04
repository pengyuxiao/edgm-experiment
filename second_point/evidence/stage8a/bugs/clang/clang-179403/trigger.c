#include <stdint.h>
#include <stdatomic.h>

int test(atomic_size_t a, atomic_size_t b) {
    return a != b;
}

atomic_size_t foo(atomic_size_t a) {
    return a;
}

int test_OK(atomic_size_t a, atomic_size_t b) {
    atomic_size_t c = foo(a);
    return c != b;
}

int test_error(atomic_size_t a, atomic_size_t b) {
    return foo(a) != b;
}

