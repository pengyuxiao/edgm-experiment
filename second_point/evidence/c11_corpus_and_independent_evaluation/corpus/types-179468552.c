// Options:   --seed 179468552 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


struct S2 {
   uint16_t  f0;
   int64_t  f1;
};


static uint64_t g_3[2][4][3] = {{{1UL,0x21F1EB32A831D26ELL,1UL},{2UL,18446744073709551615UL,2UL},{1UL,0x21F1EB32A831D26ELL,1UL},{2UL,18446744073709551615UL,2UL}},{{1UL,0x21F1EB32A831D26ELL,1UL},{2UL,18446744073709551615UL,2UL},{1UL,0x21F1EB32A831D26ELL,1UL},{2UL,18446744073709551615UL,2UL}}};
static int32_t g_7 = 0xC70AB227L;



static struct S2  func_1(void);




static struct S2  func_1(void)
{ 
    uint64_t *l_2 = &g_3[0][0][0];
    int32_t *l_6[4][4][4][3] = {{{{(void*)0,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}},{{(void*)0,&g_7,&g_7},{(void*)0,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7}},{{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}}},{{{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7}},{{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}}},{{{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7}}},{{{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7},{&g_7,&g_7,&g_7}},{{&g_7,&g_7,&g_7},{&g_7,&g_7,&g_7},{&g_7,(void*)0,&g_7},{&g_7,(void*)0,&g_7}}}};
    struct S2 l_8 = {0x1438L,1L};
    int i, j, k, l;
    g_7 |= ((--(*l_2)) ^ (-5L));
    return l_8;
}





int main (int argc, char* argv[])
{
    int i, j, k;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    for (i = 0; i < 2; i++)
    {
        for (j = 0; j < 4; j++)
        {
            for (k = 0; k < 3; k++)
            {
                transparent_crc(g_3[i][j][k], "g_3[i][j][k]", print_hash_value);
                if (print_hash_value) printf("index = [%d][%d][%d]\n", i, j, k);

            }
        }
    }
    transparent_crc(g_7, "g_7", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
