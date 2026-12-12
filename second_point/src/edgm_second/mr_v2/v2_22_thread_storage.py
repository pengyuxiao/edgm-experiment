"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "extern _Thread_local int counter;\n"
    "_Thread_local int counter;\n"
    "int read(void) { return counter; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("DECL_REF_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-22", LEGAL_SOURCE, EXPECTED_ROLES))
