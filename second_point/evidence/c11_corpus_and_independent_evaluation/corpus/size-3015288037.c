// Options:   --seed 3015288037 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static uint16_t g_2 = 1UL;
static int32_t g_6 = 0xF0B96CA2L;
static volatile int16_t g_21 = 7L;
static volatile int64_t g_22 = (-1L);
static volatile uint32_t g_23 = 0xC8DDAC0FL;



static int32_t  func_1(void);




static int32_t  func_1(void)
{ 
    int32_t *l_5 = &g_6;
    int32_t *l_7 = &g_6;
    int32_t *l_8 = &g_6;
    int32_t *l_9 = &g_6;
    int32_t *l_10 = &g_6;
    int32_t *l_11 = (void*)0;
    int32_t *l_12 = &g_6;
    int32_t *l_13 = (void*)0;
    int32_t *l_14 = &g_6;
    int32_t *l_15 = &g_6;
    int32_t *l_16 = &g_6;
    int32_t l_17 = 0x9B950315L;
    int32_t *l_18 = &l_17;
    int32_t *l_19 = (void*)0;
    int32_t *l_20[3];
    int i;
    for (i = 0; i < 3; i++)
        l_20[i] = &g_6;
    --g_2;
    g_23++;
    return g_23;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_6, "g_6", print_hash_value);
    transparent_crc(g_21, "g_21", print_hash_value);
    transparent_crc(g_22, "g_22", print_hash_value);
    transparent_crc(g_23, "g_23", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
