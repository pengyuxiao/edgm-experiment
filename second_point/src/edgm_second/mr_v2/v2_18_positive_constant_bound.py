"""Bounded C11 rule with a fixed legal control."""
from ..semantic_adaptation import integer_expression
from .base import Rule
from .fixed_shapes import K, decision, enum_literal, node_children, result
from .native import require

LEGAL_SOURCE = (
    "enum { width = 3 };\n"
    "int values[width];\n"
)
EXPECTED_ROLES = (("ENUM_CONSTANT_DECL", 1), ("VAR_DECL", 1), ("DECL_REF_EXPR", 1),)


def decide(facts, **_):
    expr = integer_expression(facts.get("expression", {}))
    return decision(expr["value"] > 0 if expr["status"] == "KNOWN" else None,
                    "POSITIVE_CONSTANT_ARRAY_BOUND", "NONPOSITIVE_CONSTANT_ARRAY_BOUND")


def propose(s, site):
    node = s.ast.nodes[site]
    typ = node.type.get_canonical()
    require(s.ast.parents[site] == 0 and typ.kind.name == "CONSTANTARRAY"
            and typ.element_type.get_canonical().kind.name == "INT", "FILE_INT_CONSTANT_ARRAY_REQUIRED")
    bound, = node_children(s, site, 1, "SINGLE_BOUND_AND_NO_INITIALIZER_REQUIRED")
    atom, _, literal, name, value = enum_literal(s, bound)
    require(value == typ.element_count and value > 0
            and [t[0] for t in s.lexical(site)] == ["int", node.spelling, "[", name, "]"],
            "DIRECT_ENUM_BOUND_REQUIRED")
    destination = 0
    return result(s, site, [s.change(*s.span(literal), str(destination))],
                  {"enumerator": s.identity(atom), "array": s.identity(site)},
                  {"expression": {"form": "enumerator", "value": value}},
                  {"expression": {"form": "enumerator", "value": destination}},
                  anchors=[("array", node.location.offset), ("bound", s.span(bound)[0])])


RULE = Rule("V2-18", "MR33", "6.7.6.2p1", "nonpositive_array_bound", decide)
SOURCE = (K.VAR_DECL, "constant_enum_array_bound", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
