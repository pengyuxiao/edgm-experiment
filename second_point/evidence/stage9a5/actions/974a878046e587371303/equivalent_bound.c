// Options:   --seed 851317694 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


struct S0 {
   volatile uint32_t  f0;
};


static struct S0 g_2[1] = {{0x504CD453L}};
static volatile int32_t g_3 = 5L;
static int32_t g_4[( 1 )][2][3] = {{{0x83111738L,0x83111738L,0x83111738L},{1L,1L,1L}}};



static uint16_t  func_1(void);
static int32_t  func_5(int64_t  p_6);




static uint16_t  func_1(void)
{ 
    uint32_t l_8 = 0xC7DCD66AL;
    int32_t l_9 = 0xB7AB61B5L;
    for (g_4[0][1][2] = 0; (g_4[0][1][2] >= 0); g_4[0][1][2] -= 1)
    { 
        int32_t l_7 = 0x13244D51L;
        l_9 |= func_5((((l_8 = l_7) , g_3) , 0xFFAF07207182B474LL));
        if (l_7)
            break;
    }
    return l_8;
}



static int32_t  func_5(int64_t  p_6)
{ 
    return g_4[0][1][0];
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
        transparent_crc(g_2[i].f0, "g_2[i].f0", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    transparent_crc(g_3, "g_3", print_hash_value);
    for (i = 0; i < 1; i++)
    {
        for (j = 0; j < 2; j++)
        {
            for (k = 0; k < 3; k++)
            {
                transparent_crc(g_4[i][j][k], "g_4[i][j][k]", print_hash_value);
                if (print_hash_value) printf("index = [%d][%d][%d]\n", i, j, k);

            }
        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
