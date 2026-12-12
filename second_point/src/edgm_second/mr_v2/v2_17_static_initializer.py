"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "enum { start = 2 };\n"
    "static int number = start;\n"
    "int f(void) { return number; }\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("VAR_DECL", 1), ("DECL_REF_EXPR", 2),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-17", LEGAL_SOURCE, EXPECTED_ROLES))
