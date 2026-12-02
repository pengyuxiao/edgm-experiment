/* independently legal boundary/control; not P1 */
enum {s7_31_ff4edc88_38_1_K=(1+0)};_Static_assert(s7_31_ff4edc88_38_1_K,"constant");
static int s7_31_ff4edc88_38_1_core(int s7_31_ff4edc88_38_1_p){
return s7_31_ff4edc88_38_1_p+(s7_31_ff4edc88_38_1_K-1);
}
typedef int s7_31_ff4edc88_38_1_arg0;
static int s7_31_ff4edc88_38_1_level0(s7_31_ff4edc88_38_1_arg0 v){return s7_31_ff4edc88_38_1_core(v);}
static int s7_31_ff4edc88_38_1_route(int v){return s7_31_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_31_ff4edc88_38_1_route(argc);}
