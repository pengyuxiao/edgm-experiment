/* independently legal boundary/control; not P1 */
struct s7_48_ff4edc88_38_1_R;struct s7_48_ff4edc88_38_1_R {int v;};typedef struct s7_48_ff4edc88_38_1_R s7_48_ff4edc88_38_1_A[1];
static int s7_48_ff4edc88_38_1_core(int s7_48_ff4edc88_38_1_p){
int a[sizeof(s7_48_ff4edc88_38_1_A)]={s7_48_ff4edc88_38_1_p};return a[0];
}
typedef int s7_48_ff4edc88_38_1_arg0;
static int s7_48_ff4edc88_38_1_level0(s7_48_ff4edc88_38_1_arg0 v){return s7_48_ff4edc88_38_1_core(v);}
static int s7_48_ff4edc88_38_1_route(int v){return s7_48_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_48_ff4edc88_38_1_route(argc);}
