// Options:   --seed 2970550013 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static uint32_t g_2 = 0xA2961C0FL;



static const int32_t  func_1(void);




static const int32_t  func_1(void)
{ 
    const uint32_t l_5 = 0xA9869EC4L;
    g_2--;
    return l_5;
}





typedef int b7_54_39e01f9c3a_519_1_0_inner_T(void);typedef _Atomic(b7_54_39e01f9c3a_519_1_0_inner_T) b7_54_39e01f9c3a_519_1_0_inner_A;
static int b7_54_39e01f9c3a_519_1_0_inner_core(int b7_54_39e01f9c3a_519_1_0_inner_p){
int a[sizeof(b7_54_39e01f9c3a_519_1_0_inner_A)]={b7_54_39e01f9c3a_519_1_0_inner_p};return a[0];
}

typedef int b7_54_39e01f9c3a_519_1_0_inner_arg0;
static int b7_54_39e01f9c3a_519_1_0_inner_level0(b7_54_39e01f9c3a_519_1_0_inner_arg0 v){return b7_54_39e01f9c3a_519_1_0_inner_core(v);}
static int b7_54_39e01f9c3a_519_1_0_inner_route(int v){return b7_54_39e01f9c3a_519_1_0_inner_level0(v);}
static int b7_54_39e01f9c3a_519_1_0_route(int v){return (int)b7_54_39e01f9c3a_519_1_0_inner_route((int)v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_54_39e01f9c3a_519_1_0_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
