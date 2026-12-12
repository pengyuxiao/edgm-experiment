"""Loss of the integer constant expression property in a static assertion."""
from clang.cindex import CursorKind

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
            and word[:4] == ["enum", "{", name, "="] and word[-1:] == ["}"] and value > 0,
            "ISOLATED_ANONYMOUS_ENUMERATOR_REQUIRED")
    require(s.text(use) == name and s.refs(enum_value, {K.DECL_REF_EXPR}) == [use],
            "DIRECT_SOLE_ASSERTION_USE_REQUIRED")
    bindings = {"enumerator": s.identity(enum_value), "enum_range": [a, b],
                "retained_name": name, "retained_value": value}
    initializer = str(value)
    if word[4:-1] != [str(value)]:
        values = ast.children[enum_value]
        require(len(values) == 1, "SINGLE_WIDTH_ICE_REQUIRED")
        trait = ast.peel(values[0])
        operand = s.expressions.sizeof_expression(trait)
        require(operand is not None, "SCALAR_SIZEOF_VALUE_UNPROVED")
        declaration = s.reference(operand, K.VAR_DECL)
        operand_text = s.text(ast.peel(operand))
        typ = ast.nodes[declaration].type.get_canonical()
        require(ast.parents[declaration] == 0 and typ.kind.name in {"INT", "UINT", "LONG"}
                and 1 <= value == typ.get_size() <= 16
                and word[4:-1] == ["sizeof", "(", operand_text, ")"]
                and ast.nodes[declaration].spelling == operand_text,
                "SCALAR_SIZEOF_VALUE_UNPROVED")
        bindings["sizeof_operand_declaration"] = s.identity(declaration)
        bindings["retained_initializer_range"] = list(s.span(trait))
        initializer = s.text(trait)
    sa, _ = s.span(site)
    return LocalEdit((s.change(a, b, f"static int {name}={initializer}"),), bindings,
                     {"expression": {"form": "enumerator", "value": value}},
                     {"expression": {"form": "object_read", "direct_value_operand": True}},
                     (("assertion", sa), ("assertion_operand", s.span(use)[0])), s.span(site),
                     content={"assertion_not_ice": True})


SOURCE = (CursorKind.STATIC_ASSERT, "static_assert_operand", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
