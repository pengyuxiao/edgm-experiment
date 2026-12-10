// Options:   --seed 784505782 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int32_t g_4[1][2][2] = {{{0xDF603FA7L,0xDF603FA7L},{0xDF603FA7L,0xDF603FA7L}}};
static int32_t * volatile g_3 = &g_4[0][0][0];
static int32_t g_6 = 0x21591249L;



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    uint32_t l_2 = 0xF01C0890L;
    int32_t *l_5 = &g_6;
    (*g_3) = l_2;
    (*l_5) |= (*g_3);
    return (*l_5);
}





int main (int argc, char* argv[])
{
    int i, j, k;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    for (i = 0; i < 1; i++)
    {
        for (j = 0; j < 2; j++)
        {
            for (k = 0; k < 2; k++)
            {
                transparent_crc(g_4[i][j][k], "g_4[i][j][k]", print_hash_value);
                if (print_hash_value) printf("index = [%d][%d][%d]\n", i, j, k);

            }
        }
    }
    transparent_crc(g_6, "g_6", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
