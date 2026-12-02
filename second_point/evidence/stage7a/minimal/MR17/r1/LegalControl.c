/* independently legal boundary/control; not P1 */
struct s7_17_ff4edc88_38_1_R {struct s7_17_ff4edc88_38_1_R const *next;int v;};
static int s7_17_ff4edc88_38_1_core(int s7_17_ff4edc88_38_1_p){
struct s7_17_ff4edc88_38_1_R a={0,s7_17_ff4edc88_38_1_p};return a.v;
}
typedef int s7_17_ff4edc88_38_1_arg0;
static int s7_17_ff4edc88_38_1_level0(s7_17_ff4edc88_38_1_arg0 v){return s7_17_ff4edc88_38_1_core(v);}
static int s7_17_ff4edc88_38_1_route(int v){return s7_17_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_17_ff4edc88_38_1_route(argc);}
