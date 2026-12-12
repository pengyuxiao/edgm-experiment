"""Bounded C11 rule with a fixed legal control."""
from ..native_array_analysis import operator
from .base import Rule
from .fixed_shapes import K, ancestors, decision, record_use, result
from .native import require

LEGAL_SOURCE = (
    "struct R { int x; };\n"
    "int f(void) { return (struct R){ .x = 3 }.x; }\n"
)
EXPECTED_ROLES = (("COMPOUND_LITERAL_EXPR", 1), ("MEMBER_REF_EXPR", 1),)


def decide(facts, **_):
    return decision(facts.get("complete_at_use"),
                    "COMPLETE_RECORD_COMPOUND_LITERAL", "INCOMPLETE_RECORD_COMPOUND_LITERAL")


def propose(s, site):
    ast = s.ast
    typ = ast.nodes[site].type
    _, owner = ast.above(site)
    require(typ.get_canonical().kind.name == "RECORD" and typ.get_size() > 0
            and owner is not None and ast.nodes[owner].kind == K.UNARY_OPERATOR
            and operator(ast.nodes[owner], "Unary") == "&", "ADDRESS_OF_COMPLETE_RECORD_LITERAL_REQUIRED")
    edits, tag = record_use(s, site, typ)
    function = ancestors(s, site, K.FUNCTION_DECL)
    require(function is not None, "LOCAL_COMPOUND_LITERAL_REQUIRED")
    start, end = s.span(function)
    refs = [i for i in s.refs(tag, {K.TYPE_REF})
            if start <= ast.nodes[i].location.offset < end]
    require(len(refs) == 1 and s.span(site)[0] <= ast.nodes[refs[0]].location.offset < s.span(site)[1],
            "OTHER_RECORD_TYPE_USE_IN_MOVED_SCOPE")
    words = s.lexical(site)
    require([t[0] for t in words[:4]] == ["(", "struct", ast.nodes[tag].spelling, ")"],
            "DIRECT_STRUCT_TYPE_NAME_REQUIRED")
    require(len(s.children(site, K.INIT_LIST_EXPR)) == 1, "RECORD_INITIALIZER_REQUIRED")
    return result(s, site, edits, {"record": s.identity(tag), "address_operand": s.span(owner)},
                  {"complete_at_use": True}, {"complete_at_use": False},
                  anchors=[("type_name", words[2][1]), ("literal", words[0][1])])


RULE = Rule("V2-20", "MR57", "6.5.2.5p1", "incomplete_compound_literal", decide)
SOURCE = (K.COMPOUND_LITERAL_EXPR, "record_compound_literal", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
