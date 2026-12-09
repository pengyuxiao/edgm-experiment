// Options:   --seed 7011303 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


union U1 {
   int32_t  f0;
   uint64_t  f1;
   const int32_t  f2;
   int16_t  f3;
   int64_t  f4;
   volatile uint64_t  f5;
};

union U2 {
   int32_t  f0;
   int32_t  f1;
   int32_t  f2;
   const volatile uint16_t  f3;
   volatile signed f4 : 27;
   uint32_t  f5;
   volatile int32_t  f6;
   int32_t  f7;
};


static int32_t g_2 = 0xD434678DL;
static int32_t g_5[2][2][3][4] = {{{{0x21E0BEC0L,0xB6B0E1B1L,0L,1L},{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L},{0x21E0BEC0L,0xB6B0E1B1L,0L,1L}},{{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L},{0x21E0BEC0L,0xB6B0E1B1L,0L,1L},{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L}}},{{{0x21E0BEC0L,0xB6B0E1B1L,0L,1L},{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L},{0x21E0BEC0L,0xB6B0E1B1L,0L,1L}},{{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L},{0x21E0BEC0L,0xB6B0E1B1L,0L,1L},{1L,0xB6B0E1B1L,0xB6B0E1B1L,1L}}}};
static volatile int32_t g_6 = 0x9B504DBFL;
static volatile int32_t g_7 = 0x8651162FL;
static volatile int32_t g_8 = (-1L);
static int32_t g_9[3] = {0x411AA84CL,0x411AA84CL,0x411AA84CL};
static volatile int32_t g_10 = (-1L);
static volatile int32_t g_11 = 0xC9208594L;
static volatile int32_t g_12 = 0x0E2BF35DL;
static volatile int32_t g_13 = 0x82BA8D7DL;
static int32_t g_14[3][2][1][2] = {{{{0xCD04CD02L,0x32716399L}},{{0x32716399L,0xCD04CD02L}}},{{{0x32716399L,0x32716399L}},{{0xCD04CD02L,0x32716399L}}},{{{0x32716399L,0xCD04CD02L}},{{0x32716399L,0x32716399L}}}};
static union U1 g_15 = {0L};
static int32_t *g_20 = (void*)0;
static union U2 g_24 = {0L};



static union U1  func_1(void);




static union U1  func_1(void)
{ 
    for (g_2 = 0; (g_2 == 8); g_2 = safe_add_func_uint64_t_u_u(g_2, 4))
    { 
        union U2 **l_21 = (void*)0;
        union U2 *l_23[1][4][3][1] = {{{{&g_24},{&g_24},{&g_24}},{{&g_24},{&g_24},{&g_24}},{{&g_24},{&g_24},{&g_24}},{{&g_24},{&g_24},{&g_24}}}};
        union U2 **l_22 = &l_23[0][0][0][0];
        int i, j, k, l;
        for (g_9[1] = 0; (g_9[1] <= 1); g_9[1] += 1)
        { 
            int32_t *l_19 = &g_2;
            for (g_14[0][0][0][0] = 1; (g_14[0][0][0][0] >= 0); g_14[0][0][0][0] -= 1)
            { 
                return g_15;
            }
            for (g_15.f4 = 1; (g_15.f4 >= 0); g_15.f4 -= 1)
            { 
                uint32_t l_16[4][1][1] = {{{0UL}},{{0x0D3B51ADL}},{{0UL}},{{0x0D3B51ADL}}};
                int i, j, k;
                l_16[3][0][0]--;
                g_20 = l_19;
                if ((*g_20))
                    break;
            }
        }
        (*l_22) = (void*)0;
    }
    return g_15;
}





int main (int argc, char* argv[])
{
    int i, j, k, l;
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    for (i = 0; i < 2; i++)
    {
        for (j = 0; j < 2; j++)
        {
            for (k = 0; k < 3; k++)
            {
                for (l = 0; l < 4; l++)
                {
                    transparent_crc(g_5[i][j][k][l], "g_5[i][j][k][l]", print_hash_value);
                    if (print_hash_value) printf("index = [%d][%d][%d][%d]\n", i, j, k, l);

                }
            }
        }
    }
    transparent_crc(g_6, "g_6", print_hash_value);
    transparent_crc(g_7, "g_7", print_hash_value);
    transparent_crc(g_8, "g_8", print_hash_value);
    for (i = 0; i < 3; i++)
    {
        transparent_crc(g_9[i], "g_9[i]", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    transparent_crc(g_10, "g_10", print_hash_value);
    transparent_crc(g_11, "g_11", print_hash_value);
    transparent_crc(g_12, "g_12", print_hash_value);
    transparent_crc(g_13, "g_13", print_hash_value);
    for (i = 0; i < 3; i++)
    {
        for (j = 0; j < 2; j++)
        {
            for (k = 0; k < 1; k++)
            {
                for (l = 0; l < 2; l++)
                {
                    transparent_crc(g_14[i][j][k][l], "g_14[i][j][k][l]", print_hash_value);
                    if (print_hash_value) printf("index = [%d][%d][%d][%d]\n", i, j, k, l);

                }
            }
        }
    }
    transparent_crc(g_24.f0, "g_24.f0", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
