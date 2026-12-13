int wide_switch(unsigned long x)
{
    switch (x) {
    case 1: return 10;
    case 2: return 20;
    default: return 0;
    }
}

int wrapped_case(unsigned int x)
{
    switch (x) {
    case -1: return 10;
    case 0: return 20;
    default: return 0;
    }
}

int suffixed_case(unsigned int x)
{
    switch (x) {
    case 1u: return 10;
    case 2: return 20;
    default: return 0;
    }
}
