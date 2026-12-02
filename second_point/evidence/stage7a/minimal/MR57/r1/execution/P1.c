struct s7_57_ff4edc88_38_1_R;typedef struct s7_57_ff4edc88_38_1_R s7_57_ff4edc88_38_1_T;
static int s7_57_ff4edc88_38_1_core(int s7_57_ff4edc88_38_1_p){
return ((s7_57_ff4edc88_38_1_T){s7_57_ff4edc88_38_1_p}).v;
}

struct s7_57_ff4edc88_38_1_R {int v;};typedef int s7_57_ff4edc88_38_1_arg0;
static int s7_57_ff4edc88_38_1_level0(s7_57_ff4edc88_38_1_arg0 v){return s7_57_ff4edc88_38_1_core(v);}
static int s7_57_ff4edc88_38_1_route(int v){return s7_57_ff4edc88_38_1_level0(v);}
int main(int argc,char **argv){return s7_57_ff4edc88_38_1_route(argc);}
