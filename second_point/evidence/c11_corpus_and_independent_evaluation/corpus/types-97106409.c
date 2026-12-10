// Options:   --seed 97106409 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


struct S0 {
   uint16_t  f0;
};

union U1 {
   int32_t  f0;
   volatile uint64_t  f1;
   int32_t  f2;
   int32_t  f3;
   volatile int64_t  f4;
};


static struct S0 g_3[3] = {{65530UL},{65530UL},{65530UL}};
static struct S0 *g_2[2] = {&g_3[2],&g_3[2]};
static union U1 g_4[3][3] = {{{0L},{0xB87D0FA5L},{0L}},{{0x6C74AA0DL},{0x6C74AA0DL},{0x6C74AA0DL}},{{0L},{0xB87D0FA5L},{0L}}};



static union U1  func_1(void);




static union U1  func_1(void)
{ 
    g_2[1] = (void*)0;
    return g_4[1][1];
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
        transparent_crc(g_3[i].f0, "g_3[i].f0", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    for (i = 0; i < 3; i++)
    {
        for (j = 0; j < 3; j++)
        {
            transparent_crc(g_4[i][j].f0, "g_4[i][j].f0", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
