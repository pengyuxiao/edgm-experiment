// Options:   --seed 184926993 --concise --no-packed-struct --max-block-depth 3 --max-block-size 3 --max-expr-complexity 5 --max-funcs 6 --max-array-len-per-dim 4 --max-struct-fields 5 --no-int8 --no-uint8 --max-array-dim 4 --max-pointer-depth 3 --max-union-fields 8
#include "csmith.h"


static long __undefined;


union U0 {
   uint32_t  f0;
   volatile unsigned f1 : 28;
   const uint16_t  f2;
   int32_t  f3;
   volatile uint64_t  f4;
   int32_t  f5;
};


static const union U0 g_2 = {4294967289UL};



static const union U0  func_1(void);




static const union U0  func_1(void)
{ 
    return g_2;
}





int main (int argc, char* argv[])
{
    int print_hash_value = 0;
    if (argc == 2 && strcmp(argv[1], "1") == 0) print_hash_value = 1;
    platform_main_begin();
    crc32_gentab();
    func_1();
    transparent_crc(g_2.f0, "g_2.f0", print_hash_value);
    platform_main_end(crc32_context ^ 0xFFFFFFFFUL, print_hash_value);
    return 0;
}
