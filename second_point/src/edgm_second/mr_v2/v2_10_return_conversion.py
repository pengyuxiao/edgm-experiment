"""Unresolved diagnostic duty with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "long f(int x) { return x; }\n"
)
EXPECTED_ROLES = (("RETURN_STMT", 1), ("DECL_REF_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-10", LEGAL_SOURCE, EXPECTED_ROLES))
