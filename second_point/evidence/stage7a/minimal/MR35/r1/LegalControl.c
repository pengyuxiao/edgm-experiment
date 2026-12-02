/* independently legal boundary/control; not P1 */
_Static_assert(sizeof(unsigned int)==4,"ABI premise");enum {s7_35_ff4edc88_38_1_W=32};struct s7_35_ff4edc88_38_1_R{unsigned int b:s7_35_ff4edc88_38_1_W;int value;};
static int s7_35_ff4edc88_38_1_core(int s7_35_ff4edc88_38_1_p){
struct s7_35_ff4edc88_38_1_R a={0,s7_35_ff4edc88_38_1_p};return a.value;
}
typedef int s7_35_ff4edc88_38_1_arg0;
static int s7_35_ff4edc88_38_1_level0(s7_35_ff4edc88_38_1_arg0 v){return s7_35_ff4edc88_38_1_core(v);}
static int s7_35_ff4edc88_38_1_route(int v){return s7_35_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_35_ff4edc88_38_1_route(argc);}
