enum e : int {
    E = 0,
};

enum f : typeof(int) {
    F = 0, /* error: use of undeclared identifier 'F' */
};

int g = 0;

enum g : typeof(g) {
    G = 0,
};

int main() {}

