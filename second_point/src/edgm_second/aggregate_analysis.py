"""C11 aggregate declaration and expression facts for a single translation unit."""
from collections import defaultdict

from clang import cindex as c

from .c11_type_queries import (
    ARITHMETIC_KINDS, ARRAY_KINDS, FUNCTION_KINDS, array_element, kind, pointee, qualifiers,
)
from .native_array_analysis import ArrayQueries, operator
from .semantic_profile import ASSIGNS

K = c.CursorKind
RECORDS = {K.STRUCT_DECL, K.UNION_DECL}
RULE = '6.3.2.1p1'


def record_key(identity):
    return tuple(identity[k] for k in ('kind', 'file', 'offset', 'usr'))


def modifiability(fact, *, lvalue, record_fields, complete=None):
    """Evaluate §6.3.2.1p1 over type facts and a field resolver.

    The resolver returns ordered fields (identity and type) or None. The
    optional completeness fact applies to the operand type at its use site.
    """
    def result(status, reason, path=()):
        return dict(status=status, reason=reason, rule=RULE, path=list(path))

    def walk(typ, path, active):
        tag = kind(typ)
        if tag in ARRAY_KINDS:
            return walk(array_element(typ), path, active)
        if tag not in ARITHMETIC_KINDS | {'RECORD', 'POINTER', 'COMPLEX', 'ATOMIC'}:
            return result('UNKNOWN', 'UNSUPPORTED_OBJECT_TYPE', path)
        if 'const' in qualifiers(typ['levels'][0]):
            return result('NOT_MODIFIABLE', 'CONST_MEMBER' if path else 'CONST_OBJECT', path)
        if tag != 'RECORD':
            return result('MODIFIABLE', 'NO_CONST_SUBOBJECT')
        identity = typ['levels'][0].get('declaration_identity')
        if not identity:
            return result('UNKNOWN', 'RECORD_IDENTITY_MISSING', path)
        key = record_key(identity)
        if key in active:
            return result('UNKNOWN', 'CYCLIC_VALUE_CONTAINMENT', path)
        fields = record_fields(identity)
        if fields is None:
            return result('UNKNOWN', 'RECORD_FIELDS_UNAVAILABLE', path)
        unresolved = None
        for field in fields:
            verdict = walk(field['type'], (*path, field['identity']), active | {key})
            if verdict['status'] == 'NOT_MODIFIABLE':
                return verdict
            if verdict['status'] == 'UNKNOWN' and unresolved is None:
                unresolved = verdict
        return unresolved or result('MODIFIABLE', 'NO_CONST_SUBOBJECT')

    if lvalue is False:
        return result('NOT_MODIFIABLE', 'NOT_LVALUE')
    if kind(fact) in ARRAY_KINDS:
        return result('NOT_MODIFIABLE', 'ARRAY_TYPE')
    if kind(fact) in FUNCTION_KINDS | {'VOID'}:
        return result('NOT_MODIFIABLE', 'NOT_OBJECT_TYPE')
    if complete is False:
        return result('NOT_MODIFIABLE', 'INCOMPLETE_TYPE')
    verdict = walk(fact, (), set())
    if verdict['status'] == 'MODIFIABLE' and lvalue is None:
        return result('UNKNOWN', 'LVALUE_CATEGORY_UNPROVED')
    if verdict['status'] == 'MODIFIABLE' and kind(fact) in {'RECORD', 'ENUM'} and complete is not True:
        return result('UNKNOWN', 'COMPLETENESS_UNPROVED')
    return verdict


