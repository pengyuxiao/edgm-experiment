// Options:   --seed 235671249 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


union U2 {
   uint32_t  f0;
   signed f1 : 28;
   int32_t  f2;
};


static volatile int32_t g_2 = (-7L);
static int32_t g_3 = 0x8EE41B66L;
static int32_t g_15 = 0x5BBBDEBFL;
static union U2 g_16 = {18446744073709551610UL};



static union U2  func_1(void);




static union U2  func_1(void)
{ 
    int32_t *l_14 = &g_15;
    for (g_3 = (-16); (g_3 > (-3)); ++g_3)
    { 
        int64_t l_6 = 0x6173948B0815898FLL;
        int32_t l_7 = 0x28EA3888L;
        int32_t *l_8 = &l_7;
        int32_t *l_9 = &l_7;
        int32_t *l_10[1];
        uint64_t l_11[2];
        int i;
        for (i = 0; i < 1; i++)
            l_10[i] = &l_7;
        for (i = 0; i < 2; i++)
            l_11[i] = 18446744073709551615UL;
        l_7 = l_6;
        --l_11[0];
    }
    (*l_14) &= (3UL ^ g_3);
    return g_16;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_15, "g_15", print_hash_value);
    transparent_crc(g_16.f0, "g_16.f0", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
