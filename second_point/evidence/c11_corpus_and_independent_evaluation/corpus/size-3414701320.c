// Options:   --seed 3414701320 --concise --no-packed-struct --max-block-depth 5 --max-block-size 4 --max-expr-complexity 8 --max-funcs 10 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int32_t g_3 = 0L;
static int16_t g_8 = 0x0C54L;
static volatile int32_t g_9[4] = {0x4FFD8143L,0x4FFD8143L,0x4FFD8143L,0x4FFD8143L};



static uint16_t  func_1(void);




static uint16_t  func_1(void)
{ 
    int32_t *l_2 = &g_3;
    int32_t *l_4 = &g_3;
    int32_t l_5 = 0xD4EA6801L;
    int32_t *l_6 = (void*)0;
    int32_t *l_7[4] = {&g_3,&g_3,&g_3,&g_3};
    uint32_t l_10 = 18446744073709551607UL;
    int32_t *l_13[2];
    int32_t **l_14 = &l_7[1];
    int64_t l_15 = 0x45CB296AD982FC9ALL;
    uint16_t l_16[2];
    int i;
    for (i = 0; i < 2; i++)
        l_13[i] = &l_5;
    for (i = 0; i < 2; i++)
        l_16[i] = 9UL;
    l_10--;
    (*l_14) = l_13[1];
    --l_16[1];
    return g_9[3];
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
    transparent_crc(g_8, "g_8", print_hash_value);
    for (i = 0; i < 4; i++)
    {
        transparent_crc(g_9[i], "g_9[i]", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