class AggregateQueries:
    """Main-file syntax queries over the existing public AST graph."""

    def __init__(self, path, runtime):
        self.queries = ArrayQueries(path, runtime)
        self.ast = self.queries.analysis
        self.records = {}
        self.definitions = {}
        self.references = defaultdict(list)
        for i, node in enumerate(self.ast.nodes):
            if node.kind in RECORDS:
                identity = self.ast.binding(node)
                key = record_key(identity)
                self.records.setdefault(key, []).append(identity)
                if node.is_definition():
                    self.definitions[key] = node
        for edge in self.queries.graph['edges']:
            if (edge['kind'] == 'REFERENCES_DECLARATION'
                    and self.ast.nodes[edge['source']].kind == K.MEMBER_REF_EXPR
                    and edge['binding']['kind'] == 'FIELD_DECL'):
                self.references[record_key(edge['binding'])].append(edge['source'])

    def fields(self, identity):
        """Ordered fields of a main-file definition, independent of pointer targets."""
        definition = self.definitions.get(record_key(identity))
        if definition is None:
            return None
        return [dict(identity=self.ast.binding(field), owner=self.ast.binding(field.semantic_parent),
                     name=field.spelling, type=self.ast.fact(field.type),
                     bitfield=field.get_bitfield_width() if field.is_bitfield() else None)
                for field in definition.type.get_fields()]

    def member(self, node_id):
        """Resolve the written dot/arrow chain from outer object to terminal member."""
        ast = self.ast
        path = []
        cursor_id = node_id
        while True:
            node = ast.nodes[cursor_id]
            if node.kind == K.ARRAY_SUBSCRIPT_EXPR:
                base, _ = ast.base_operands(cursor_id)
                if base is None:
                    return dict(status='UNKNOWN', reason='SUBSCRIPT_BASE_UNPROVED',
                                path=list(reversed(path)))
                cursor_id = ast.peel(base)
                continue
            if node.kind != K.MEMBER_REF_EXPR:
                break
            target = node.referenced
            children = ast.children[cursor_id]
            if target is None or target.kind != K.FIELD_DECL or len(children) != 1:
                return dict(status='UNKNOWN', reason='MEMBER_BINDING_OR_BASE_UNPROVED',
                            path=list(reversed(path)))
            base = ast.peel(children[0])
            base_type = ast.fact(ast.nodes[children[0]].type)
            path.append(dict(field=ast.binding(target), owner=ast.binding(target.semantic_parent),
                             site=ast.location(cursor_id), written=ast.fact(target.type),
                             expression=ast.fact(node.type),
                             access='arrow' if pointee(base_type) else 'dot'))
            cursor_id = base
        return dict(status='KNOWN' if path else 'UNKNOWN',
                    reason='MEMBER_PATH' if path else 'NOT_MEMBER_EXPRESSION',
                    path=list(reversed(path)), base=ast.location(cursor_id))

    def lvalue(self, i):
        ast = self.ast
        node = ast.nodes[i]
        if node.kind == K.DECL_REF_EXPR:
            target = node.referenced
            return (target.kind in {K.VAR_DECL, K.PARM_DECL} if target is not None else None)
        if node.kind in {K.ARRAY_SUBSCRIPT_EXPR, K.COMPOUND_LITERAL_EXPR, K.STRING_LITERAL}:
            return True
        if node.kind == K.MEMBER_REF_EXPR:
            info = self.member(i)
            if info['status'] != 'KNOWN':
                return None
            return (True if info['path'][-1]['access'] == 'arrow'
                    else self.lvalue(ast.peel(ast.children[i][0])))
        if node.kind == K.UNARY_OPERATOR:
            return operator(node, 'Unary') == '*' and node.type.get_canonical().kind.name not in FUNCTION_KINDS
        if node.kind in {K.CALL_EXPR, K.CSTYLE_CAST_EXPR, K.BINARY_OPERATOR, K.CONDITIONAL_OPERATOR,
                         K.INTEGER_LITERAL, K.FLOATING_LITERAL, K.CHARACTER_LITERAL,
                         K.COMPOUND_ASSIGNMENT_OPERATOR}:
            return False
        return None

    def expression(self, node_id):
        """Check a written expression at its site, retaining type and value category."""
        if self.queries.graph['status'] != 'OK':
            return dict(status='UNKNOWN', reason='AST_ERROR', rule=RULE, path=[])
        ast = self.ast
        i = ast.peel(node_id)
        cursor = ast.nodes[i]
        typ = cursor.type
        fact = ast.fact(typ)
        site = ast.location(i)
        complete = True if typ.get_size() >= 0 else None
        if kind(fact) in {'RECORD', 'ENUM'}:
            definition = typ.get_canonical().get_declaration().get_definition()
            if definition is None:
                complete = False
            elif definition.location.file and definition.location.file.name == str(ast.path):
                complete = definition.extent.end.offset <= site['offset'] if not site['macro'] else None
        lvalue = self.lvalue(i)
        return dict(modifiability(fact, lvalue=lvalue, record_fields=self.fields, complete=complete),
                    type=fact, lvalue=lvalue, complete=complete, site=site)

    def member_role(self, node_id):
        """Immediate syntactic role, without dereference/alias or evaluation claims."""
        ast = self.ast
        child, parent = ast.above(node_id)
        if parent is None:
            return 'UNKNOWN'
        node = ast.nodes[parent]
        if node.kind in {K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR}:
            op = operator(node, 'Binary')
            if op in ASSIGNS and ast.children[parent][0] == child:
                return 'WRITE' if op == '=' else 'READ_WRITE'
            return 'READ'
        if node.kind == K.MEMBER_REF_EXPR:
            return 'READ' if kind(ast.fact(ast.nodes[node_id].type)) == 'POINTER' else 'MEMBER_BASE'
        if node.kind == K.ARRAY_SUBSCRIPT_EXPR:
            base, index = ast.base_operands(parent)
            if index == child:
                return 'READ'
            if base == child:
                return ('ARRAY_BASE' if ast.nodes[node_id].type.get_canonical().kind.name in ARRAY_KINDS
                        else 'READ')
            return 'UNKNOWN'
        if node.kind == K.UNARY_OPERATOR:
            op = operator(node, 'Unary')
            if op == '&':
                return 'ADDRESS'
            return 'READ_WRITE' if '++' in op or '--' in op else 'READ'
        if node.kind == K.CXX_UNARY_EXPR:
            return 'QUERY_OPERAND'
        if node.kind in {K.RETURN_STMT, K.CALL_EXPR, K.CONDITIONAL_OPERATOR, K.CSTYLE_CAST_EXPR,
                         K.VAR_DECL, K.INIT_LIST_EXPR, K.IF_STMT, K.SWITCH_STMT}:
            return 'READ'
        return 'UNKNOWN'
