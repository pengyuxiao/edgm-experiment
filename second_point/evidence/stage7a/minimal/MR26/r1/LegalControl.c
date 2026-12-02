/* independently legal boundary/control; not P1 */
typedef signed int s7_26_ff4edc88_38_1_S;
static int s7_26_ff4edc88_38_1_core(int s7_26_ff4edc88_38_1_p){
int x=0;const int y=0;_Generic((s7_26_ff4edc88_38_1_S)0,int:x,default:y)=s7_26_ff4edc88_38_1_p;return x;
}
typedef int s7_26_ff4edc88_38_1_arg0;
static int s7_26_ff4edc88_38_1_level0(s7_26_ff4edc88_38_1_arg0 v){return s7_26_ff4edc88_38_1_core(v);}
static int s7_26_ff4edc88_38_1_route(int v){return s7_26_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_26_ff4edc88_38_1_route(argc);}
