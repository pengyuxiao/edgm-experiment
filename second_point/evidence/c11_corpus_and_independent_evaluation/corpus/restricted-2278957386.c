// Options:   --seed 2278957386 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


struct S1 {
   const uint32_t  f0;
   int32_t  f1;
};


static int32_t g_3 = 0xA6C9CD49L;
static int32_t g_4 = 0xBCE008FBL;



static int32_t  func_1(void);




static int32_t  func_1(void)
{ 
    uint32_t l_2[4][3] = {{0x5D0D658EL,0UL,0UL},{0x2D2C87A7L,0UL,0x2D2C87A7L},{0x1509CF13L,0x5D0D658EL,0UL},{0x1509CF13L,0x1509CF13L,0x5D0D658EL}};
    int i, j;
    for (g_3 = 0; g_3 < 4; g_3 += 1)
    {
        for (g_4 = 0; g_4 < 3; g_4 += 1)
        {
            l_2[g_3][g_4] = 1UL;
        }
    }
    return l_2[1][0];
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_4, "g_4", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
