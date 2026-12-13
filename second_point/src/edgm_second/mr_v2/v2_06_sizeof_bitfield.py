"""sizeof expression that designates an actual field whose bit-field status changes."""
from clang.cindex import CursorKind

from ..bitfield_queries import sizeof_constraint
from ..c11_type_queries import Decision
from .base import Rule


def decide(facts, *, record_fields=None):
    bitfield = facts.get("bitfield")
    if type(bitfield) is not bool or facts.get("complete") is not True:
        return Decision("UNKNOWN", "FIELD_DESIGNATION_OR_TYPE_UNPROVED")
    result = sizeof_constraint(facts.get("type"), bitfield=bitfield, complete=True)
    if result.status == "DISALLOWED" and result.reason != "DESIGNATES_BITFIELD":
        return Decision("UNKNOWN", "INDEPENDENT_SIZEOF_TYPE_CONSTRAINT")
    return result


RULE = Rule("V2-06", "MR37", "6.5.3.4p1", "sizeof_bitfield", decide)


def propose(s, site):
    """An ordinary field becomes a legal bit-field at its sole direct sizeof use."""
    from ..aggregate_analysis import K
    from .fixed_shapes import has_closed_record_references
    from .native import LocalEdit, require

    ast = s.ast
    operand = s.expressions.sizeof_expression(site)
    require(operand is not None, "SIZEOF_EXPRESSION_REQUIRED")
    member = ast.peel(operand)
    require(ast.nodes[member].kind == K.MEMBER_REF_EXPR, "DIRECT_MEMBER_REQUIRED")
    field = s.reference(member, K.FIELD_DECL)
    owner = ast.parents[field]
    require(ast.nodes[owner].kind == K.STRUCT_DECL and s.children(owner, K.FIELD_DECL) == [field]
            and s.unqualified(field, "UINT") and not ast.nodes[field].is_bitfield(),
            "PRIVATE_SINGLE_UNSIGNED_FIELD_REQUIRED")
    receiver, = ast.children[member]
    obj = s.reference(receiver, K.VAR_DECL)
    block = s.block_var(obj)
    function = ast.parents[block]
    require(s.unqualified(obj, "RECORD") and ast.nodes[block].kind == K.COMPOUND_STMT
            and function is not None and ast.nodes[function].kind == K.FUNCTION_DECL
            and not list(ast.nodes[function].get_arguments()), "PRIVATE_RECORD_SCOPE_UNPROVED")
    result = ast.above(site)[1]
    require(result is not None and ast.nodes[result].kind == K.RETURN_STMT,
            "DIRECT_RETURN_CONTEXT_REQUIRED")
    body = [ast.parents[obj], result]
    if ast.parents[owner] == 0:
        require(has_closed_record_references(s, owner, (obj,)), "PRIVATE_RECORD_SCOPE_UNPROVED")
    else:
        record_statement = ast.parents[owner]
        require(ast.nodes[function].storage_class.name == "STATIC"
                and record_statement is not None and ast.nodes[record_statement].kind == K.DECL_STMT
                and ast.children[record_statement] == [owner] and ast.parents[record_statement] == block
                and s.refs(owner, {K.TYPE_REF})
                and all(ast.parents[i] == obj for i in s.refs(owner, {K.TYPE_REF})),
                "BLOCK_PRIVATE_RECORD_SCOPE_UNPROVED")
        body.insert(0, record_statement)
    require(ast.children[block] == body,
            "OTHER_BODY_EFFECTS_UNPROVED")
    init, = s.children(obj, K.INIT_LIST_EXPR)
    value, = ast.children[init]
    value = ast.peel(value)
    require(ast.nodes[value].kind == K.INTEGER_LITERAL and s.text(value) in {"0", "1"},
            "REPRESENTABLE_BITFIELD_INITIALIZER_REQUIRED")
    require(s.refs(field, {K.MEMBER_REF_EXPR}) == [member]
            and s.refs(obj, {K.DECL_REF_EXPR}) == [ast.peel(receiver)], "RECEIVER_OR_FIELD_HAS_OTHER_USES")
    words = s.lexical(field)
    name = ast.nodes[field].spelling
    require([t[0] for t in words] == ["unsigned", "int", name], "FIELD_DECLARATOR_UNPROVED")
    before = {"type": ast.fact(ast.nodes[field].type), "bitfield": False, "complete": True}
    a, _ = s.span(site)
    return LocalEdit((s.change(*words[-1][1:], f"{name}:1"),),
                     {"record": s.identity(owner), "field": s.identity(field), "object": s.identity(obj)},
                     before, {**before, "bitfield": True},
                     (("sizeof", a), ("operand", s.span(member)[0]), ("field", ast.nodes[member].location.offset)),
                     s.span(site), content={"sizeof_designates_bitfield": True})


SOURCE = (CursorKind.CXX_UNARY_EXPR, "sizeof_field", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
