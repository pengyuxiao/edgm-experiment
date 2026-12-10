#include <stddef.h>
size_t vla_size(unsigned int n)
{
    if (n < 1 || n > 16)
        return 0;
    int a[n];
    return sizeof a;
}
