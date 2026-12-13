"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, ancestors, decimal, decision, result
from .native import require

LEGAL_SOURCE = (
    "int f(int x) { switch (x) { case 1: return 1; case 2: return 2; default: return 0; }}\n"
    "int g(int x) { switch (x) { case 1: return 3; default: return 0; }}\n"
)
EXPECTED_ROLES = (("SWITCH_STMT", 2), ("CASE_STMT", 3),)


def decide(facts, *, control_kinds=("INT",), **_):
    values = facts.get("converted_values")
    known = (facts.get("control_kind") in control_kinds and isinstance(values, list) and len(values) >= 2
             and all(type(value) is int and (facts["control_kind"] != "UINT" or value >= 0)
                     for value in values))
    return decision(len(set(values)) == len(values) if known else None,
                    "DISTINCT_CONVERTED_CASES", "DUPLICATE_CONVERTED_CASE")


def propose(s, site, *, control_kinds=("INT",)):
    ast = s.ast
    switch = ancestors(s, site, K.SWITCH_STMT)
    require(switch is not None, "ENCLOSING_SWITCH_REQUIRED")
    control = ast.children[switch][0]
    control_kind = ast.nodes[control].type.get_canonical().kind.name
    reason = "PROMOTED_INT_SWITCH_REQUIRED" if control_kinds == ("INT",) else "SUPPORTED_PROMOTED_SWITCH_TYPE_REQUIRED"
    require(control_kind in control_kinds, reason)
    # decimal() requires a directly written, nonnegative int literal.
    # In the corresponding unsigned int type, these values are preserved (C11 6.2.5p9).
    labels = [i for i, n in enumerate(ast.nodes)
              if n.kind == K.CASE_STMT and ancestors(s, i, K.SWITCH_STMT) == switch]
    index = labels.index(site)
    require(index > 0, "EARLIER_CASE_REQUIRED")
    values = [decimal(s, ast.children[i][0]) for i in labels]
    expr = ast.peel(ast.children[site][0])
    value = values[index - 1]
    changed = list(values)
    changed[index] = value
    return result(s, site, [s.change(*s.span(expr), str(value))],
                  {"switch_range": s.span(switch), "previous_case": s.span(labels[index - 1])},
                  {"control_kind": control_kind, "converted_values": values},
                  {"control_kind": control_kind, "converted_values": changed},
                  anchors=[("case", s.span(site)[0]), ("case_value", s.span(expr)[0])])


RULE = Rule("V2-14", "MR15", "6.8.4.2p3,p5", "duplicate_case", decide)
SOURCE = (K.CASE_STMT, "case_converted_value", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
