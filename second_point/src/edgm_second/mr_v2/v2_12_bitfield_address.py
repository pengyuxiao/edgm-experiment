"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "struct R { unsigned int bits : 1; unsigned int plain; };\n"
    "unsigned int *f(struct R *p) { return &p->plain; }\n"
)
EXPECTED_ROLES = (("FIELD_DECL", 2), ("MEMBER_REF_EXPR", 1), ("UNARY_OPERATOR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-12", LEGAL_SOURCE, EXPECTED_ROLES))
