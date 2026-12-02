/* independently legal boundary/control; not P1 */
struct s7_28_ff4edc88_38_1_R {int v;};typedef signed int s7_28_ff4edc88_38_1_T;
static int s7_28_ff4edc88_38_1_core(int s7_28_ff4edc88_38_1_p){
s7_28_ff4edc88_38_1_T zero={0};return _Generic(s7_28_ff4edc88_38_1_p,int:s7_28_ff4edc88_38_1_p,default:zero+0);
}
typedef int s7_28_ff4edc88_38_1_arg0;
static int s7_28_ff4edc88_38_1_level0(s7_28_ff4edc88_38_1_arg0 v){return s7_28_ff4edc88_38_1_core(v);}
static int s7_28_ff4edc88_38_1_route(int v){return s7_28_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_28_ff4edc88_38_1_route(argc);}
