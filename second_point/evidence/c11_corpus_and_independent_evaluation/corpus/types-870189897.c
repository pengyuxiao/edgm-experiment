// Options:   --seed 870189897 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


struct S0 {
   unsigned f0 : 3;
   signed f1 : 14;
   signed f2 : 25;
};


static volatile int32_t g_2 = 0x5A136951L;
static volatile int32_t g_3 = 8L;
static int32_t g_4 = 0x57BF5CD5L;
static uint16_t g_22 = 65531UL;
static int32_t g_26 = 0x217C7128L;



static int16_t  func_1(void);
static int32_t  func_7(uint32_t  p_8, struct S0  p_9, uint16_t  p_10);




static int16_t  func_1(void)
{ 
    struct S0 l_11[1] = {{1,31,5104}};
    int32_t *l_28[1];
    uint32_t l_29 = 18446744073709551607UL;
    int i;
    for (i = 0; i < 1; i++)
        l_28[i] = &g_4;
    for (g_4 = (-15); (g_4 < 26); ++g_4)
    { 
        int16_t l_20 = (-3L);
        uint16_t *l_21 = &g_22;
        int32_t *l_25 = &g_26;
        (*l_25) = func_7(g_3, l_11[0], ((*l_21) |= ((g_4 == (safe_add_func_uint16_t_u_u(((safe_mod_func_int64_t_s_s((safe_div_func_int32_t_s_s((safe_div_func_uint32_t_u_u(g_4, g_4)), l_11[0].f1)), 1L)) ^ l_20), 0x29C4L))) , g_4)));
        if (g_4)
        { 
            int32_t **l_27 = &l_25;
            (*l_27) = (void*)0;
        }
        else
        { 
            return l_11[0].f1;
        }
    }
    ++l_29;
    return g_22;
}



static int32_t  func_7(uint32_t  p_8, struct S0  p_9, uint16_t  p_10)
{ 
    for (p_10 = 0; (p_10 <= 6); p_10 = safe_add_func_int16_t_s_s(p_10, 1))
    { 
        if (p_10)
            break;
    }
    return g_22;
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
    transparent_crc(g_4, "g_4", print_hash_value);
    transparent_crc(g_22, "g_22", print_hash_value);
    transparent_crc(g_26, "g_26", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
