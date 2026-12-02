/* independently legal boundary/control; not P1 */

static int s7_46_ff4edc88_38_1_core(int s7_46_ff4edc88_38_1_p){
int n=2;typedef int s7_46_ff4edc88_38_1_A[3];struct s7_46_ff4edc88_38_1_R{s7_46_ff4edc88_38_1_A a;};struct s7_46_ff4edc88_38_1_R r;r.a[0]=s7_46_ff4edc88_38_1_p;return r.a[0];
}
typedef int s7_46_ff4edc88_38_1_arg0;
static int s7_46_ff4edc88_38_1_level0(s7_46_ff4edc88_38_1_arg0 v){return s7_46_ff4edc88_38_1_core(v);}
static int s7_46_ff4edc88_38_1_route(int v){return s7_46_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_46_ff4edc88_38_1_route(argc);}
