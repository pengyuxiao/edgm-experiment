"""Preserve object uses while introducing the register/alignment conflict."""
from ..mr_v2.base import Rule
from ..mr_v2.fixed_shapes import K, decision, result
from ..mr_v2.native import require


def decide(facts, **_):
    aligned, register = facts.get("alignment_specified"), facts.get("register")
    known = type(aligned) is bool and type(register) is bool
    return decision(not (aligned and register) if known else None, "ALIGNMENT_STORAGE_PERMITTED",
                    "REGISTER_OBJECT_ALIGNMENT")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    block = s.block_var(site)
    require(node.storage_class.name == "NONE" and node.linkage.name == "NO_LINKAGE" and s.unqualified(site, "INT"),
            "AUTOMATIC_INT_REQUIRED")
    tokens = s.lexical(site)
    words = [t[0] for t in tokens]
    align_forms = (["_Alignas", "(", "int", ")"],
                   ["_Alignas", "(", "_Alignof", "(", "int", ")", ")"])
    alignment = next((form for form in align_forms if words[:len(form)] == form), None)
    require(alignment is not None and len(s.children(site, K.ALIGNED_ATTR)) == 1,
            "DIRECT_NATURAL_ALIGNMENT_REQUIRED")
    specifier = len(alignment)
    require(words[specifier:specifier + 3] == ["int", node.spelling, "="],
            "DIRECT_INT_DECLARATION_REQUIRED")
    initializers = s.children(site, K.INTEGER_LITERAL)
    require(len(initializers) == 1 and ast.children[site][-1] == initializers[0]
            and len(ast.children[site]) == 2, "SINGLE_INT_LITERAL_INITIALIZER_REQUIRED")
    uses = s.refs(site, {K.DECL_REF_EXPR})
    require(len(uses) == 1, "SOLE_VALUE_REFERENCE_REQUIRED")
    returns = s.children(block, K.RETURN_STMT)
    require(len(returns) == 1 and len(ast.children[returns[0]]) == 1
            and ast.peel(ast.children[returns[0]][0]) == uses[0],
            "DIRECT_RETURN_VALUE_REQUIRED")
    return result(s, site, [s.change(*tokens[specifier][1:], "register int")], {"object": s.identity(site)},
                  {"alignment_specified": True, "register": False, "object_name": node.spelling},
                  {"alignment_specified": True, "register": True, "object_name": node.spelling},
                  anchors=[("alignment", tokens[0][1]), ("storage_class", tokens[specifier][1]),
                           ("object", tokens[specifier + 1][1])])


RULE = Rule("V3-02", "", "6.7.5p2", "alignment_register_conflict", decide)
SOURCE = (K.VAR_DECL, "aligned_local_object", propose)
