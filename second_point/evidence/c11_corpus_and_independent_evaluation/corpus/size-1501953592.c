// Options:   --seed 1501953592 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


struct S2 {
   unsigned f0 : 7;
   unsigned f1 : 22;
   volatile unsigned f2 : 10;
   unsigned f3 : 15;
};

struct S5 {
   volatile uint64_t  f0;
};


static struct S5 g_2[3][2] = {{{18446744073709551615UL},{3UL}},{{3UL},{18446744073709551615UL}},{{3UL},{3UL}}};
static int32_t g_3 = (-1L);
static volatile int32_t g_4 = 0L;
static struct S2 g_5 = {3,43,11,167};



static struct S2  func_1(void);




static struct S2  func_1(void)
{ 
    for (g_3 = 0; g_3 < 3; g_3 += 1)
    {
        for (g_4 = 0; g_4 < 2; g_4 += 1)
        {
            struct S5 tmp = {0xF9C77509CB0BEFCDLL};
            g_2[g_3][g_4] = tmp;
        }
    }
    return g_5;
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
        for (j = 0; j < 2; j++)
        {
            transparent_crc(g_2[i][j].f0, "g_2[i][j].f0", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_4, "g_4", print_hash_value);
    transparent_crc(g_5.f0, "g_5.f0", print_hash_value);
    transparent_crc(g_5.f1, "g_5.f1", print_hash_value);
    transparent_crc(g_5.f2, "g_5.f2", print_hash_value);
    transparent_crc(g_5.f3, "g_5.f3", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
