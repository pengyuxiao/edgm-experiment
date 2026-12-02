/* independently legal boundary/control; not P1 */
typedef signed int ** s7_04_ff4edc88_38_1_T;
static int s7_04_ff4edc88_38_1_core(int s7_04_ff4edc88_38_1_p){
s7_04_ff4edc88_38_1_T q=0; return s7_04_ff4edc88_38_1_p+(int)(sizeof(**q)-sizeof(int));
}
typedef int s7_04_ff4edc88_38_1_arg0;
static int s7_04_ff4edc88_38_1_level0(s7_04_ff4edc88_38_1_arg0 v){return s7_04_ff4edc88_38_1_core(v);}
static int s7_04_ff4edc88_38_1_route(int v){return s7_04_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_04_ff4edc88_38_1_route(argc);}
