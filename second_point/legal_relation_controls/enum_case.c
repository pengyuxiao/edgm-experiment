enum { waiting = 4 };

int accepts_waiting(int state)
{
    switch (state) {
    case waiting: return 1;
    default: return 0;
    }
}
