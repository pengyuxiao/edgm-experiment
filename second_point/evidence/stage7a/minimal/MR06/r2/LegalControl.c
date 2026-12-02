/* independently legal boundary/control; not P1 */
typedef int (*s7_06_ff4edc88_38_1_F)(signed int);
static int s7_06_ff4edc88_38_1_core(int s7_06_ff4edc88_38_1_p){
s7_06_ff4edc88_38_1_F f=0; return s7_06_ff4edc88_38_1_p+(int)(sizeof(f(0))-sizeof(int));
}
typedef int s7_06_ff4edc88_38_1_arg0;
static int s7_06_ff4edc88_38_1_level0(s7_06_ff4edc88_38_1_arg0 v){return s7_06_ff4edc88_38_1_core(v);}
static int s7_06_ff4edc88_38_1_route(int v){return s7_06_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_06_ff4edc88_38_1_route(argc);}
