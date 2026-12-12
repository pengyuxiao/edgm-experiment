"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "enum { width = 3 };\n"
    "int values[width];\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("VAR_DECL", 1), ("DECL_REF_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-18", LEGAL_SOURCE, EXPECTED_ROLES))
