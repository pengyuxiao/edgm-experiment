struct pair { int x; int y; };
int read_pair(void) { return ((struct pair){ .y = 1, .x = 2 }).x; }
