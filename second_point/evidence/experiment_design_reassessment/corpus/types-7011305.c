// Options:   --seed 7011305 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;



static volatile int32_t g_2 = 0L;
static int32_t g_3 = 0x915A1369L;
static int32_t * volatile g_12 = (void*)0;
static int32_t g_14 = 0xE885DC1BL;
static int32_t * volatile g_15 = &g_14;



static int16_t  func_1(void);




static int16_t  func_1(void)
{ 
    uint16_t l_11 = 1UL;
    for (g_3 = (-13); (g_3 >= (-8)); g_3 = safe_add_func_int16_t_s_s(g_3, 6))
    { 
        int16_t l_10 = 0x5166L;
        int32_t *l_13 = &g_14;
        (*l_13) = (safe_mul_func_uint64_t_u_u(((((safe_lshift_func_uint32_t_u_u(l_10, 20)) & l_11) > (l_10 | (((0xEEA53061ECE3051ELL <= g_3) & l_10) <= l_10))) , l_11), g_2));
    }
    (*g_15) &= ((void*)0 == &g_3);
    return l_11;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_14, "g_14", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
