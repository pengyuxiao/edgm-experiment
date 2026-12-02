/* independently legal boundary/control; not P1 */
typedef signed int s7_05_ff4edc88_38_1_A[2]; typedef s7_05_ff4edc88_38_1_A s7_05_ff4edc88_38_1_B[2];
static int s7_05_ff4edc88_38_1_core(int s7_05_ff4edc88_38_1_p){
s7_05_ff4edc88_38_1_B a={0}; return s7_05_ff4edc88_38_1_p+(int)(sizeof(a[0][0])-sizeof(int));
}
typedef int s7_05_ff4edc88_38_1_arg0;
static int s7_05_ff4edc88_38_1_level0(s7_05_ff4edc88_38_1_arg0 v){return s7_05_ff4edc88_38_1_core(v);}
static int s7_05_ff4edc88_38_1_route(int v){return s7_05_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_05_ff4edc88_38_1_route(argc);}
