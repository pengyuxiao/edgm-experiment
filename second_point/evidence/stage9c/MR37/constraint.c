struct R {unsigned int m:1;};
int f(void){struct R r={0}; return sizeof(r.m);}
