int main() {
    // clang error: unnamed enumeration must be a definition
    (void)_Generic(0, enum:long{A}:1, default: 0);

    // clang error: expected expression
    (void)_Generic(0, enum E:long{B}:1, default: 0);
}
