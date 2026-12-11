struct I {const int x;}; struct R {struct I i;};
int f(void){struct R a={{1}}, b={{2}}; a=b; return a.i.x;}
