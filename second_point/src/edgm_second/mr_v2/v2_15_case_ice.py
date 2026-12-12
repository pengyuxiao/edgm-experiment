"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, ancestors, enum_literal, ice_decision, result
from .native import require

LEGAL_SOURCE = (
    "enum { choice = 1 };\n"
    "int f(int x) { switch (x) { case choice: return 1; default: return 0; } }\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("CASE_STMT", 1),)


def decide(facts, **_):
    return ice_decision(facts, allowed="CASE_INTEGER_CONSTANT_EXPRESSION", violated="CASE_REQUIRES_ICE")


def propose(s, site):
    ast = s.ast
    switch = ancestors(s, site, K.SWITCH_STMT)
    require(switch is not None and len(ast.children[site]) == 2, "SIMPLE_CASE_LABEL_REQUIRED")
    value = ast.children[site][0]
    atom, parent, _, name, n = enum_literal(s, value)
    return result(s, site, [s.change(*s.span(parent), f"static int {name} = {n}")],
                  {"enumerator": s.identity(atom), "switch_range": s.span(switch)},
                  {"expression": {"form": "enumerator", "value": n}},
                  {"expression": {"form": "object_read", "direct_value_operand": True}},
                  anchors=[("case_label", s.span(site)[0]), ("case_label", s.span(value)[0])])


RULE = Rule("V2-15", "MR32", "6.6p6;6.8.4.2p3", "nonconstant_case", decide)
SOURCE = (K.CASE_STMT, "case_integer_constant", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
