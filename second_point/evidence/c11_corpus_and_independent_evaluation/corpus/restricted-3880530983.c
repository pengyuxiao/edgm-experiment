// Options:   --seed 3880530983 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static volatile int32_t g_2 = 9L;
static int32_t g_3[4][1][1] = {{{(-3L)}},{{(-3L)}},{{(-3L)}},{{(-3L)}}};
static volatile int32_t g_7 = 0L;
static int32_t g_11 = (-4L);



static int32_t  func_1(void);




static int32_t  func_1(void)
{ 
    int32_t l_8[2];
    int32_t *l_9 = &g_3[1][0][0];
    int32_t *l_10 = &g_11;
    int i;
    for (i = 0; i < 2; i++)
        l_8[i] = 1L;
    for (g_3[2][0][0] = 18; (g_3[2][0][0] == (-16)); g_3[2][0][0] = safe_sub_func_uint16_t_u_u(g_3[2][0][0], 7))
    { 
        int32_t l_6[1][3];
        int i, j;
        for (i = 0; i < 1; i++)
        {
            for (j = 0; j < 3; j++)
                l_6[i][j] = 0xC044B0BFL;
        }
        for (g_2 = 0; g_2 < 1; g_2 += 1)
        {
            for (g_7 = 0; g_7 < 3; g_7 += 1)
            {
                l_6[g_2][g_7] = 0L;
            }
        }
    }
    (*l_10) &= ((*l_9) = (l_8[0] ^ 0L));
    return (*l_9);
}





int main (int argc, char* argv[])
{
    int i, j, k;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    for (i = 0; i < 4; i++)
    {
        for (j = 0; j < 1; j++)
        {
            for (k = 0; k < 1; k++)
            {
                transparent_crc(g_3[i][j][k], "g_3[i][j][k]", print_hash_value);
                if (print_hash_value) printf("index = [%d][%d][%d]\n", i, j, k);

            }
        }
    }
    transparent_crc(g_7, "g_7", print_hash_value);
    transparent_crc(g_11, "g_11", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
