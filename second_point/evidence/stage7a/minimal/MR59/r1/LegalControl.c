/* independently legal boundary/control; not P1 */
_Static_assert(sizeof(unsigned int)==4,"ABI premise");struct s7_59_ff4edc88_38_1_R{unsigned int b;};
static int s7_59_ff4edc88_38_1_core(int s7_59_ff4edc88_38_1_p){
struct s7_59_ff4edc88_38_1_R r={0};unsigned int*q=&r.b;int a[sizeof(r.b)]={s7_59_ff4edc88_38_1_p};return a[(q!=0)-1];
}
typedef int s7_59_ff4edc88_38_1_arg0;
static int s7_59_ff4edc88_38_1_level0(s7_59_ff4edc88_38_1_arg0 v){return s7_59_ff4edc88_38_1_core(v);}
static int s7_59_ff4edc88_38_1_route(int v){return s7_59_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_59_ff4edc88_38_1_route(argc);}
