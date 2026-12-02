/* independently legal boundary/control; not P1 */
_Static_assert(_Alignof(long double)>_Alignof(char),"ABI premise");typedef signed char s7_30_ff4edc88_38_1_T;_Static_assert(_Alignof(s7_30_ff4edc88_38_1_T)==_Alignof(char),"alignment");
static int s7_30_ff4edc88_38_1_core(int s7_30_ff4edc88_38_1_p){
struct { s7_30_ff4edc88_38_1_T tag;int value;} a={0,s7_30_ff4edc88_38_1_p};return a.value;
}
typedef int s7_30_ff4edc88_38_1_arg0;
static int s7_30_ff4edc88_38_1_level0(s7_30_ff4edc88_38_1_arg0 v){return s7_30_ff4edc88_38_1_core(v);}
static int s7_30_ff4edc88_38_1_route(int v){return s7_30_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_30_ff4edc88_38_1_route(argc);}
