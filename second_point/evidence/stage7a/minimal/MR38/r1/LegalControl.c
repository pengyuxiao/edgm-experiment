/* independently legal boundary/control; not P1 */
enum {s7_38_ff4edc88_38_1_A=8};
static int s7_38_ff4edc88_38_1_core(int s7_38_ff4edc88_38_1_p){
_Alignas(s7_38_ff4edc88_38_1_A) int value=s7_38_ff4edc88_38_1_p;return value;
}
typedef int s7_38_ff4edc88_38_1_arg0;
static int s7_38_ff4edc88_38_1_level0(s7_38_ff4edc88_38_1_arg0 v){return s7_38_ff4edc88_38_1_core(v);}
static int s7_38_ff4edc88_38_1_route(int v){return s7_38_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_38_ff4edc88_38_1_route(argc);}
