/* independently legal boundary/control; not P1 */
enum {s7_29_ff4edc88_38_1_N=(1+1)};typedef int s7_29_ff4edc88_38_1_A[s7_29_ff4edc88_38_1_N][2];_Static_assert(sizeof(s7_29_ff4edc88_38_1_A)==4*sizeof(int),"array size");
static int s7_29_ff4edc88_38_1_core(int s7_29_ff4edc88_38_1_p){
s7_29_ff4edc88_38_1_A a={{s7_29_ff4edc88_38_1_p}};return a[0][0];
}
typedef int s7_29_ff4edc88_38_1_arg0;
static int s7_29_ff4edc88_38_1_level0(s7_29_ff4edc88_38_1_arg0 v){return s7_29_ff4edc88_38_1_core(v);}
static int s7_29_ff4edc88_38_1_route(int v){return s7_29_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_29_ff4edc88_38_1_route(argc);}
