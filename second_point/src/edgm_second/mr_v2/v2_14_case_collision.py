"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "int f(int x) { switch (x) { case 1: return 1; case 2: return 2; default: return 0; }}\n"
    "int g(int x) { switch (x) { case 1: return 3; default: return 0; }}\n"
)
EXPECTED_ROLES = (("SWITCH_STMT", 2), ("CASE_STMT", 3),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-14", LEGAL_SOURCE, EXPECTED_ROLES))
