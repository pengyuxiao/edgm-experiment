"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decimal, decision, result
from .native import require

LEGAL_SOURCE = (
    "int f(int n) { if (n <= 0) return 0; int v[n]; int a[1] = {3}; v[0] = a[0]; return v[0]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("INIT_LIST_EXPR", 1),)


def decide(facts, **_):
    vla, initialized = facts.get("is_vla"), facts.get("initialized")
    known = type(vla) is bool and type(initialized) is bool
    return decision(not (vla and initialized) if known else None, "INITIALIZER_TYPE_PERMITTED", "VLA_INITIALIZER")


def propose(s, site):
    ast = s.ast
    block = s.block_var(site)
    node = ast.nodes[site]
    typ = node.type.get_canonical()
    require(typ.kind.name == "CONSTANTARRAY" and typ.element_type.get_canonical().kind.name == "INT",
            "FIXED_INT_ARRAY_REQUIRED")
    init = ast.variable_initializer(site)
    bounds = [i for i in ast.children[site] if i != init and ast.nodes[i].kind.is_expression()]
    require(init is not None and len(bounds) == 1, "BOUND_AND_INITIALIZER_REQUIRED")
    bound, = bounds
    value = decimal(s, bound)
    require(ast.nodes[init].kind == K.INIT_LIST_EXPR and value == typ.element_count == 1
            and len(ast.children[init]) == 1, "SINGLE_ELEMENT_INITIALIZER_REQUIRED")
    stmt = ast.parents[site]
    previous = ast.children[block][:ast.children[block].index(stmt)]
    choices = []
    for i in previous:
        for decl in s.children(i, K.VAR_DECL):
            if ast.nodes[decl].type.get_canonical().kind.name == "VARIABLEARRAY" and len(ast.children[decl]) == 1:
                expr = ast.peel(ast.children[decl][0])
                if ast.nodes[expr].kind == K.DECL_REF_EXPR:
                    choices.append((expr, decl))
    require(len(choices) == 1, "UNIQUE_EXISTING_VLA_BOUND_REQUIRED")
    expr, model = choices[0]
    param = s.reference(expr, K.PARM_DECL)
    name = s.text(expr)
    require(s.unqualified(param, "INT") and name == ast.nodes[param].spelling
            and not any(i < site and ast.nodes[i].spelling == name
                        for statement in previous for i in ast.children[statement] if ast.nodes[i].kind == K.VAR_DECL),
            "UNSHADOWED_INT_PARAMETER_BOUND_REQUIRED")
    return result(s, site, [s.change(*s.span(bound), name)],
                  {"model_array": s.identity(model), "parameter": s.identity(param), "array": s.identity(site)},
                  {"is_vla": False, "initialized": True}, {"is_vla": True, "initialized": True},
                  anchors=[("array", node.location.offset), ("initializer", s.span(init)[0])])


RULE = Rule("V2-21", "MR45", "6.7.6.2p4;6.7.9p3", "vla_initialization", decide)
SOURCE = (K.VAR_DECL, "initialized_fixed_array", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
