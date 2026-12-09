// Options:   --seed 3209900405 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int32_t g_2 = 0xCB4C23AFL;



static uint64_t  func_1(void);




static uint64_t  func_1(void)
{ 
    return g_2;
}





static int b7_36_828271d79f_459_2_3_inner_W=2;struct b7_36_828271d79f_459_2_3_inner_R{unsigned int b:b7_36_828271d79f_459_2_3_inner_W;int value;};
static int b7_36_828271d79f_459_2_3_inner_core(int b7_36_828271d79f_459_2_3_inner_p){
struct b7_36_828271d79f_459_2_3_inner_R a={0,b7_36_828271d79f_459_2_3_inner_p};return a.value;
}

typedef int b7_36_828271d79f_459_2_3_inner_arg0;
static int b7_36_828271d79f_459_2_3_inner_level0(b7_36_828271d79f_459_2_3_inner_arg0 v){return b7_36_828271d79f_459_2_3_inner_core(v);}
typedef int b7_36_828271d79f_459_2_3_inner_arg1;
static int b7_36_828271d79f_459_2_3_inner_level1(b7_36_828271d79f_459_2_3_inner_arg1 v){return b7_36_828271d79f_459_2_3_inner_level0(v);}
static int b7_36_828271d79f_459_2_3_inner_route(int v){return b7_36_828271d79f_459_2_3_inner_level1(v);}
static int b7_36_828271d79f_459_2_3_bridge(int v){return (int)b7_36_828271d79f_459_2_3_inner_route((int)v);}
static int b7_36_828271d79f_459_2_3_route(int v){int (*f)(int)=b7_36_828271d79f_459_2_3_bridge;return f(v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_36_828271d79f_459_2_3_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
