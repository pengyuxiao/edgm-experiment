// Options:   --seed 1548452772 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


union U0 {
   int16_t  f0;
   const volatile int64_t  f1;
};


static int64_t g_3 = 0x990069F30CC2FDCBLL;
static int64_t g_5 = 0x3D47941CE3CB5AF9LL;
static union U0 g_9[2] = {{9L},{9L}};



static union U0  func_1(void);




static union U0  func_1(void)
{ 
    int32_t *l_2[1][3];
    int32_t l_4[4][2][2] = {{{(-4L),9L},{0L,0L}},{{0L,9L},{(-4L),0x9864BA8BL}},{{9L,0x9864BA8BL},{(-4L),9L}},{{0L,0L},{0L,9L}}};
    uint64_t l_6 = 0xE91B76E1EE67B38ELL;
    int i, j, k;
    for (i = 0; i < 1; i++)
    {
        for (j = 0; j < 3; j++)
            l_2[i][j] = (void*)0;
    }
    ++l_6;
    return g_9[0];
}





int main (int argc, char* argv[])
{
    int i;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_5, "g_5", print_hash_value);
    for (i = 0; i < 2; i++)
    {
        transparent_crc(g_9[i].f0, "g_9[i].f0", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
