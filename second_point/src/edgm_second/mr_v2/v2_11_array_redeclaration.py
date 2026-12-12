"""Bounded C11 rule with a fixed legal control."""
from ..c11_type_queries import array_bounds, compatibility
from .base import Rule
from .fixed_shapes import K, decision, declaration_semicolon, result
from .native import require

LEGAL_SOURCE = (
    "extern int samples[3];\n"
    "extern int samples[3];\n"
    "int read(void) { return samples[1]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("ARRAY_SUBSCRIPT_EXPR", 1),)


def decide(facts, **_):
    if facts.get("same_scope_entity") is not True:
        return decision(None, "", "")
    status = compatibility(facts.get("first"), facts.get("second")).status
    return decision({"COMPATIBLE": True, "INCOMPATIBLE": False}.get(status),
                    "SAME_SCOPE_COMPATIBLE_TYPES", "SAME_SCOPE_ARRAY_TYPES_CONFLICT")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    previous = ast.index.get(node.canonical)
    require(previous not in {None, site} and ast.parents[site] == ast.parents[previous] == 0
            and node.storage_class.name == ast.nodes[previous].storage_class.name == "EXTERN",
            "FILE_SCOPE_EXTERN_REDECLARATION_REQUIRED")
    require(sum(n.kind == K.VAR_DECL and n.canonical == node.canonical for n in ast.nodes) == 2,
            "EXACTLY_TWO_ARRAY_DECLARATIONS_REQUIRED")
    first, second = (ast.fact(ast.nodes[n].type) for n in (previous, site))
    bounds = array_bounds(second)
    require(len(bounds) == 1 and bounds[0]["kind"] == "CONSTANTARRAY"
            and 0 < bounds[0]["value"] < 32000, "SMALL_COMPLETE_CONSTANT_ARRAY_REQUIRED")
    width = bounds[0]["value"]
    for i in (previous, site):
        require([t[0] for t in s.lexical(i)] == ["extern", "int", node.spelling, "[", str(width), "]"],
                "ONE_WRITTEN_EXTERN_ARRAY_BOUND_REQUIRED")
        declaration_semicolon(s, i)
    change = s.change(*s.lexical(site)[4][1:], str(width + 1))
    modified = {**second, "levels": [{**second["levels"][0], "bound": width + 1}, *second["levels"][1:]]}
    before = {"same_scope_entity": True, "first": first, "second": second}
    return result(s, site, [change], {"first": s.identity(previous), "second": s.identity(site)},
                  before, {**before, "second": modified}, anchors=[("declaration", node.location.offset)])


RULE = Rule("V2-11", "MR19", "6.7p4;6.7.6.2p6", "conflicting_array_declarations", decide)
SOURCE = (K.VAR_DECL, "constant_array_redeclaration", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
