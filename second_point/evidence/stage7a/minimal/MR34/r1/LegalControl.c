/* independently legal boundary/control; not P1 */
_Static_assert(sizeof(int)==4,"ABI premise");enum {s7_34_ff4edc88_38_1_K=2147483646};
static int s7_34_ff4edc88_38_1_core(int s7_34_ff4edc88_38_1_p){
return s7_34_ff4edc88_38_1_p+(int)(s7_34_ff4edc88_38_1_K-s7_34_ff4edc88_38_1_K);
}
typedef int s7_34_ff4edc88_38_1_arg0;
static int s7_34_ff4edc88_38_1_level0(s7_34_ff4edc88_38_1_arg0 v){return s7_34_ff4edc88_38_1_core(v);}
static int s7_34_ff4edc88_38_1_route(int v){return s7_34_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_34_ff4edc88_38_1_route(argc);}
