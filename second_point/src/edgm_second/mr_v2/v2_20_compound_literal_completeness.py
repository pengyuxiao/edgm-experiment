"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "struct R { int x; };\n"
    "int f(void) { return (struct R){ .x = 3 }.x; }\n"
)
EXPECTED_ROLES = (("COMPOUND_LITERAL_EXPR", 1), ("MEMBER_REF_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-20", LEGAL_SOURCE, EXPECTED_ROLES))
