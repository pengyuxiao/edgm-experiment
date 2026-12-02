// Options:   --seed 3893030372 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;


struct S0 {
   unsigned f0 : 27;
};

struct S1 {
   int16_t  f0;
   int32_t  f1;
   const struct S0  f2;
   const uint32_t  f3;
   const uint32_t  f4;
};

struct S4 {
   int32_t  f0;
   int32_t  f1;
   const struct S1  f2;
   volatile signed f3 : 30;
   signed f4 : 7;
};


static uint16_t g_3 = 0x13AFL;
static uint16_t g_6 = 0xB5F7L;
static int32_t g_8[2][4] = {{0x1CE3CB5AL,0x1CE3CB5AL,0x1CE3CB5AL,0x1CE3CB5AL},{0x1CE3CB5AL,0x1CE3CB5AL,0x1CE3CB5AL,0x1CE3CB5AL}};
static int32_t * volatile g_7[3][4][4] = {{{(void*)0,(void*)0,&g_8[0][0],(void*)0},{&g_8[1][2],&g_8[1][2],(void*)0,(void*)0},{&g_8[0][2],&g_8[0][2],(void*)0,&g_8[1][2]},{&g_8[1][2],&g_8[0][3],&g_8[0][0],&g_8[1][2]}},{{(void*)0,&g_8[0][0],&g_8[1][2],&g_8[0][0]},{&g_8[1][2],&g_8[0][0],(void*)0,&g_8[1][2]},{&g_8[0][0],&g_8[0][3],&g_8[1][2],&g_8[1][2]},{(void*)0,&g_8[0][2],&g_8[0][2],(void*)0}},{{(void*)0,&g_8[1][2],&g_8[1][2],(void*)0},{&g_8[0][0],(void*)0,&g_8[1][2],&g_8[0][0]},{&g_8[1][2],(void*)0,&g_8[1][2],&g_8[0][0]},{&g_8[1][2],&g_8[0][2],&g_8[1][2],&g_8[0][3]}}};
static int32_t * volatile g_9 = &g_8[1][2];
static const struct S4 g_10[1][2] = {{{0xE67B38EBL,0x6E2C9BF5L,{0L,-9L,{10622},1UL,0x940C9BA5L},-17563,-7},{0xE67B38EBL,0x6E2C9BF5L,{0L,-9L,{10622},1UL,0x940C9BA5L},-17563,-7}}};



static const struct S4  func_1(void);




static const struct S4  func_1(void)
{ 
    uint16_t *l_2 = &g_3;
    (*g_9) &= ((0x45C1L == ((*l_2)++)) ^ (g_6 && g_6));
    return g_10[0][1];
}





static int b7_32_ace95a006f_1807_2_2_inner_K=0;
static int b7_32_ace95a006f_1807_2_2_inner_core(int b7_32_ace95a006f_1807_2_2_inner_p){
switch(0){case b7_32_ace95a006f_1807_2_2_inner_K:return b7_32_ace95a006f_1807_2_2_inner_p;default:return b7_32_ace95a006f_1807_2_2_inner_p;}
}

typedef int b7_32_ace95a006f_1807_2_2_inner_arg0;
static int b7_32_ace95a006f_1807_2_2_inner_level0(b7_32_ace95a006f_1807_2_2_inner_arg0 v){return b7_32_ace95a006f_1807_2_2_inner_core(v);}
typedef int b7_32_ace95a006f_1807_2_2_inner_arg1;
static int b7_32_ace95a006f_1807_2_2_inner_level1(b7_32_ace95a006f_1807_2_2_inner_arg1 v){return b7_32_ace95a006f_1807_2_2_inner_level0(v);}
static int b7_32_ace95a006f_1807_2_2_inner_route(int v){return b7_32_ace95a006f_1807_2_2_inner_level1(v);}
struct b7_32_ace95a006f_1807_2_2_leaf{int v;};struct b7_32_ace95a006f_1807_2_2_box{struct b7_32_ace95a006f_1807_2_2_leaf leaf;};
static int b7_32_ace95a006f_1807_2_2_route(int v){struct b7_32_ace95a006f_1807_2_2_box b={{v}};return (int)b7_32_ace95a006f_1807_2_2_inner_route((int)b.leaf.v);}
int main (int argc, char* argv[])
{
    int i, j, k;
    int print_hash_value = 0;
    if (b7_32_ace95a006f_1807_2_2_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_3, "g_3", print_hash_value);
    transparent_crc(g_6, "g_6", print_hash_value);
    for (i = 0; i < 2; i++)
    {
        for (j = 0; j < 4; j++)
        {
            transparent_crc(g_8[i][j], "g_8[i][j]", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    for (i = 0; i < 1; i++)
    {
        for (j = 0; j < 2; j++)
        {
            transparent_crc(g_10[i][j].f0, "g_10[i][j].f0", print_hash_value);
            transparent_crc(g_10[i][j].f1, "g_10[i][j].f1", print_hash_value);
            transparent_crc(g_10[i][j].f2.f0, "g_10[i][j].f2.f0", print_hash_value);
            transparent_crc(g_10[i][j].f2.f1, "g_10[i][j].f2.f1", print_hash_value);
            transparent_crc(g_10[i][j].f2.f2.f0, "g_10[i][j].f2.f2.f0", print_hash_value);
            transparent_crc(g_10[i][j].f2.f3, "g_10[i][j].f2.f3", print_hash_value);
            transparent_crc(g_10[i][j].f2.f4, "g_10[i][j].f2.f4", print_hash_value);
            transparent_crc(g_10[i][j].f3, "g_10[i][j].f3", print_hash_value);
            transparent_crc(g_10[i][j].f4, "g_10[i][j].f4", print_hash_value);
            if (print_hash_value) printf("index = [%d][%d]\n", i, j);

        }
    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
