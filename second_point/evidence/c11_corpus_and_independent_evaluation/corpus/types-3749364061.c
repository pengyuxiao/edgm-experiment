// Options:   --seed 3749364061 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


struct S0 {
   volatile unsigned f0 : 13;
   unsigned f1 : 16;
};


static volatile int32_t g_2 = 1L;
static int32_t g_3 = 0x47B80BE3L;
static volatile int32_t g_7 = (-4L);
static int32_t g_8 = 0xD3AEB590L;
static volatile int32_t g_9 = (-7L);
static int32_t g_10[1] = {0x6FE6D39CL};
static int32_t g_17 = 0L;
static volatile struct S0 g_35 = {18,143};



static int16_t  func_1(void);
static struct S0  func_18(uint64_t  p_19, uint16_t  p_20);
static struct S0  func_21(int32_t  p_22, int32_t * p_23, uint16_t  p_24, int32_t * p_25);




static int16_t  func_1(void)
{ 
    int16_t l_6[4] = {0x60ECL,0x60ECL,0x60ECL,0x60ECL};
    int32_t *l_26 = (void*)0;
    int i;
    for (g_3 = (-4); (g_3 > (-23)); g_3 = safe_sub_func_int16_t_s_s(g_3, 7))
    { 
        for (g_8 = 0; (g_8 <= 3); g_8 += 1)
        { 
            const uint32_t l_15 = 0x85734CB4L;
            for (g_10[0] = 3; (g_10[0] >= 0); g_10[0] -= 1)
            { 
                int32_t *l_16[4][2][3][2] = {{{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}},{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}}},{{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}},{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}}},{{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}},{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}}},{{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}},{{&g_3,&g_8},{&g_3,&g_8},{&g_3,&g_8}}}};
                int i, j, k, l;
                g_17 |= ((0x8B922806L <= (safe_rshift_func_int64_t_s_u((+l_6[g_10[0]]), (!((g_7 >= g_10[0]) > l_15))))) >= (-1L));
                g_17 ^= ((l_6[g_10[0]] = g_3) && (g_10[0] > ((func_18(g_3, ((func_21(l_15, &g_3, l_15, l_26) , g_3) <= g_10[0])) , 1L) ^ 0x9F0AC772L)));
            }
        }
    }
    return g_7;
}



static struct S0  func_18(uint64_t  p_19, uint16_t  p_20)
{ 
    int32_t *l_39[1][2][3][4] = {{{{&g_10[0],&g_10[0],&g_10[0],&g_10[0]},{&g_10[0],&g_10[0],&g_10[0],&g_10[0]},{&g_10[0],&g_10[0],&g_10[0],&g_10[0]}},{{&g_10[0],&g_10[0],&g_10[0],&g_10[0]},{&g_10[0],&g_10[0],&g_10[0],&g_10[0]},{&g_10[0],&g_10[0],&g_10[0],&g_10[0]}}}};
    int i, j, k, l;
    g_9 &= (p_20 && (p_20 != ((0L & (&g_2 == l_39[0][1][2][2])) && g_3)));
    return g_35;
}



static struct S0  func_21(int32_t  p_22, int32_t * p_23, uint16_t  p_24, int32_t * p_25)
{ 
    int32_t *l_27 = (void*)0;
    int32_t *l_28 = &g_17;
    int32_t *l_29 = &g_17;
    int32_t *l_30 = (void*)0;
    int32_t *l_31[1][4] = {{&g_8,&g_8,&g_8,&g_8}};
    uint32_t l_32 = 18446744073709551608UL;
    volatile struct S0 *l_36 = &g_35;
    int i, j;
    --l_32;
    (*l_36) = g_35;
    return g_35;
}





int main (int argc, char* argv[])
{
    int i;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_7, "g_7", print_hash_value);
    transparent_crc(g_8, "g_8", print_hash_value);
    transparent_crc(g_9, "g_9", print_hash_value);
    for (i = 0; i < 1; i++)
    {
        transparent_crc(g_10[i], "g_10[i]", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    transparent_crc(g_17, "g_17", print_hash_value);
    transparent_crc(g_35.f0, "g_35.f0", print_hash_value);
    transparent_crc(g_35.f1, "g_35.f1", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
