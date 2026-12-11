struct A {int x;}; struct B {int x;}; typedef struct A Param;
static int f(Param p){return p.x;} int g(void){struct A a={1}; struct B keep={2}; return f(keep)+keep.x;}
