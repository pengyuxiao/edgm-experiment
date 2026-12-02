/* independently legal boundary/control; not P1 */
enum {s7_15_ff4edc88_38_1_K=0,s7_15_ff4edc88_38_1_L=(1+0)};
static int s7_15_ff4edc88_38_1_core(int s7_15_ff4edc88_38_1_p){
switch(s7_15_ff4edc88_38_1_p&1){case s7_15_ff4edc88_38_1_K:return s7_15_ff4edc88_38_1_p;case s7_15_ff4edc88_38_1_L:return s7_15_ff4edc88_38_1_p;}return s7_15_ff4edc88_38_1_p;
}
typedef int s7_15_ff4edc88_38_1_arg0;
static int s7_15_ff4edc88_38_1_level0(s7_15_ff4edc88_38_1_arg0 v){return s7_15_ff4edc88_38_1_core(v);}
static int s7_15_ff4edc88_38_1_route(int v){return s7_15_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_15_ff4edc88_38_1_route(argc);}
