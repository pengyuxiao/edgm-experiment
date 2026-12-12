"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "static _Atomic(int) value;\n"
    "int f(void) { return value; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 1), ("DECL_REF_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-24", LEGAL_SOURCE, EXPECTED_ROLES))
