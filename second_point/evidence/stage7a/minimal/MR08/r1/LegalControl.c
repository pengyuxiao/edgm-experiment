/* independently legal boundary/control; not P1 */
struct s7_08_ff4edc88_38_1_R {int v;}; typedef signed int s7_08_ff4edc88_38_1_T; static s7_08_ff4edc88_38_1_T s7_08_ff4edc88_38_1_leaf(int p){s7_08_ff4edc88_38_1_T a={p};return a;}
static int s7_08_ff4edc88_38_1_core(int s7_08_ff4edc88_38_1_p){
return s7_08_ff4edc88_38_1_leaf(s7_08_ff4edc88_38_1_p);
}
typedef int s7_08_ff4edc88_38_1_arg0;
static int s7_08_ff4edc88_38_1_level0(s7_08_ff4edc88_38_1_arg0 v){return s7_08_ff4edc88_38_1_core(v);}
static int s7_08_ff4edc88_38_1_route(int v){return s7_08_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_08_ff4edc88_38_1_route(argc);}
