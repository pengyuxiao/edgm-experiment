// Options:   --seed 2278957386 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static int32_t g_3[3][1] = {{0L},{0L},{0L}};
static int32_t *g_5 = &g_3[2][0];
static int32_t ** volatile g_4[2][1] = {{&g_5},{&g_5}};
static int32_t ** volatile g_6 = &g_5;



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    int32_t *l_2 = &g_3[2][0];
    int32_t *l_7 = (void*)0;
    int32_t *l_8[1][2];
    int32_t l_9 = 0x49FCFBCEL;
    uint32_t l_10 = 0xF592758EL;
    int i, j;
    for (i = 0; i < 1; i++)
    {
        for (j = 0; j < 2; j++)
            l_8[i][j] = &g_3[2][0];
    }
    (*g_6) = l_2;
    l_10++;
    return g_3[2][0];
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
        for (j = 0; j < 1; j++)
        {
            transparent_crc(g_3[i][j], "g_3[i][j]", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
