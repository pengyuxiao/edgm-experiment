// Options:   --seed 1808719262 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static volatile int32_t g_2 = 2L;
static int32_t g_4 = 9L;



static uint64_t  func_1(void);




static uint64_t  func_1(void)
{ 
    int32_t *l_3 = &g_4;
    (*l_3) |= g_2;
    return (*l_3);
}





typedef int b7_21_053bdfa984_531_1_2_inner_T;
static int b7_21_053bdfa984_531_1_2_inner_core(int b7_21_053bdfa984_531_1_2_inner_p){
return _Generic((double)0,int:b7_21_053bdfa984_531_1_2_inner_p,b7_21_053bdfa984_531_1_2_inner_T:b7_21_053bdfa984_531_1_2_inner_p,default:b7_21_053bdfa984_531_1_2_inner_p);
}

typedef int b7_21_053bdfa984_531_1_2_inner_arg0;
static int b7_21_053bdfa984_531_1_2_inner_level0(b7_21_053bdfa984_531_1_2_inner_arg0 v){return b7_21_053bdfa984_531_1_2_inner_core(v);}
static int b7_21_053bdfa984_531_1_2_inner_route(int v){return b7_21_053bdfa984_531_1_2_inner_level0(v);}
struct b7_21_053bdfa984_531_1_2_leaf{int v;};struct b7_21_053bdfa984_531_1_2_box{struct b7_21_053bdfa984_531_1_2_leaf leaf;};
static int b7_21_053bdfa984_531_1_2_route(int v){struct b7_21_053bdfa984_531_1_2_box b={{v}};return (int)b7_21_053bdfa984_531_1_2_inner_route((int)b.leaf.v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_21_053bdfa984_531_1_2_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    transparent_crc(g_4, "g_4", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
