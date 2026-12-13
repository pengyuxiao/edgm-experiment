"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, enum_literal, ice_decision, result
from .native import require

LEGAL_SOURCE = (
    "enum { start = 2 };\n"
    "static int number = start;\n"
    "int f(void) { return number; }\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("VAR_DECL", 1), ("DECL_REF_EXPR", 2),)


def decide(facts, **_):
    # The source adapter restricts this to direct int value operands.
    return ice_decision(facts, allowed="STATIC_ARITHMETIC_CONSTANT", violated="STATIC_OBJECT_READ_NOT_CONSTANT")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    require(ast.parents[site] == 0 and node.storage_class.name == "STATIC"
            and s.unqualified(site, "INT"), "FILE_STATIC_INT_INITIALIZER_REQUIRED")
    init = ast.variable_initializer(site)
    require(init is not None, "SINGLE_INITIALIZER_REQUIRED")
    atom, parent, _, name, n = enum_literal(s, init)
    require([t[0] for t in s.lexical(site)] == ["static", "int", node.spelling, "=", name],
            "DIRECT_ENUM_INITIALIZER_REQUIRED")
    return result(s, site, [s.change(*s.span(parent), f"static int {name} = {n}")],
                  {"enumerator": s.identity(atom), "object": s.identity(site)},
                  {"expression": {"form": "enumerator", "value": n}},
                  {"expression": {"form": "object_read", "direct_value_operand": True}},
                  anchors=[("initializer", s.span(init)[0])])


RULE = Rule("V2-17", "MR18", "6.7.9p4;6.6p7–9", "nonconstant_static_initializer", decide)
SOURCE = (K.VAR_DECL, "static_enum_initializer", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
