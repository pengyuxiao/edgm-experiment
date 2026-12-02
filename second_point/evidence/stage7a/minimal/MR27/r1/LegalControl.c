/* independently legal boundary/control; not P1 */
typedef signed int s7_27_ff4edc88_38_1_S;struct s7_27_ff4edc88_38_1_R{int v;};
static int s7_27_ff4edc88_38_1_core(int s7_27_ff4edc88_38_1_p){
struct s7_27_ff4edc88_38_1_R a={s7_27_ff4edc88_38_1_p};return _Generic((s7_27_ff4edc88_38_1_S)0,int:a,default:0).v;
}
typedef int s7_27_ff4edc88_38_1_arg0;
static int s7_27_ff4edc88_38_1_level0(s7_27_ff4edc88_38_1_arg0 v){return s7_27_ff4edc88_38_1_core(v);}
static int s7_27_ff4edc88_38_1_route(int v){return s7_27_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_27_ff4edc88_38_1_route(argc);}
