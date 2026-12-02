/* independently legal boundary/control; not P1 */
typedef short s7_21_ff4edc88_38_1_T;
static int s7_21_ff4edc88_38_1_core(int s7_21_ff4edc88_38_1_p){
return _Generic((double)0,int:s7_21_ff4edc88_38_1_p,s7_21_ff4edc88_38_1_T:s7_21_ff4edc88_38_1_p,default:s7_21_ff4edc88_38_1_p);
}
typedef int s7_21_ff4edc88_38_1_arg0;
static int s7_21_ff4edc88_38_1_level0(s7_21_ff4edc88_38_1_arg0 v){return s7_21_ff4edc88_38_1_core(v);}
static int s7_21_ff4edc88_38_1_route(int v){return s7_21_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_21_ff4edc88_38_1_route(argc);}
