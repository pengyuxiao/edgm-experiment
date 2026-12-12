"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int f(int n) { if (n <= 0) return 0; int v[n]; int a[1] = {3}; v[0] = a[0]; return v[0]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("INIT_LIST_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-21", LEGAL_SOURCE, EXPECTED_ROLES))
