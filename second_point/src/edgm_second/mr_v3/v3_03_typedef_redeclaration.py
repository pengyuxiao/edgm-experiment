"""Change the underlying type of a second same-scope typedef declaration."""
from ..mr_v2.base import Rule
from ..mr_v2.fixed_shapes import K, decision, result
from ..mr_v2.native import require


def decide(facts, **_):
    first, second = facts.get("first_kind"), facts.get("second_kind")
    known = facts.get("same_scope_typedef") is True and first in {"INT", "LONG"} and second in {"INT", "LONG"}
    return decision(first == second if known else None, "COMPATIBLE_TYPEDEF_REDECLARATION",
                    "INCOMPATIBLE_TYPEDEF_REDECLARATION")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    block = s.block_var(site)
    aliases = [i for i, candidate in enumerate(ast.nodes) if candidate.kind == K.TYPEDEF_DECL
               and candidate.canonical == node.canonical]
    require(len(aliases) == 2 and aliases[1] == site and s.block_var(aliases[0]) == block,
            "SECOND_SAME_SCOPE_TYPEDEF_REQUIRED")
    first, _ = aliases
    require(s.refs(first, {K.TYPE_REF}) == [], "TYPEDEF_CONSUMERS_OUTSIDE_PROOF")
    tokens = s.lexical(site)
    name = node.spelling
    spellings = {("int",), ("signed",), ("signed", "int"), ("int", "signed")}
    for i in aliases:
        words = [token[0] for token in s.lexical(i)]
        require(words[0] == "typedef" and words[-1] == name
                and tuple(words[1:-1]) in spellings
                and ast.nodes[i].underlying_typedef_type.get_canonical().kind.name == "INT",
                "DIRECT_INT_TYPEDEFS_REQUIRED")
    return result(s, site, [s.change(tokens[1][1], tokens[-2][2], "long")],
                  {"first": s.identity(first), "second": s.identity(site)},
                  {"same_scope_typedef": True, "first_kind": "INT", "second_kind": "INT", "typedef_name": name},
                  {"same_scope_typedef": True, "first_kind": "INT", "second_kind": "LONG", "typedef_name": name},
                  anchors=[("redeclared_name", tokens[-1][1])])


RULE = Rule("V3-03", "", "6.7p3", "incompatible_typedef_redeclaration", decide)
SOURCE = (K.TYPEDEF_DECL, "typedef_redeclaration", propose)
