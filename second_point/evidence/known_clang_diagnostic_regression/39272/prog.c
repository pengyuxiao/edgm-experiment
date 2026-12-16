struct T;

void f(
  struct S {
    struct T {
      int a;
    } *b;
  }
);

struct T {
  int c;
};

int main()
{
}
