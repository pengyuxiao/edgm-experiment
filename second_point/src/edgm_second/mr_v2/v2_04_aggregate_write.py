"""Whole-record assignment and recursive const subobject."""
from clang.cindex import CursorKind

from ..aggregate_analysis import modifiability
from ..c11_type_queries import Decision, kind
from .base import Rule


def decide(facts, *, record_fields=None):
    typ = facts.get("type")
    if kind(typ) != "RECORD" or facts.get("complete") is not True or facts.get("lvalue") is not True:
        return Decision("UNKNOWN", "COMPLETE_RECORD_LVALUE_UNPROVED")
    if record_fields is None:
        return Decision("UNKNOWN", "RECORD_FIELDS_UNPROVED")
    result = modifiability(typ, lvalue=True, complete=True, record_fields=record_fields)
    if result["status"] == "MODIFIABLE":
        return Decision("ALLOWED", result["reason"])
    if result["reason"] == "CONST_MEMBER":
        return Decision("DISALLOWED", result["reason"])
    return Decision("UNKNOWN", result["reason"])


RULE = Rule("V2-04", "MR03", "6.3.2.1p1;6.5.16p2", "not_modifiable_lvalue", decide)


def propose(s, site):
    """Qualify the scalar leaf of an isolated two-record aggregate copy."""
    from ..aggregate_analysis import K, record_key
    from ..native_array_analysis import operator
    from .fixed_shapes import has_closed_record_references
    from .native import LocalEdit, require

    ast = s.ast
    require(operator(ast.nodes[site], "Binary") == "=", "NOT_WHOLE_RECORD_ASSIGNMENT")
    lhs, rhs = ast.children[site]
    left, right = [s.reference(i, K.VAR_DECL) for i in (lhs, rhs)]
    require(left != right and all(s.unqualified(i, "RECORD") for i in (left, right)),
            "DIRECT_DISTINCT_PLAIN_RECORD_OBJECTS_REQUIRED")
    block = ast.parents[site]
    require(block is not None and ast.nodes[block].kind == K.COMPOUND_STMT, "ASSIGNMENT_NOT_DIRECT")
    body = ast.children[block]
    owner = ast.parents[block]
    require(owner is not None and ast.nodes[owner].kind == K.FUNCTION_DECL
            and not list(ast.nodes[owner].get_arguments())
            and len(body) >= 3 and body[-2] == site and ast.nodes[body[-1]].kind == K.RETURN_STMT,
            "PRIVATE_ASSIGNMENT_BODY_UNPROVED")
    declarations = []
    for stmt in body[:-2]:
        require(ast.nodes[stmt].kind == K.DECL_STMT, "OTHER_EFFECTS_IN_ASSIGNMENT_SCOPE")
        declarations.extend(ast.children[stmt])
    require(set(declarations) == {left, right}
            and len(declarations) == 2, "UNMODELED_AGGREGATE_OBJECTS")
    outer = ast.index.get(ast.nodes[left].type.get_canonical().get_declaration().canonical)
    other = ast.index.get(ast.nodes[right].type.get_canonical().get_declaration().canonical)
    require(outer is not None and outer == other, "COMMON_RECORD_IDENTITY_UNPROVED")
    wrapper, = s.children(outer, K.FIELD_DECL)
    inner = ast.index.get(ast.nodes[wrapper].type.get_canonical().get_declaration().canonical)
    require(inner is not None and inner != outer
            and all(ast.nodes[j].kind == K.STRUCT_DECL and ast.parents[j] == 0 for j in (outer, inner)),
            "PRIVATE_RECORD_SCOPE_UNPROVED")
    require(has_closed_record_references(s, outer, (left, right))
            and has_closed_record_references(s, inner, (wrapper,)),
            "PRIVATE_RECORD_SCOPE_UNPROVED")
    leaf, = s.children(inner, K.FIELD_DECL)
    require(s.unqualified(leaf, "INT") and not ast.nodes[leaf].is_bitfield()
            and [t[0] for t in s.lexical(leaf)] == ["int", ast.nodes[leaf].spelling],
            "PLAIN_INT_FIELD_REQUIRED")
    for decl in declarations:
        init, = s.children(decl, K.INIT_LIST_EXPR)
        sub, = ast.children[init]
        value, = ast.children[sub]
        require(ast.nodes[sub].kind == K.INIT_LIST_EXPR and ast.nodes[value].kind == K.INTEGER_LITERAL,
                "EXPLICIT_NESTED_LITERAL_INITIALIZER_REQUIRED")
    returned, = ast.children[body[-1]]
    read = ast.peel(returned)
    require(ast.nodes[read].kind == K.MEMBER_REF_EXPR
            and s.reference(read, K.FIELD_DECL) == leaf, "ORDINARY_LEAF_READ_REQUIRED")
    receiving, = ast.children[read]
    receiving = ast.peel(receiving)
    require(ast.nodes[receiving].kind == K.MEMBER_REF_EXPR
            and s.reference(receiving, K.FIELD_DECL) == wrapper, "MEMBER_PATH_UNPROVED")
    base, = ast.children[receiving]
    require(s.reference(base, K.VAR_DECL) in {left, right}, "READ_OBJECT_UNPROVED")

    fields = s.aggregates.fields
    key = record_key(s.identity(inner))
    leaf_id = s.identity(leaf)
    expected_leaf = {"levels": [{"kind": "INT", "const": True}]}

    def qualified(identity):
        items = fields(identity)
        if items is None or record_key(identity) != key:
            return items
        return [dict(item, type=expected_leaf) if item["identity"] == leaf_id else item
                for item in items]

    facts = {"type": ast.fact(ast.nodes[left].type), "complete": True, "lvalue": True}
    token = s.lexical(leaf)[0]
    assign = next(t for t in s.lexical(site) if t[0] == "=")
    binding = {"destination": s.identity(left), "source": s.identity(right), "outer": s.identity(outer),
               "nested": s.identity(inner), "member_path": [s.identity(wrapper), leaf_id],
               "original_leaf_type": ast.fact(ast.nodes[leaf].type), "variant_leaf_type": expected_leaf}
    return LocalEdit((s.change(*token[1:], "const int"),), binding, facts, facts,
                     (("assignment", assign[1]), ("left", s.span(lhs)[0])), s.span(site),
                     before_records=fields, after_records=qualified,
                     content={"object_name": ast.nodes[left].spelling, "const_member_name": ast.nodes[leaf].spelling})


SOURCE = (CursorKind.BINARY_OPERATOR, "aggregate_assignment", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
