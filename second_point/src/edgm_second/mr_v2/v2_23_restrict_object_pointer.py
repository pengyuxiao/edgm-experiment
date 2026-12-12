"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int f(int * restrict p) { return *p; }\n"
)
EXPECTED_ROLES = (("PARM_DECL", 1), ("UNARY_OPERATOR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-23", LEGAL_SOURCE, EXPECTED_ROLES))
