// Options:   --seed 1999228357 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int32_t g_4 = (-1L);
static int32_t * volatile g_3[4][4] = {{&g_4,&g_4,&g_4,&g_4},{&g_4,&g_4,&g_4,&g_4},{&g_4,&g_4,&g_4,&g_4},{&g_4,&g_4,&g_4,&g_4}};



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    int32_t l_2 = 1L;
    int32_t *l_5 = (void*)0;
    int32_t *l_6[3][2][1] = {{{&g_4},{&g_4}},{{&g_4},{&g_4}},{{&g_4},{&g_4}}};
    int16_t l_7 = 0x13B2L;
    int32_t l_8 = 0x6C4A87FCL;
    uint32_t l_9 = 0xBD52A284L;
    int i, j, k;
    l_7 = l_2;
    ++l_9;
    return g_4;
}





int main (int argc, char* argv[])
{
    int i, j;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_4, "g_4", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
