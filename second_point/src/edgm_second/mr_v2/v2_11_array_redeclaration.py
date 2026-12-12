"""Specification only with a fixed legal C11 control."""
from .rule_cli import run_spec

LEGAL_SOURCE = (
    "extern int samples[3];\n"
    "extern int samples[3];\n"
    "int read(void) { return samples[1]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("ARRAY_SUBSCRIPT_EXPR", 1),)


if __name__ == "__main__":
    raise SystemExit(run_spec("V2-11", LEGAL_SOURCE, EXPECTED_ROLES))
