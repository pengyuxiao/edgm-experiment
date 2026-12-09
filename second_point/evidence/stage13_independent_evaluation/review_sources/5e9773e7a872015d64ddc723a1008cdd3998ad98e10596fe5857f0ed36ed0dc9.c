// Options:   --seed 3836527714 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8
#include "csmith.h"


static long __undefined;



static int16_t g_2 = (-6L);



static int16_t  func_1(void);




static int16_t  func_1(void)
{ 
    return g_2;
}





enum {b7_29_52224b0e4c_451_1_2_inner_N=3};typedef int b7_29_52224b0e4c_451_1_2_inner_A[b7_29_52224b0e4c_451_1_2_inner_N][2];_Static_assert(sizeof(b7_29_52224b0e4c_451_1_2_inner_A)==4*sizeof(int),"array size");
static int b7_29_52224b0e4c_451_1_2_inner_core(int b7_29_52224b0e4c_451_1_2_inner_p){
b7_29_52224b0e4c_451_1_2_inner_A a={{b7_29_52224b0e4c_451_1_2_inner_p}};return a[0][0];
}

typedef int b7_29_52224b0e4c_451_1_2_inner_arg0;
static int b7_29_52224b0e4c_451_1_2_inner_level0(b7_29_52224b0e4c_451_1_2_inner_arg0 v){return b7_29_52224b0e4c_451_1_2_inner_core(v);}
static int b7_29_52224b0e4c_451_1_2_inner_route(int v){return b7_29_52224b0e4c_451_1_2_inner_level0(v);}
struct b7_29_52224b0e4c_451_1_2_leaf{int v;};struct b7_29_52224b0e4c_451_1_2_box{struct b7_29_52224b0e4c_451_1_2_leaf leaf;};
static int b7_29_52224b0e4c_451_1_2_route(int v){struct b7_29_52224b0e4c_451_1_2_box b={{v}};return (int)b7_29_52224b0e4c_451_1_2_inner_route((int)b.leaf.v);}
int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (b7_29_52224b0e4c_451_1_2_route(argc) == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2, "g_2", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
