/* independently legal boundary/control; not P1 */
struct s7_07_ff4edc88_38_1_A {int v;}; struct s7_07_ff4edc88_38_1_B {int v;}; typedef struct s7_07_ff4edc88_38_1_A s7_07_ff4edc88_38_1_T; static int s7_07_ff4edc88_38_1_leaf(s7_07_ff4edc88_38_1_T a){return a.v;}
static int s7_07_ff4edc88_38_1_core(int s7_07_ff4edc88_38_1_p){
struct s7_07_ff4edc88_38_1_A a={s7_07_ff4edc88_38_1_p}; return s7_07_ff4edc88_38_1_leaf(a);
}
typedef int s7_07_ff4edc88_38_1_arg0;
static int s7_07_ff4edc88_38_1_level0(s7_07_ff4edc88_38_1_arg0 v){return s7_07_ff4edc88_38_1_core(v);}
static int s7_07_ff4edc88_38_1_route(int v){return s7_07_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_07_ff4edc88_38_1_route(argc);}
