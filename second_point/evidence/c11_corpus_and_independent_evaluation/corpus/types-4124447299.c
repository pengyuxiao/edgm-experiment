// Options:   --seed 4124447299 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static volatile int32_t g_3[4] = {4L,4L,4L,4L};
static volatile int32_t g_4 = 0xF6802998L;
static int32_t g_5 = 0x21E9C96CL;



static uint64_t  func_1(void);




static uint64_t  func_1(void)
{ 
    int32_t l_2[4][4][3] = {{{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L},{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L}},{{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L},{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L}},{{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L},{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L}},{{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L},{1L,1L,1L},{0x28FBC781L,0x9E923E64L,0x28FBC781L}}};
    int i, j, k;
    for (g_5 = 2; (g_5 >= 0); g_5 -= 1)
    { 
        return g_3[0];
    }
    return g_3[3];
}





int main (int argc, char* argv[])
{
    int i;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    for (i = 0; i < 4; i++)
    {
        transparent_crc(g_3[i], "g_3[i]", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    transparent_crc(g_4, "g_4", print_hash_value);
    transparent_crc(g_5, "g_5", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
