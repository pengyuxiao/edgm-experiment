"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "struct R { int x; };\n"
    "struct R entries[2];\n"
    "int f(void) { return entries[0].x; }\n"
)
EXPECTED_ROLES = (("STRUCT_DECL", 1), ("VAR_DECL", 1), ("ARRAY_SUBSCRIPT_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-16", LEGAL_SOURCE, EXPECTED_ROLES))
