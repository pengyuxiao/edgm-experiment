// Options:   --seed 3688601189 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


union U2 {
   const volatile int32_t  f0;
   uint64_t  f1;
   unsigned f2 : 4;
   const volatile uint64_t  f3;
   const uint16_t  f4;
};


static int32_t g_2 = 1L;
static int64_t g_6 = (-1L);
static volatile uint32_t g_7 = 0xF145BA13L;
static union U2 g_10 = {-4L};



static union U2  func_1(void);




static union U2  func_1(void)
{ 
    int32_t *l_3 = (void*)0;
    int32_t *l_4 = &g_2;
    int32_t *l_5[1][4][2] = {{{(void*)0,(void*)0},{(void*)0,(void*)0},{(void*)0,(void*)0},{(void*)0,(void*)0}}};
    int i, j, k;
    ++g_7;
    return g_10;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_6, "g_6", print_hash_value);
    transparent_crc(g_7, "g_7", print_hash_value);
    transparent_crc(g_10.f0, "g_10.f0", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}


enum { edgm_bound_ice_dd01cbb01571 = sizeof(g_2) };
_Static_assert(edgm_bound_ice_dd01cbb01571, "existing scalar size");
