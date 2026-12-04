_Atomic(_Bool) foo;
_Atomic(int) bar;
int main(void) {
    !!foo;
    !!({ foo; });
    
    -bar;
    -({ bar; });
}
