struct Meter {
    _Atomic(int) samples;
};

struct Meter meter = { .samples = { 7 } };
