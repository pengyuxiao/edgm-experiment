"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decision, result
from .native import require

LEGAL_SOURCE = (
    "int add(int a, int b) { return a + b; }\n"
    "int f(void) { return add(1, 2); }\n"
)
EXPECTED_ROLES = (("CALL_EXPR", 1), ("PARM_DECL", 2),)


def decide(facts, **_):
    params, args = facts.get("parameters"), facts.get("arguments")
    known = facts.get("fixed_prototype") is True and type(params) is int and type(args) is int
    return decision(params == args if known else None, "FIXED_ARITY_MATCH", "FIXED_ARITY_MISMATCH")


def propose(s, site):
    ast = s.ast
    call = ast.nodes[site]
    callee = call.referenced
    args = [ast.index.get(n) for n in call.get_arguments()]
    require(callee and callee.kind == K.FUNCTION_DECL and len(args) >= 2 and None not in args,
            "DIRECT_MULTI_ARGUMENT_CALL_REQUIRED")
    callee_id = ast.index.get(callee.canonical)
    typ = callee.type.get_canonical()
    require(callee_id is not None and typ.kind.name == "FUNCTIONPROTO" and not typ.is_function_variadic(),
            "FIXED_MAIN_FILE_PROTOTYPE_REQUIRED")
    require(s.reference(ast.children[site][0], K.FUNCTION_DECL) == callee_id, "DIRECT_CALLEE_REQUIRED")
    params = list(typ.argument_types())
    require(len(params) == len(args), "CONTROL_ARITY_UNPROVED")
    left_end = s.span(args[-2])[1]
    start, end = s.span(args[-1])
    require(s.data[left_end:start].strip() == b"," and ast.nodes[ast.peel(args[-1])].kind == K.INTEGER_LITERAL,
            "LAST_SIMPLE_ARGUMENT_REQUIRED")
    before = {"fixed_prototype": True, "parameters": len(params), "arguments": len(args)}
    return result(s, site, [s.change(left_end, end, "")], {"callee": s.identity(callee_id)},
                  before, {**before, "arguments": len(args[:-1])})


RULE = Rule("V2-09", "MR06", "6.5.2.2p2", "argument_count", decide)
SOURCE = (K.CALL_EXPR, "direct_prototype_arity", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
