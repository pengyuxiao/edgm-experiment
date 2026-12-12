"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "enum { choice = 1 };\n"
    "int f(int x) { switch (x) { case choice: return 1; default: return 0; } }\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("CASE_STMT", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-15", LEGAL_SOURCE, EXPECTED_ROLES))
