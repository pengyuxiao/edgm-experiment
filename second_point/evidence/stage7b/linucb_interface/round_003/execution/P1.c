// Options:   --seed 3745103847 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static uint32_t g_2[2] = {9UL,9UL};



static uint32_t  func_1(void);




static uint32_t  func_1(void)
{ 
    return g_2[1];
}





struct b7_07_ae7e94e3c9_475_3_3_inner_A {int v;}; struct b7_07_ae7e94e3c9_475_3_3_inner_B {int v;}; typedef struct b7_07_ae7e94e3c9_475_3_3_inner_B b7_07_ae7e94e3c9_475_3_3_inner_T; static int b7_07_ae7e94e3c9_475_3_3_inner_leaf(b7_07_ae7e94e3c9_475_3_3_inner_T a){return a.v;}
static int b7_07_ae7e94e3c9_475_3_3_inner_core(int b7_07_ae7e94e3c9_475_3_3_inner_p){
struct b7_07_ae7e94e3c9_475_3_3_inner_A a={b7_07_ae7e94e3c9_475_3_3_inner_p}; return b7_07_ae7e94e3c9_475_3_3_inner_leaf(a);
}

typedef int b7_07_ae7e94e3c9_475_3_3_inner_arg0;
static int b7_07_ae7e94e3c9_475_3_3_inner_level0(b7_07_ae7e94e3c9_475_3_3_inner_arg0 v){return b7_07_ae7e94e3c9_475_3_3_inner_core(v);}
typedef int b7_07_ae7e94e3c9_475_3_3_inner_arg1;
static int b7_07_ae7e94e3c9_475_3_3_inner_level1(b7_07_ae7e94e3c9_475_3_3_inner_arg1 v){return b7_07_ae7e94e3c9_475_3_3_inner_level0(v);}
typedef int b7_07_ae7e94e3c9_475_3_3_inner_arg2;
static int b7_07_ae7e94e3c9_475_3_3_inner_level2(b7_07_ae7e94e3c9_475_3_3_inner_arg2 v){return b7_07_ae7e94e3c9_475_3_3_inner_level1(v);}
static int b7_07_ae7e94e3c9_475_3_3_inner_route(int v){return b7_07_ae7e94e3c9_475_3_3_inner_level2(v);}
static int b7_07_ae7e94e3c9_475_3_3_bridge(int v){return (int)b7_07_ae7e94e3c9_475_3_3_inner_route((int)v);}
static int b7_07_ae7e94e3c9_475_3_3_route(int v){int (*f)(int)=b7_07_ae7e94e3c9_475_3_3_bridge;return f(v);}
int main (int argc, char* argv[])
{
    int i;
    int print_hash_value = 0;
    if (b7_07_ae7e94e3c9_475_3_3_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    for (i = 0; i < 2; i++)
    {
        transparent_crc(g_2[i], "g_2[i]", print_hash_value);
        if (print_hash_value) printf("index = [%d]\n", i);

    }
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
