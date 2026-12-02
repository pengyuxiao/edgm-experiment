/* independently legal boundary/control; not P1 */
typedef signed int s7_60_ff4edc88_38_1_S;static int s7_60_ff4edc88_38_1_k=1;_Static_assert(_Generic((s7_60_ff4edc88_38_1_S)0,int:1,default:s7_60_ff4edc88_38_1_k),"generic constant");
static int s7_60_ff4edc88_38_1_core(int s7_60_ff4edc88_38_1_p){
int a[_Generic((s7_60_ff4edc88_38_1_S)0,int:1,default:s7_60_ff4edc88_38_1_k)];a[0]=s7_60_ff4edc88_38_1_p;return a[0];
}
typedef int s7_60_ff4edc88_38_1_arg0;
static int s7_60_ff4edc88_38_1_level0(s7_60_ff4edc88_38_1_arg0 v){return s7_60_ff4edc88_38_1_core(v);}
static int s7_60_ff4edc88_38_1_route(int v){return s7_60_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_60_ff4edc88_38_1_route(argc);}
