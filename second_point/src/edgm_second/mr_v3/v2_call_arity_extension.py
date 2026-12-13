"""Opt-in V2-09 extension for removing the sole argument of a fixed prototype."""
from ..mr_v2.fixed_shapes import K, result
from ..mr_v2.native import require
from ..mr_v2.v2_09_call_arity import RULE, SOURCE as BASE_SOURCE, propose as propose_base


def propose(s, site):
    ast = s.ast
    call = ast.nodes[site]
    arguments = list(call.get_arguments())
    if len(arguments) != 1:
        return propose_base(s, site)
    callee = call.referenced
    require(callee is not None and callee.kind == K.FUNCTION_DECL,
            "DIRECT_FUNCTION_DECLARATION_REQUIRED")
    callee_id = ast.index.get(callee.canonical)
    typ = callee.type.get_canonical()
    require(callee_id is not None and typ.kind.name == "FUNCTIONPROTO" and not typ.is_function_variadic(),
            "FIXED_MAIN_FILE_PROTOTYPE_REQUIRED")
    require(s.reference(ast.children[site][0], K.FUNCTION_DECL) == callee_id
            and len(list(typ.argument_types())) == 1, "BOUND_SINGLE_PARAMETER_REQUIRED")
    arg = ast.index.get(arguments[0])
    require(arg is not None and ast.nodes[ast.peel(arg)].kind == K.INTEGER_LITERAL,
            "SOLE_SIMPLE_ARGUMENT_REQUIRED")
    start, end = s.span(arg)
    original = {"fixed_prototype": True, "parameters": 1, "arguments": 1}
    return result(s, site, [s.change(start, end, "")], {"callee": s.identity(callee_id)},
                  original, {**original, "arguments": 0})


SOURCE = (BASE_SOURCE[0], BASE_SOURCE[1], propose)
