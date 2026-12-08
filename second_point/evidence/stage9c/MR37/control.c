struct R {unsigned int m;};
int f(void){struct R r={0}; return sizeof(r.m);}
