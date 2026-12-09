// Options:   --seed 7011307 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static volatile int32_t g_2[3][3] = {{0x09B2B534L,0x09B2B534L,0x09B2B534L},{0x8FE7528AL,0x85EA6EDAL,0x8FE7528AL},{0x09B2B534L,0x09B2B534L,0x09B2B534L}};
static int32_t g_3[4][2] = {{0x753F3AC9L,0xAD8EA5F3L},{0xAD8EA5F3L,0x753F3AC9L},{0xAD8EA5F3L,0xAD8EA5F3L},{0x753F3AC9L,0xAD8EA5F3L}};



static const uint64_t  func_1(void);




static const uint64_t  func_1(void)
{ 
    const uint32_t l_7 = 0x3BED162CL;
    int32_t l_9[3];
    const uint32_t l_10 = 0x9FACD4A7L;
    int i;
    for (i = 0; i < 3; i++)
        l_9[i] = 0x4AAFBEBFL;
    for (g_3[1][1] = 0; (g_3[1][1] <= 15); g_3[1][1]++)
    { 
        int32_t l_8 = (-3L);
        l_9[1] = ((~l_7) < l_8);
    }
    return l_10;
}





int main (int argc, char* argv[])
{
    int i, j;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    for (i = 0; i < 3; i++)
    {
        for (j = 0; j < 3; j++)
        {
            transparent_crc(g_2[i][j], "g_2[i][j]", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    for (i = 0; i < 4; i++)
    {
        for (j = 0; j < 2; j++)
        {
            transparent_crc(g_3[i][j], "g_3[i][j]", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
