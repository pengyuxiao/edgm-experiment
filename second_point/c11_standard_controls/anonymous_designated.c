struct record { union { int first; unsigned int second; }; };
int read_record(void)
{
    struct record r = { .first = 2 };
    return r.first;
}
