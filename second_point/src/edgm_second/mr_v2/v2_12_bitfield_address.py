"""Bounded C11 rule with a fixed legal control."""
from ..bitfield_queries import address_constraint
from ..native_array_analysis import operator
from .base import Rule
from .fixed_shapes import K, declaration_semicolon, node_children, result
from .native import require

LEGAL_SOURCE = (
    "struct R { unsigned int bits : 1; unsigned int plain; };\n"
    "unsigned int *f(struct R *p) { return &p->plain; }\n"
)
EXPECTED_ROLES = (("FIELD_DECL", 2), ("MEMBER_REF_EXPR", 1), ("UNARY_OPERATOR", 1),)


def decide(facts, **_):
    return address_constraint(bitfield=facts.get("bitfield"), category=facts.get("category"),
                              register=facts.get("register"))


def propose(s, site, *, equivalent_unsigned=False):
    ast = s.ast
    member, = node_children(s, site, 1, "ADDRESS_OPERAND_REQUIRED")
    member = ast.peel(member)
    require(operator(ast.nodes[site], "Unary") == "&" and ast.nodes[member].kind == K.MEMBER_REF_EXPR,
            "ADDRESS_OF_DIRECT_MEMBER_REQUIRED")
    field = s.reference(member, K.FIELD_DECL)
    node = ast.nodes[field]
    require(ast.nodes[ast.parents[field]].kind == K.STRUCT_DECL and not node.is_bitfield()
            and s.unqualified(field, "UINT") and s.refs(field, {K.MEMBER_REF_EXPR}) == [member],
            "UNIQUE_UNSIGNED_ORDINARY_FIELD_REQUIRED")
    tokens = s.lexical(field)
    words = [token[0] for token in tokens]
    plain = words == ["unsigned", "int", node.spelling]
    if equivalent_unsigned and not plain and words and words[-1] == node.spelling:
        specifiers = words[:-1]
        plain = specifiers in (["unsigned"], ["int", "unsigned"])
        if not plain and len(specifiers) == 1:
            aliases = s.children(field, K.TYPE_REF)
            if len(aliases) == 1:
                alias = ast.nodes[aliases[0]].referenced
                written = node.type.get_declaration()
                plain = (alias is not None and alias.kind == K.TYPEDEF_DECL
                         and alias.canonical == written.canonical and alias.spelling == specifiers[0]
                         and alias.underlying_typedef_type.get_canonical().kind.name == "UINT")
    require(plain, "SIMPLE_UNSIGNED_FIELD_REQUIRED")
    declaration_semicolon(s, field)
    name = tokens[-1]
    before = {"bitfield": False, "category": "LVALUE", "register": False}
    return result(s, site, [s.change(*name[1:], name[0] + ":1")], {"field": s.identity(field)},
                  before, {**before, "bitfield": True},
                  anchors=[("address", s.span(site)[0]), ("field", ast.nodes[member].location.offset)])


RULE = Rule("V2-12", "MR01", "6.5.3.2p1;6.7.2.1p4", "address_of_bitfield", decide)
SOURCE = (K.UNARY_OPERATOR, "address_of_record_member", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
