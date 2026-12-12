"""Unresolved diagnostic duty with a fixed legal C11 control."""
from ..c11_type_queries import Decision
from ..function_call_analysis import fixed_argument_conversion
from .base import Rule
from .fixed_shapes import K, ancestors, node_children, result
from .native import require

LEGAL_SOURCE = (
    "long f(int x) { return x; }\n"
)
EXPECTED_ROLES = (("RETURN_STMT", 1), ("DECL_REF_EXPR", 1),)


def decide(facts, **_):
    conversion = fixed_argument_conversion(facts.get("declared"), facts.get("actual"))
    if conversion.status == "ALLOWED":
        return conversion
    return Decision("UNKNOWN", "RETURN_CONVERSION_DIAGNOSTIC_DUTY_UNPROVED:" + conversion.reason)


def propose(s, site):
    ast = s.ast
    operand, = node_children(s, site, 1, "VALUE_RETURN_REQUIRED")
    current = s.reference(operand, K.VAR_DECL)
    block = s.block_var(current)
    owner = ancestors(s, site, K.FUNCTION_DECL)
    require(owner is not None and ast.parents[site] == block, "DIRECT_LOCAL_RETURN_REQUIRED")
    target = ast.fact(ast.nodes[owner].result_type)
    actual = ast.fact(ast.nodes[current].type)
    require(ast.nodes[current].type.get_canonical().kind.name == "RECORD"
            and len(s.children(current, K.INIT_LIST_EXPR)) == 1
            and fixed_argument_conversion(target, actual).status == "ALLOWED", "COMPATIBLE_RECORD_RETURN_REQUIRED")
    choices = []
    for stmt in ast.children[block][:ast.children[block].index(site)]:
        require(ast.nodes[stmt].kind == K.DECL_STMT, "RETURN_SCOPE_HAS_INTERVENING_EFFECTS")
        decl, = node_children(s, stmt, 1, "ISOLATED_RETURN_SOURCE_DECL_REQUIRED")
        node = ast.nodes[decl]
        if (decl != current and node.kind == K.VAR_DECL and node.type.get_canonical().kind.name == "RECORD"
                and len(s.children(decl, K.INIT_LIST_EXPR)) == 1
                and fixed_argument_conversion(target, ast.fact(node.type)).status == "DISALLOWED"):
            choices.append(decl)
    require(len(choices) == 1, "UNIQUE_INCOMPATIBLE_INITIALIZED_RECORD_REQUIRED")
    other, = choices
    expression = ast.peel(operand)
    before = {"declared": target, "actual": actual}
    return result(s, site, [s.change(*s.span(expression), ast.nodes[other].spelling)],
                  {"function": s.identity(owner), "before_source": s.identity(current),
                   "after_source": s.identity(other)}, before,
                  {**before, "actual": ast.fact(ast.nodes[other].type)},
                  anchors=[("return_operand", s.span(expression)[0])])


RULE = Rule("V2-10", "MR08", "6.8.6.4p3;6.5.16.1p1", "incompatible_return", decide)
SOURCE = (K.RETURN_STMT, "record_return_expression", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
