// Options:   --seed 3548300997 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static int32_t g_4 = (-1L);
static int32_t * volatile g_3 = &g_4;
static int32_t g_17[3][3] = {{1L,(-6L),1L},{1L,(-6L),1L},{1L,(-6L),1L}};
static int32_t * volatile g_21 = (void*)0;



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    const int32_t l_2 = 0x860B4FFBL;
    int32_t *l_5 = (void*)0;
    int32_t *l_6 = (void*)0;
    int32_t *l_7 = &g_4;
    int32_t *l_8 = &g_4;
    int32_t *l_9 = (void*)0;
    int32_t *l_10 = &g_4;
    uint16_t l_11 = 0x085CL;
lbl_18:
    (*g_3) = l_2;
    ++l_11;
    for (l_11 = (-5); (l_11 >= 5); l_11++)
    { 
        uint64_t l_16[3];
        int64_t l_19 = 0L;
        int32_t *l_22 = &g_17[2][0];
        int i;
        for (i = 0; i < 3; i++)
            l_16[i] = 0UL;
        for (g_4 = 0; (g_4 <= 2); g_4 += 1)
        { 
            int32_t *l_20 = &g_17[1][1];
            int i;
            for (g_17[1][1] = 2; (g_17[1][1] >= 0); g_17[1][1] -= 1)
            { 
                if (l_2)
                    goto lbl_18;
                l_19 = 0xA32A17D0L;
            }
            (*l_20) ^= (65531UL && l_16[g_4]);
        }
        (*l_22) &= (*l_7);
    }
    return (*l_7);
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
    for (i = 0; i < 3; i++)
    {
        for (j = 0; j < 3; j++)
        {
            transparent_crc(g_17[i][j], "g_17[i][j]", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
