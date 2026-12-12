"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int f(void) { return _Generic(1, int: 2, long: 3, default: 4); }\n"
)
EXPECTED_ROLES = (("GENERIC_SELECTION_EXPR", 1), ("INTEGER_LITERAL", 4),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-19", LEGAL_SOURCE, EXPECTED_ROLES))
