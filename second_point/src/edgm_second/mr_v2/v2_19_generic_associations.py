"""Bounded C11 rule with a fixed legal control."""
from ..c11_type_queries import compatibility
from .base import Rule
from .fixed_shapes import K, decision, node_children, result
from .native import require

LEGAL_SOURCE = (
    "int f(void) { return _Generic(1, int: 2, long: 3, default: 4); }\n"
)
EXPECTED_ROLES = (("GENERIC_SELECTION_EXPR", 1), ("INTEGER_LITERAL", 4),)


def decide(facts, **_):
    kinds = facts.get("association_kinds")
    if not isinstance(kinds, list) or len(kinds) != 2 or any(k not in {"INT", "SHORT"} for k in kinds):
        return decision(None, "", "")
    left, right = ({"levels": [{"kind": name}]} for name in kinds)
    status = compatibility(left, right).status
    return decision({"INCOMPATIBLE": True, "COMPATIBLE": False}.get(status),
                    "DISTINCT_GENERIC_ASSOCIATION_TYPES", "COMPATIBLE_GENERIC_ASSOCIATION_TYPES")


def propose(s, site):
    ast = s.ast
    control, first, second, default = node_children(s, site, 4, "FIXED_GENERIC_ASSOCIATION_SHAPE_REQUIRED")
    require(ast.nodes[control].type.get_canonical().kind.name == "LONG"
            and all(ast.nodes[i].kind == K.INTEGER_LITERAL for i in (first, second, default)),
            "LONG_CONTROL_AND_LITERAL_RESULTS_REQUIRED")
    tokens = s.lexical(site)
    remaining = [t for t in tokens if t[1] >= s.span(control)[1]]
    words = [t[0] for t in remaining]
    require(words == [",", "int", ":", s.text(first), ",", "short", ":", s.text(second),
                      ",", "default", ":", s.text(default), ")"], "INT_SHORT_DEFAULT_TABLE_REQUIRED")
    short = remaining[5]
    return result(s, site, [s.change(*short[1:], "signed int")],
                  {"control_range": s.span(control), "first_association_offset": remaining[1][1]},
                  {"association_kinds": ["INT", "SHORT"]}, {"association_kinds": ["INT", "INT"]},
                  anchors=[("second_association", short[1])])


RULE = Rule("V2-19", "MR21", "6.5.1.1p2", "generic_duplicate_type", decide)
SOURCE = (K.GENERIC_SELECTION_EXPR, "duplicate_generic_association_type", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
