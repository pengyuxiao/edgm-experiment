"""Explicit unary indirection after value conversion."""
from clang.cindex import CursorKind

from ..c11_type_queries import ARITHMETIC_KINDS, Decision, array_conversion, kind
from .base import Rule


def decide(facts, *, record_fields=None):
    operand = array_conversion(facts.get("operand"))["after"]
    tag = kind(operand)
    if tag == "POINTER":
        return Decision("ALLOWED", "POINTER_OPERAND")
    if tag in ARITHMETIC_KINDS | {"RECORD", "VOID"}:
        return Decision("DISALLOWED", "POINTER_OPERAND_REQUIRED")
    return Decision("UNKNOWN", "INDIRECTION_OPERAND_UNPROVED")


RULE = Rule("V2-02", "MR04", "6.5.3.2p2", "invalid_indirection", decide)


def propose(s, site):
    """Keep the actual sole dereference and change its isolated local operand."""
    from ..aggregate_analysis import K
    from ..native_array_analysis import operator
    from .native import LocalEdit, require

    ast = s.ast
    require(operator(ast.nodes[site], "Unary") == "*", "NOT_EXPLICIT_INDIRECTION")
    _, context = ast.above(site)
    require(context is not None and ast.nodes[context].kind == K.RETURN_STMT,
            "DIRECT_RETURN_CONTEXT_REQUIRED")
    operand, = ast.children[site]
    bare = ast.peel(operand)
    pointer = s.reference(bare, K.VAR_DECL)
    block = s.block_var(pointer)
    require(s.refs(pointer, {K.DECL_REF_EXPR}) == [bare], "POINTER_HAS_OTHER_USES")
    decl = ast.nodes[pointer]
    decl_tokens = s.lexical(pointer)
    words = [t[0] for t in decl_tokens]
    require(words[:5] == ["int", "*", decl.spelling, "=", "&"] and len(words) == 6,
            "POINTER_INITIALIZER_OUTSIDE_SUBSET")
    initial, = ast.children[pointer]
    require(operator(ast.nodes[initial], "Unary") == "&", "ADDRESS_INITIALIZER_UNPROVED")
    original, = ast.children[initial]
    scalar = s.reference(original, K.VAR_DECL)
    require(s.block_var(scalar) == block and s.unqualified(scalar, "INT")
            and ast.nodes[scalar].location.offset < decl.location.offset,
            "ADDRESS_SOURCE_NOT_PRIOR_PLAIN_LOCAL")
    require(s.text(bare) == decl.spelling and s.text(original) == words[5],
            "PLAIN_DIRECT_REFERENCES_REQUIRED")
    # Restrict the new read to a prior initialized int; no other use may
    # expose or change its value before this address initializer.
    init_kind = s.children(scalar, K.INTEGER_LITERAL)
    require(len(init_kind) == len(ast.children[scalar]) == 1
            and s.refs(scalar, {K.DECL_REF_EXPR}) == [ast.peel(original)],
            "SCALAR_INITIALIZED_VALUE_UNPROVED")
    control = ast.fact(decl.type)
    after = ast.fact(ast.nodes[scalar].type)
    a, _ = s.span(site)
    return LocalEdit((s.change(*decl_tokens[1][1:], ""), s.change(*decl_tokens[4][1:], "")),
                     {"pointer": s.identity(pointer), "value_source": s.identity(scalar)},
                     {"operand": control}, {"operand": after}, (("unary_star", a),), s.span(site),
                     content={"operand_type": ["int", "signed int"]})


SOURCE = (CursorKind.UNARY_OPERATOR, "indirection", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
