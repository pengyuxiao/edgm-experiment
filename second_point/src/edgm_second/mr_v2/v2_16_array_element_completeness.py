"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decision, record_use, result
from .native import require

LEGAL_SOURCE = (
    "struct R { int x; };\n"
    "struct R entries[2];\n"
    "int f(void) { return entries[0].x; }\n"
)
EXPECTED_ROLES = (("STRUCT_DECL", 1), ("VAR_DECL", 1), ("ARRAY_SUBSCRIPT_EXPR", 1),)


def decide(facts, **_):
    return decision(facts.get("complete_at_use"), "COMPLETE_ARRAY_ELEMENT", "INCOMPLETE_ARRAY_ELEMENT")


def propose(s, site):
    node = s.ast.nodes[site]
    typ = node.type.get_canonical()
    require(s.ast.parents[site] == 0 and typ.kind.name == "CONSTANTARRAY",
            "FILE_SCOPE_FIXED_ARRAY_REQUIRED")
    elem = typ.element_type
    require(elem.get_canonical().kind.name == "RECORD" and elem.get_size() > 0
            and len(s.ast.children[site]) == 2, "COMPLETE_RECORD_ELEMENT_WITHOUT_INITIALIZER_REQUIRED")
    edits, tag = record_use(s, site, elem)
    words = s.lexical(site)
    require([t[0] for t in words] == ["struct", s.ast.nodes[tag].spelling, node.spelling,
                                      "[", str(typ.element_count), "]"], "DIRECT_RECORD_ARRAY_REQUIRED")
    return result(s, site, edits, {"record": s.identity(tag), "array": s.identity(site)},
                  {"complete_at_use": True}, {"complete_at_use": False},
                  anchors=[("array", node.location.offset), ("element_type", words[1][1])])


RULE = Rule("V2-16", "MR48", "6.7.6.2p1", "incomplete_array_element", decide)
SOURCE = (K.VAR_DECL, "record_array_element", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
