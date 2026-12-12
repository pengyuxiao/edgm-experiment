"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int f(int n) { if (n <= 0) return 0; int a[n]; goto done; done: a[0] = 0; return a[0]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 1), ("GOTO_STMT", 1), ("LABEL_STMT", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-13", LEGAL_SOURCE, EXPECTED_ROLES))
