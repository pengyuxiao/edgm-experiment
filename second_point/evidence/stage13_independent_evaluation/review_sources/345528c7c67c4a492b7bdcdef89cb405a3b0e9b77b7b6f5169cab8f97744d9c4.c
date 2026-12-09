// Options:   --seed 1421442345 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static uint64_t g_2 = 0x8EC0AE9714A02569LL;



static int16_t  func_1(void);




static int16_t  func_1(void)
{ 
    return g_2;
}





enum {b7_15_0d8a26d46f_467_2_1_inner_K=0,b7_15_0d8a26d46f_467_2_1_inner_L=0};
static int b7_15_0d8a26d46f_467_2_1_inner_core(int b7_15_0d8a26d46f_467_2_1_inner_p){
switch(b7_15_0d8a26d46f_467_2_1_inner_p&1){case b7_15_0d8a26d46f_467_2_1_inner_K:return b7_15_0d8a26d46f_467_2_1_inner_p;case b7_15_0d8a26d46f_467_2_1_inner_L:return b7_15_0d8a26d46f_467_2_1_inner_p;}return b7_15_0d8a26d46f_467_2_1_inner_p;
}

typedef int b7_15_0d8a26d46f_467_2_1_inner_arg0;
static int b7_15_0d8a26d46f_467_2_1_inner_level0(b7_15_0d8a26d46f_467_2_1_inner_arg0 v){return b7_15_0d8a26d46f_467_2_1_inner_core(v);}
typedef int b7_15_0d8a26d46f_467_2_1_inner_arg1;
static int b7_15_0d8a26d46f_467_2_1_inner_level1(b7_15_0d8a26d46f_467_2_1_inner_arg1 v){return b7_15_0d8a26d46f_467_2_1_inner_level0(v);}
static int b7_15_0d8a26d46f_467_2_1_inner_route(int v){return b7_15_0d8a26d46f_467_2_1_inner_level1(v);}
struct b7_15_0d8a26d46f_467_2_1_box{int v;};
static int b7_15_0d8a26d46f_467_2_1_route(int v){struct b7_15_0d8a26d46f_467_2_1_box b={v};return (int)b7_15_0d8a26d46f_467_2_1_inner_route((int)b.v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_15_0d8a26d46f_467_2_1_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
