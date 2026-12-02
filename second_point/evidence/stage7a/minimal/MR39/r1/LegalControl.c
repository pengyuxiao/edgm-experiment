/* independently legal boundary/control; not P1 */
_Static_assert(_Alignof(long double)>1,"ABI premise");typedef signed char s7_39_ff4edc88_38_1_T;
static int s7_39_ff4edc88_38_1_core(int s7_39_ff4edc88_38_1_p){
_Alignas(1) s7_39_ff4edc88_38_1_T tag=0;struct{s7_39_ff4edc88_38_1_T tag;int value;}a={tag,s7_39_ff4edc88_38_1_p};return a.value;
}
typedef int s7_39_ff4edc88_38_1_arg0;
static int s7_39_ff4edc88_38_1_level0(s7_39_ff4edc88_38_1_arg0 v){return s7_39_ff4edc88_38_1_core(v);}
static int s7_39_ff4edc88_38_1_route(int v){return s7_39_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_39_ff4edc88_38_1_route(argc);}
