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





struct b7_09_dd01cbb015_886_1_3_inner_A {int v;};struct b7_09_dd01cbb015_886_1_3_inner_B {int other;};typedef struct b7_09_dd01cbb015_886_1_3_inner_B b7_09_dd01cbb015_886_1_3_inner_T;
static int b7_09_dd01cbb015_886_1_3_inner_core(int b7_09_dd01cbb015_886_1_3_inner_p){
b7_09_dd01cbb015_886_1_3_inner_T a={b7_09_dd01cbb015_886_1_3_inner_p}; return a.v;
}

typedef int b7_09_dd01cbb015_886_1_3_inner_arg0;
static int b7_09_dd01cbb015_886_1_3_inner_level0(b7_09_dd01cbb015_886_1_3_inner_arg0 v){return b7_09_dd01cbb015_886_1_3_inner_core(v);}
static int b7_09_dd01cbb015_886_1_3_inner_route(int v){return b7_09_dd01cbb015_886_1_3_inner_level0(v);}
static int b7_09_dd01cbb015_886_1_3_bridge(int v){return (int)b7_09_dd01cbb015_886_1_3_inner_route((int)v);}
static int b7_09_dd01cbb015_886_1_3_route(int v){int (*f)(int)=b7_09_dd01cbb015_886_1_3_bridge;return f(v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_09_dd01cbb015_886_1_3_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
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
