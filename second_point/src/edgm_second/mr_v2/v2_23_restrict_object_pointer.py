"""Bounded C11 rule with a fixed legal control."""
from ..native_array_analysis import operator
from .base import Rule
from .fixed_shapes import K, decimal, decision, result
from .native import require

LEGAL_SOURCE = (
    "int f(int * restrict p) { return *p; }\n"
)
EXPECTED_ROLES = (("PARM_DECL", 1), ("UNARY_OPERATOR", 1),)


def decide(facts, **_):
    target = facts.get("qualified_target")
    if facts.get("restrict_pointer") is not True or target not in {"INT", "FUNCTIONPROTO"}:
        return decision(None, "", "")
    return decision(target != "FUNCTIONPROTO", "RESTRICT_OBJECT_POINTER", "RESTRICT_FUNCTION_POINTER")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    typ = node.type.get_canonical()
    words = s.lexical(site)
    require(typ.kind.name == "POINTER" and typ.is_restrict_qualified()
            and typ.get_pointee().get_canonical().kind.name == "INT"
            and [t[0] for t in words] == ["int", "*", "restrict", node.spelling],
            "WRITTEN_RESTRICT_INT_POINTER_REQUIRED")
    candidates = [i for i, n in enumerate(ast.nodes) if n.kind == K.TYPEDEF_DECL and ast.parents[i] == 0
                  and n.location.offset < node.location.offset
                  and n.underlying_typedef_type.get_canonical().kind.name == "FUNCTIONPROTO"]
    require(len(candidates) == 1, "UNIQUE_VISIBLE_FUNCTION_TYPEDEF_REQUIRED")
    typedef = candidates[0]
    owner = ast.parents[site]
    require(owner is not None and ast.nodes[owner].kind == K.FUNCTION_DECL
            and s.children(owner, K.PARM_DECL) == [site]
            and ast.nodes[typedef].spelling != node.spelling, "UNSHADOWED_SINGLE_PARAMETER_REQUIRED")
    refs = s.refs(site, {K.DECL_REF_EXPR})
    require(len(refs) == 1, "UNIQUE_POINTER_REFERENCE_REQUIRED")
    child, context = ast.above(refs[0])
    require(context is not None and ast.nodes[context].kind == K.BINARY_OPERATOR
            and operator(ast.nodes[context], "Binary") in {"==", "!="}
            and len(ast.children[context]) == 2 and ast.children[context][0] == child
            and decimal(s, ast.children[context][1]) == 0, "POINTER_NULL_COMPARISON_ONLY")
    first = words[0]
    return result(s, site, [s.change(*first[1:], ast.nodes[typedef].spelling)],
                  {"parameter": s.identity(site), "function_typedef": s.identity(typedef)},
                  {"restrict_pointer": True, "qualified_target": "INT"},
                  {"restrict_pointer": True, "qualified_target": "FUNCTIONPROTO"},
                  anchors=[("type", first[1]), ("restrict", words[2][1]), ("name", node.location.offset)])


RULE = Rule("V2-23", "MR56", "6.7.3p2", "invalid_restrict_type", decide)
SOURCE = (K.PARM_DECL, "restrict_pointer_type", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
