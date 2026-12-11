"""Loss of the integer constant expression property in a static assertion."""
from ..c11_type_queries import Decision
from ..semantic_adaptation import integer_expression
from .base import Rule


def decide(facts, *, record_fields=None):
    ice = integer_expression(facts.get("expression", {}))
    if ice["status"] == "NOT_ICE":
        return Decision("DISALLOWED", ice["reason"])
    if ice["status"] == "KNOWN" and ice["value"] != 0:
        return Decision("ALLOWED", "NONZERO_ICE")
    if ice["status"] == "KNOWN":
        return Decision("UNKNOWN", "FALSE_ASSERTION_OUTSIDE_ICE_LOSS_SUBSET")
    return Decision("UNKNOWN", ice["reason"])


RULE = Rule("V2-07", "MR31", "6.6p6;6.7.10p2", "nonconstant_static_assert", decide)


def propose(s, site):
    """Replace one isolated anonymous enumerator with a same-value object."""
    from ..aggregate_analysis import K
    from .native import LocalEdit, require

    ast = s.ast
    use = ast.peel(ast.children[site][0])
    enum_value = s.reference(use, K.ENUM_CONSTANT_DECL)
    enum = ast.parents[enum_value]
    name = ast.nodes[enum_value].spelling
    value = ast.nodes[enum_value].enum_value
    a, b = s.span(enum)
    word = [t[0] for t in s.lexical(enum)]
    require(ast.parents[site] == ast.parents[enum] == 0
            and s.data[b:].lstrip().startswith(b";")
            and word == ["enum", "{", name, "=", str(value), "}"] and value > 0,
            "ISOLATED_ANONYMOUS_ENUMERATOR_REQUIRED")
    require(s.text(use) == name and s.refs(enum_value, {K.DECL_REF_EXPR}) == [use],
            "DIRECT_SOLE_ASSERTION_USE_REQUIRED")
    sa, _ = s.span(site)
    return LocalEdit((s.change(a, b, f"static int {name}={value}"),),
                     {"enumerator": s.identity(enum_value), "enum_range": [a, b],
                      "retained_name": name, "retained_value": value},
                     {"expression": {"form": "enumerator", "value": value}},
                     {"expression": {"form": "object_read", "direct_value_operand": True}},
                     (("assertion", sa), ("assertion_operand", s.span(use)[0])), s.span(site),
                     content={"assertion_not_ice": True})
