struct R {int v:1;};
int f(void){struct R r={0};
	/*é中*/ int *p=&r.v;return 0;}
