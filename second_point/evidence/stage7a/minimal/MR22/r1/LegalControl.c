/* independently legal boundary/control; not P1 */
typedef signed int s7_22_ff4edc88_38_1_T;
static int s7_22_ff4edc88_38_1_core(int s7_22_ff4edc88_38_1_p){
s7_22_ff4edc88_38_1_T x={0};return _Generic(x,int:s7_22_ff4edc88_38_1_p);
}
typedef int s7_22_ff4edc88_38_1_arg0;
static int s7_22_ff4edc88_38_1_level0(s7_22_ff4edc88_38_1_arg0 v){return s7_22_ff4edc88_38_1_core(v);}
static int s7_22_ff4edc88_38_1_route(int v){return s7_22_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_22_ff4edc88_38_1_route(argc);}
