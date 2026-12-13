"""Shared checks for deliberately bounded, source-backed C11 forms."""
import re

from ..aggregate_analysis import K
from ..c11_type_queries import Decision
from ..semantic_adaptation import integer_expression
from .native import LocalEdit, require

SEMICOLON = re.compile(rb"[ \t\r\n\v\f]*;")


def decision(legal, allowed, violated):
    if type(legal) is not bool:
        return Decision("UNKNOWN", "REQUIRED_SEMANTIC_FACT_MISSING")
    return Decision("ALLOWED" if legal else "DISALLOWED", allowed if legal else violated)


def node_children(s, node, count, reason):
    children = s.ast.children[node]
    require(len(children) == count, reason)
    return children


def has_closed_record_references(s, tag, consumers):
    """Check a named, standalone definition and its exact written type consumers."""
    ast = s.ast
    cursor = ast.nodes[tag]
    if not cursor.spelling or not cursor.is_definition():
        return False
    declaration_semicolon(s, tag)
    declarations = [i for i, node in enumerate(ast.nodes)
                    if node.kind == cursor.kind and node.canonical == cursor.canonical]
    references = s.refs(tag, {K.TYPE_REF})
    return (declarations == [tag] and
            sorted(ast.parents[i] for i in references) == sorted(consumers))


def ancestors(s, node, kind):
    parent = s.ast.parents[node]
    while parent is not None and s.ast.nodes[parent].kind != kind:
        parent = s.ast.parents[parent]
    return parent


def decimal(s, node):
    bare = s.ast.peel(node)
    text = s.text(bare)
    require(s.ast.nodes[bare].kind == K.INTEGER_LITERAL and re.fullmatch(r"0|[1-9][0-9]*", text),
            "PLAIN_DECIMAL_INT_REQUIRED")
    require(s.ast.nodes[bare].type.get_canonical().kind.name == "INT", "INT_LITERAL_REQUIRED")
    return int(text)


def declaration_semicolon(s, node):
    _, end = s.span(node)
    match = SEMICOLON.match(s.data, end)
    require(match is not None, "ISOLATED_DECLARATION_REQUIRED")
    return match.end()


def result(s, site, edits, bindings, before, after, *, anchors=None):
    span = s.span(site)
    return LocalEdit(tuple(edits), bindings, before, after,
                     tuple(anchors or (("expression_start", span[0]),)), span)


def enum_literal(s, reference, *, unique=True):
    """An isolated file-scope, one-item anonymous enum with a written int literal."""
    atom = s.reference(reference, K.ENUM_CONSTANT_DECL)
    parent = s.ast.parents[atom]
    require(parent is not None and s.ast.nodes[parent].kind == K.ENUM_DECL
            and s.ast.parents[parent] == 0 and s.children(parent, K.ENUM_CONSTANT_DECL) == [atom],
            "ISOLATED_FILE_ENUM_REQUIRED")
    value, = node_children(s, atom, 1, "SINGLE_ENUM_LITERAL_REQUIRED")
    n = decimal(s, value)
    name = s.ast.nodes[atom].spelling
    require([t[0] for t in s.lexical(parent)] == ["enum", "{", name, "=", str(n), "}"]
            and s.ast.nodes[atom].enum_value == n, "ENUM_SPELLING_OR_VALUE_UNPROVED")
    declaration_semicolon(s, parent)
    if unique:
        require(s.refs(atom, {K.DECL_REF_EXPR}) == [s.ast.peel(reference)], "ENUM_HAS_OTHER_USES")
    return atom, parent, value, name, n


def ice_decision(facts, *, allowed, violated):
    status = integer_expression(facts.get("expression", {}))["status"]
    return decision({"KNOWN": True, "NOT_ICE": False}.get(status), allowed, violated)


def record_use(s, site, record_type):
    """Move a simple named file record definition below the consuming declaration."""
    ast = s.ast
    cursor = record_type.get_canonical().get_declaration()
    tag = ast.index.get(cursor.canonical) if cursor else None
    require(tag is not None and ast.parents[tag] == 0 and ast.nodes[tag].kind == K.STRUCT_DECL
            and ast.nodes[tag].is_definition(), "MAIN_FILE_COMPLETE_RECORD_REQUIRED")
    top = site
    while ast.parents[top] not in {0, None}:
        top = ast.parents[top]
    require(ast.parents[top] == 0 and ast.nodes[top].kind in {K.VAR_DECL, K.FUNCTION_DECL},
            "UNSUPPORTED_RECORD_CONSUMER_SCOPE")
    start, _ = s.span(tag)
    end = declaration_semicolon(s, tag)
    use_start, use_end = s.span(top)
    if ast.nodes[top].kind == K.VAR_DECL:
        use_end = declaration_semicolon(s, top)
    require(not s.data[end:use_start].strip() and end <= use_start,
            "INTERVENING_RECORD_USAGE_UNPROVED")
    require(not any(i != tag and n.kind == K.STRUCT_DECL and n.canonical == cursor.canonical
                    for i, n in enumerate(ast.nodes)), "OTHER_RECORD_DECLARATION_UNPROVED")
    name = ast.nodes[tag].spelling
    require(bool(name), "NAMED_STRUCT_REQUIRED")
    following = s.data[use_end:use_end + 1]
    require(following in {b"\n", b" ", b"\t"}, "RECORD_COMPLETION_INSERTION_UNPROVED")
    return (s.change(start, end, f"struct {name};"),
            s.change(use_end, use_end + 1, "\n" + s.data[start:end].decode("ascii") + following.decode())), tag
