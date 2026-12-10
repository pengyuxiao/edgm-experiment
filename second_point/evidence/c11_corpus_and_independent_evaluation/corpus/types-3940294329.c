// Options:   --seed 3940294329 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static int32_t g_2 = 0L;



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    int32_t *l_3 = &g_2;
    int32_t *l_4 = &g_2;
    int32_t *l_5 = &g_2;
    int32_t l_6 = 0x46DF37D4L;
    uint16_t l_7 = 0x4F28L;
    uint32_t l_10 = 1UL;
    l_7--;
    return l_10;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
