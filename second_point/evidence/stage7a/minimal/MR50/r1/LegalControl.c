/* independently legal boundary/control; not P1 */
typedef signed int s7_50_ff4edc88_38_1_T;typedef s7_50_ff4edc88_38_1_T (*s7_50_ff4edc88_38_1_F)(void);
static int s7_50_ff4edc88_38_1_core(int s7_50_ff4edc88_38_1_p){
s7_50_ff4edc88_38_1_F f=0;int a[sizeof(f())]={s7_50_ff4edc88_38_1_p};return a[0];
}
typedef int s7_50_ff4edc88_38_1_arg0;
static int s7_50_ff4edc88_38_1_level0(s7_50_ff4edc88_38_1_arg0 v){return s7_50_ff4edc88_38_1_core(v);}
static int s7_50_ff4edc88_38_1_route(int v){return s7_50_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_50_ff4edc88_38_1_route(argc);}
