void foo() {
  _Atomic int x;
  int y = (x = 2);
}
