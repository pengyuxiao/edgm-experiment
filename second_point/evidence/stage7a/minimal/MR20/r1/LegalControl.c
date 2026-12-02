/* independently legal boundary/control; not P1 */
enum {s7_20_ff4edc88_38_1_N=3};typedef int s7_20_ff4edc88_38_1_A[s7_20_ff4edc88_38_1_N];
static int s7_20_ff4edc88_38_1_core(int s7_20_ff4edc88_38_1_p){
s7_20_ff4edc88_38_1_A a={[1]=s7_20_ff4edc88_38_1_p,[0]=s7_20_ff4edc88_38_1_p};return a[0];
}
typedef int s7_20_ff4edc88_38_1_arg0;
static int s7_20_ff4edc88_38_1_level0(s7_20_ff4edc88_38_1_arg0 v){return s7_20_ff4edc88_38_1_core(v);}
static int s7_20_ff4edc88_38_1_route(int v){return s7_20_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_20_ff4edc88_38_1_route(argc);}
