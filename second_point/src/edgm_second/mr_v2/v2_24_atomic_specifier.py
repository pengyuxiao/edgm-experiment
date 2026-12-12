"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decision, declaration_semicolon, result
from .native import require

LEGAL_SOURCE = (
    "static _Atomic(int) value;\n"
    "int f(void) { return value; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 1), ("DECL_REF_EXPR", 1),)


def decide(facts, **_):
    qualified = facts.get("qualified_operand")
    return decision(not qualified if type(qualified) is bool else None,
                    "UNQUALIFIED_ATOMIC_TYPE_OPERAND", "QUALIFIED_ATOMIC_TYPE_OPERAND")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    words = s.lexical(site)
    require(ast.parents[site] == 0 and node.type.get_canonical().kind.name == "ATOMIC"
            and [t[0] for t in words] == ["static", "_Atomic", "(", "int", ")", node.spelling],
            "UNINITIALIZED_FILE_ATOMIC_INT_SPECIFIER_REQUIRED")
    require(not s.refs(site, {K.DECL_REF_EXPR}), "ATOMIC_OBJECT_HAS_OTHER_USES")
    declaration_semicolon(s, site)
    return result(s, site, [s.change(*words[3][1:], "const int")], {"declaration": s.identity(site)},
                  {"qualified_operand": False}, {"qualified_operand": True},
                  anchors=[("atomic", words[1][1]), ("type_name", words[3][1])])


RULE = Rule("V2-24", "MR52", "6.7.2.4p3", "invalid_atomic_type", decide)
SOURCE = (K.VAR_DECL, "atomic_type_specifier", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
