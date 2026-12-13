"""Opt-in fixed-prototype call adapter with physical argument boundaries."""
from ..mr_v2.fixed_shapes import K, result
from ..mr_v2.native import require
from ..mr_v2.v2_09_call_arity import RULE, SOURCE as BASE_SOURCE
from .source_analysis import comments_as_space


def propose(s, site):
    ast = s.ast
    call = ast.nodes[site]
    children = ast.children[site]
    require(children, "DIRECT_FUNCTION_DECLARATION_REQUIRED")
    designator = ast.peel(children[0])
    node = ast.nodes[designator]
    callee = node.referenced
    require(node.kind == K.DECL_REF_EXPR and callee is not None and callee.kind == K.FUNCTION_DECL,
            "DIRECT_FUNCTION_DECLARATION_REQUIRED")
    require(call.referenced is None or call.referenced.canonical == callee.canonical,
            "REFERENCE_IDENTITY_UNPROVED")
    callee_id = ast.index.get(callee.canonical)
    typ = node.type.get_canonical()
    require(callee_id is not None and typ.kind.name == "FUNCTIONPROTO" and not typ.is_function_variadic(),
            "FIXED_MAIN_FILE_PROTOTYPE_REQUIRED")
    require(s.reference(designator, K.FUNCTION_DECL) == callee_id, "DIRECT_CALLEE_REQUIRED")
    args = [ast.index.get(arg) for arg in call.get_arguments()]
    parameters = len(list(typ.argument_types()))
    require(None not in args, "ARGUMENT_IDENTITY_UNPROVED")
    require(len(args) == parameters, "CONTROL_ARITY_UNPROVED")
    require(args, "NO_ARGUMENT_TO_REMOVE")
    last = args[-1]
    reason = "SOLE_SIMPLE_ARGUMENT_REQUIRED" if len(args) == 1 else "LAST_SIMPLE_ARGUMENT_REQUIRED"
    require(ast.nodes[ast.peel(last)].kind == K.INTEGER_LITERAL, reason)
    start, end = s.span(last)
    if len(args) > 1:
        left_end = s.span(args[-2])[1]
        require(comments_as_space(s.data[left_end:start]).strip() == b",", "ARGUMENT_SEPARATOR_UNPROVED")
        start = left_end
    lexical = s.lexical(site)
    require(lexical and lexical[-1][0] == ")" and end <= lexical[-1][1],
            "ARGUMENT_LIST_END_UNPROVED")
    original = {"fixed_prototype": True, "parameters": parameters, "arguments": len(args)}
    return result(s, site, [s.change(start, end, "")], {"callee": s.identity(callee_id)},
                  original, {**original, "arguments": len(args) - 1},
                  anchors=[("callee_designator", s.span(designator)[0]), ("argument_list_end", lexical[-1][1])])


SOURCE = (BASE_SOURCE[0], BASE_SOURCE[1], propose)
