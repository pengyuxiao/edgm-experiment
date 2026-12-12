"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int add(int a, int b) { return a + b; }\n"
    "int f(void) { return add(1, 2); }\n"
)
EXPECTED_ROLES = (("CALL_EXPR", 1), ("PARM_DECL", 2),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-09", LEGAL_SOURCE, EXPECTED_ROLES))
