// Options:   --seed 1677294789 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int32_t g_3 = (-1L);
static volatile uint32_t g_10 = 9UL;
static uint64_t g_13 = 0x76D9935FF57440E7LL;



static uint16_t  func_1(void);




static uint16_t  func_1(void)
{ 
    int32_t *l_2 = &g_3;
    int32_t *l_4 = &g_3;
    int32_t *l_5 = &g_3;
    int32_t *l_6 = (void*)0;
    int32_t *l_7 = &g_3;
    int32_t *l_8 = &g_3;
    int32_t *l_9[4][3] = {{&g_3,&g_3,&g_3},{&g_3,(void*)0,&g_3},{&g_3,&g_3,&g_3},{&g_3,(void*)0,&g_3}};
    int i, j;
    --g_10;
    g_13 ^= g_3;
    for (g_13 = 28; (g_13 <= 35); g_13 = safe_add_func_int16_t_s_s(g_13, 7))
    { 
        int32_t l_16[3];
        int i;
        for (i = 0; i < 3; i++)
            l_16[i] = 6L;
        (*l_8) &= (l_16[0] , l_16[0]);
    }
    return (*l_5);
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_10, "g_10", print_hash_value);
    transparent_crc(g_13, "g_13", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
