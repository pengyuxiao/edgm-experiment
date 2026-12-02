/* independently legal boundary/control; not P1 */
enum {s7_19_ff4edc88_38_1_N=(1+0)};extern int s7_19_ff4edc88_38_1_a[];extern int s7_19_ff4edc88_38_1_a[s7_19_ff4edc88_38_1_N];int s7_19_ff4edc88_38_1_a[1];
static int s7_19_ff4edc88_38_1_core(int s7_19_ff4edc88_38_1_p){
return s7_19_ff4edc88_38_1_p+s7_19_ff4edc88_38_1_a[0];
}
typedef int s7_19_ff4edc88_38_1_arg0;
static int s7_19_ff4edc88_38_1_level0(s7_19_ff4edc88_38_1_arg0 v){return s7_19_ff4edc88_38_1_core(v);}
static int s7_19_ff4edc88_38_1_route(int v){return s7_19_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_19_ff4edc88_38_1_route(argc);}
