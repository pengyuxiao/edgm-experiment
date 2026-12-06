"""Read-only array facts from the main-file C AST, with explicit limits."""
from collections import defaultdict
from pathlib import Path

from clang import cindex as c

from .ast_extract import main_file_nodes, parse_translation_unit
from .semantic_profile import ARRAYS, ASSIGNS, INTS, CursorIndex
from .source_edit import digest

K, T = c.CursorKind, c.TypeKind
DECLS = {K.VAR_DECL, K.PARM_DECL, K.FIELD_DECL, K.TYPEDEF_DECL, K.FUNCTION_DECL}
REFS = {K.DECL_REF_EXPR, K.MEMBER_REF_EXPR, K.TYPE_REF}
WRAPPERS = {K.PAREN_EXPR, K.UNEXPOSED_EXPR}


def type_fact(typ):
    """Ordered canonical derived-type levels, preserving pointer/array order."""
    canonical = typ.get_canonical()
    levels = []
    inherited = {key: False for key in ('const', 'volatile', 'restrict')}
    current = canonical
    while True:
        level = dict(kind=current.kind.name, spelling=current.spelling,
                     const=current.is_const_qualified(), volatile=current.is_volatile_qualified(),
                     restrict=current.is_restrict_qualified())
        for key, qualified in inherited.items():
            level[key] |= qualified
        levels.append(level)
        if current.kind in ARRAYS:
            # libclang can expose element qualifiers on the array level.
            # In C11 they qualify its element, including through array typedefs.
            inherited = {key: level[key] for key in inherited}
            level.update(bound=current.get_array_size() if current.kind == T.CONSTANTARRAY else None,
                         next='ARRAY_ELEMENT_TYPE')
            current = current.get_array_element_type().get_canonical()
        elif current.kind == T.POINTER:
            inherited = dict.fromkeys(inherited, False)
            level['next'] = 'POINTER_POINTEE_TYPE'
            current = current.get_pointee().get_canonical()
        else:
            level['declaration_usr'] = current.get_declaration().get_usr() or None
            break
    outer_rank = 0
    for level in levels:
        if level.get('next') != 'ARRAY_ELEMENT_TYPE':
            break
        outer_rank += 1
    return dict(written=typ.spelling, canonical=canonical.spelling, levels=levels, rank=outer_rank,
                array_related=any(l.get('next') == 'ARRAY_ELEMENT_TYPE' for l in levels))


def operator(node, family):
    """Read opcode from libclang 18, including operators expanded from macros."""
    lib = c.conf.lib
    getter = getattr(lib, f'clang_getCursor{family}OperatorKind')
    getter.argtypes, getter.restype = [c.Cursor], c.c_uint
    spelling = getattr(lib, f'clang_get{family}OperatorKindSpelling')
    spelling.argtypes, spelling.restype = [c.c_uint], c._CXString
    spelling.errcheck = c._CXString.from_result
    return spelling(getter(node))


class ArrayAnalysis:
    def __init__(self, path, runtime):
        self.path = Path(path).resolve()
        self.data = self.path.read_bytes()
        self.tu = parse_translation_unit(self.path, runtime, detailed_processing=True)
        self.diagnostics = [dict(severity=d.severity, text=str(d)) for d in self.tu.diagnostics]
        pairs = list(main_file_nodes(self.tu, self.path))
        self.nodes = [node for node, _ in pairs]
        self.index = CursorIndex(self.nodes)
        self.parents = [self.index.get(parent) for _, parent in pairs]
        self.children = defaultdict(list)
        self.peers = defaultdict(list)
        self.macros = []
        for i, node in enumerate(self.nodes):
            self.children[self.parents[i]].append(i)
            if node.kind in DECLS and node.get_usr():
                self.peers[node.get_usr()].append(i)
            if node.kind == K.MACRO_INSTANTIATION:
                self.macros.append(self.extent(i))

    def extent(self, i):
        node = self.nodes[i]
        return [node.extent.start.offset, node.extent.end.offset]

    def location(self, i):
        node = self.nodes[i]
        start, end = self.extent(i)
        return dict(range=[start, end], offset=node.location.offset, line=node.location.line,
                    column=node.location.column, kind=node.kind.name,
                    macro=any((start < b and a < end) or a <= node.location.offset < b
                              for a, b in self.macros))

    def peel(self, i):
        while self.nodes[i].kind in WRAPPERS and len(self.children[i]) == 1:
            i = self.children[i][0]
        return i

    def above(self, i):
        parent = self.parents[i]
        while parent is not None and self.nodes[parent].kind in WRAPPERS:
            i, parent = parent, self.parents[parent]
        return i, parent

    def binding(self, target):
        if target is None:
            return None
        canonical = target.canonical
        location = canonical.location
        return dict(usr=canonical.get_usr() or None, node=self.index.get(target),
                    canonical_node=self.index.get(canonical), kind=target.kind.name,
                    file=location.file.name if location.file else None, offset=location.offset)

    def base_operands(self, i):
        children = self.children[i]
        if len(children) == 2:
            for base, index in (children, children[::-1]):
                if (self.nodes[base].type.get_canonical().kind in ARRAYS | {T.POINTER}
                        and self.nodes[index].type.get_canonical().kind in INTS):
                    return base, index
        return None, None

    def origin(self, i):
        i = self.peel(i)
        while self.nodes[i].kind == K.ARRAY_SUBSCRIPT_EXPR:
            base, _ = self.base_operands(i)
            if base is None:
                return None
            i = self.peel(base)
        return i

    def access(self, i):
        expr, parent = self.above(i)
        while parent is not None and self.nodes[parent].kind == K.MEMBER_REF_EXPR:
            expr, parent = self.above(parent)
        if parent is None:
            return 'UNKNOWN'
        node = self.nodes[parent]
        if node.kind == K.ARRAY_SUBSCRIPT_EXPR:
            return 'base' if self.base_operands(parent)[0] == expr else 'read'
        if node.kind == K.CXX_UNARY_EXPR:
            tokens = list(node.get_tokens())
            return 'sizeof' if tokens and tokens[0].spelling == 'sizeof' else 'unevaluated_or_unknown'
        if node.kind == K.UNARY_OPERATOR:
            op = operator(node, 'Unary')
            if op == '&':
                return 'address'
            if op in {'++', '--'}:
                return 'read_write'
        if node.kind in {K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR}:
            op = operator(node, 'Binary')
            if self.children[parent][0] == expr and op in ASSIGNS:
                return 'write' if op == '=' else 'read_write'
        # A sizeof operand may contain nested expressions. Report syntactic access
        # separately from whether an expression is evaluated.
        if i != expr and self.nodes[expr].kind == K.UNEXPOSED_EXPR:
            return 'read'
        return 'UNKNOWN'

    def pointer_destination(self, i):
        expr, parent = self.above(i)
        if parent is None:
            return None, None
        context = self.nodes[parent]
        if context.kind == K.VAR_DECL and context.type.get_canonical().kind == T.POINTER:
            # A VarDecl also owns type and bound expressions. The initializer
            # is the final expression of a pointer declaration.
            if self.children[parent][-1] == expr:
                return 'POINTER_INITIALIZATION', parent
        if context.kind == K.BINARY_OPERATOR and len(self.children[parent]) == 2:
            lhs, rhs = self.children[parent]
            if (rhs == expr and operator(context, 'Binary') == '='
                    and self.nodes[lhs].type.get_canonical().kind == T.POINTER):
                return 'POINTER_ASSIGNMENT', lhs
        return None, None

    def parameter_declarator(self, i):
        node = self.nodes[i]
        if self.location(i)['macro']:
            return dict(status='UNKNOWN_MACRO')
        tokens = list(node.get_tokens())
        name = next((j for j, token in enumerate(tokens) if token.location.offset == node.location.offset), None)
        if name is None or name + 1 >= len(tokens) or tokens[name + 1].spelling != '[':
            return dict(status='UNKNOWN_NO_DIRECT_OUTER_BRACKETS')
        depth = 0
        outer = []
        for token in tokens[name + 1:]:
            outer.append(token.spelling)
            depth += (token.spelling == '[') - (token.spelling == ']')
            if not depth:
                return dict(status='WRITTEN', tokens=outer,
                            static_minimum='static' in outer,
                            pointer_qualifiers=[q for q in ('const', 'volatile', 'restrict') if q in outer])
        return dict(status='UNKNOWN_BRACKET_EXTENT')

    def call_target(self, i, callee):
        node = self.nodes[i]
        target = node.referenced
        bare = self.nodes[self.peel(callee)]
        if target and target.kind == K.FUNCTION_DECL and bare.kind == K.DECL_REF_EXPR:
            return 'direct', target
        while bare.kind == K.UNARY_OPERATOR and operator(bare, 'Unary') in {'&', '*'}:
            children = self.children[self.index[bare]]
            if len(children) != 1:
                break
            bare = self.nodes[self.peel(children[0])]
        target = bare.referenced
        if bare.kind == K.DECL_REF_EXPR and target and target.kind == K.FUNCTION_DECL:
            return 'resolved_function_designator', target
        return 'UNKNOWN_INDIRECT_TARGET', None

    def run(self):
        report = dict(schema='native-array-analysis-v1', source=str(self.path), sha256=digest(self.data),
                      diagnostics=self.diagnostics, declarations={}, sites={}, edges=[], limitations=[])
        if any(d['severity'] >= c.Diagnostic.Error for d in self.diagnostics):
            return dict(report, status='AST_ERROR')

        def edge(relation, source, target=None, **facts):
            report['edges'].append(dict(kind=relation, source=source, target=target, **facts))
            for i in (source, target):
                if i is not None:
                    report['sites'].setdefault(i, self.location(i))

        def limit(i, reason):
            report['limitations'].append(dict(node=i, reason=reason))
            report['sites'].setdefault(i, self.location(i))

        facts = {}
        for i, node in enumerate(self.nodes):
            if node.kind not in DECLS:
                continue
            typ = node.underlying_typedef_type if node.kind == K.TYPEDEF_DECL else node.type
            fact = facts[i] = type_fact(typ)
            if not fact['array_related'] and node.kind != K.FUNCTION_DECL:
                continue
            scope = self.parents[i]
            owner = self.index.get(node.semantic_parent)
            report['declarations'][i] = dict(name=node.spelling, identity=self.binding(node),
                lexical_parent=scope, semantic_parent=owner, linkage=node.linkage.name, type=fact)
            edge('DECLARES_TYPE', i, type=fact)
            if scope is not None:
                report['sites'].setdefault(scope, self.location(scope))
            if node.kind == K.FUNCTION_DECL:
                continue
            if node.linkage == c.LinkageKind.EXTERNAL:
                limit(i, 'EXTERNAL_TRANSLATION_UNITS')
            if node.kind == K.PARM_DECL:
                limit(i, 'PARAMETER_RUNTIME_REFERENT_UNKNOWN')
            if node.kind == K.FIELD_DECL:
                limit(i, 'FIELD_INSTANCE_PROVENANCE_UNKNOWN')
            if self.location(i)['macro']:
                limit(i, 'MACRO_DECLARATION')
            if any(l.get('next') == 'ARRAY_ELEMENT_TYPE' and l['bound'] is None for l in fact['levels']):
                limit(i, 'NONCONSTANT_OR_UNKNOWN_BOUND')
            if fact['rank'] == 0 and fact['array_related']:
                limit(i, 'POINTER_VALUE_PROVENANCE_UNKNOWN')
            peers = self.peers[node.get_usr()] if node.get_usr() else []
            if len(peers) > 1 and i != peers[0]:
                edge('REDECLARATION_OF', i, peers[0], evidence='shared canonical USR')

        for i, node in enumerate(self.nodes):
            kind = node.kind
            if kind == K.FUNCTION_DECL:
                if node.type.get_canonical().kind != T.FUNCTIONPROTO:
                    continue
                signature = list(node.type.get_canonical().argument_types())
                for position, param in enumerate(node.get_arguments()):
                    p = self.index.get(param)
                    if p is None or not facts[p]['array_related']:
                        continue
                    edge('FUNCTION_PARAMETER', i, p, position=position)
                    if facts[p]['rank']:
                        after = type_fact(signature[position]) if position < len(signature) else None
                        edge('PARAMETER_TYPE_ADJUSTMENT', p, i, written=facts[p], adjusted=after,
                             declarator=self.parameter_declarator(p),
                             evidence='ParmDecl and canonical FunctionProto argument type',
                             rule='6.7.6.3p7,p15')
            elif kind in REFS and node.referenced:
                binding = self.binding(node.referenced)
                target = binding['node']
                typ = (node.referenced.underlying_typedef_type if node.referenced.kind == K.TYPEDEF_DECL
                       else node.referenced.type)
                if type_fact(typ)['array_related']:
                    edge('TYPEDEF_REFERS_TO' if kind == K.TYPE_REF else 'REFERENCES_DECLARATION',
                         i, target, binding=binding, parent=self.parents[i])
                    if target is None:
                        limit(i, 'DECLARATION_OUTSIDE_MAIN_FILE')
                    if self.location(i)['macro']:
                        limit(i, 'MACRO_REFERENCE')
            elif kind == K.ARRAY_SUBSCRIPT_EXPR:
                base, index = self.base_operands(i)
                if base is None:
                    limit(i, 'SUBSCRIPT_OPERANDS_UNKNOWN')
                    continue
                origin = self.origin(base)
                depth, current = 1, self.peel(base)
                while self.nodes[current].kind == K.ARRAY_SUBSCRIPT_EXPR:
                    inner_base, _ = self.base_operands(current)
                    if inner_base is None:
                        break
                    depth += 1
                    current = self.peel(inner_base)
                result = type_fact(node.type)
                edge('SUBSCRIPT_BASE', i, base, before=type_fact(self.nodes[self.peel(base)].type),
                     converted=type_fact(self.nodes[base].type),
                     binding=self.binding(self.nodes[origin].referenced) if origin is not None else None)
                edge('SUBSCRIPT_INDEX', i, index, type=type_fact(self.nodes[index].type))
                edge('SUBSCRIPT_RESULT_TYPE', i, type=result, depth=depth, access=self.access(i))
            elif kind == K.UNEXPOSED_EXPR and len(self.children[i]) == 1:
                before = self.children[i][0]
                after_type = node.type.get_canonical()
                before_type = self.nodes[before].type.get_canonical()
                if after_type.kind == T.POINTER and before_type.kind in ARRAYS:
                    if after_type.get_pointee().get_canonical() != before_type.get_array_element_type().get_canonical():
                        continue
                    expr, parent = self.above(i)
                    edge('ARRAY_TO_POINTER_CONVERSION', self.peel(before), i, before=type_fact(before_type),
                         after=type_fact(after_type), rule='6.3.2.1p3',
                         consumer=self.nodes[parent].kind.name if parent is not None else None)
                    relation, destination = self.pointer_destination(i)
                    if relation:
                        edge(relation, i, destination,
                             binding=self.binding(self.nodes[self.peel(before)].referenced))
            elif kind in {K.UNARY_OPERATOR, K.CXX_UNARY_EXPR} and len(self.children[i]) == 1:
                operand = self.children[i][0]
                bare = self.peel(operand)
                origin = self.origin(bare)
                bare_node = self.nodes[bare]
                typedef = bare_node.referenced if bare_node.kind == K.TYPE_REF else None
                typ = typedef.underlying_typedef_type if typedef and typedef.kind == K.TYPEDEF_DECL else bare_node.type
                if not (type_fact(typ)['array_related'] or bare_node.kind == K.ARRAY_SUBSCRIPT_EXPR):
                    continue
                if kind == K.UNARY_OPERATOR and operator(node, 'Unary') == '&':
                    relation = 'ADDRESS_OF'
                elif kind == K.CXX_UNARY_EXPR:
                    first = next(iter(node.get_tokens()), None)
                    if not first or first.spelling not in {'sizeof', '_Alignof'}:
                        if self.location(i)['macro']:
                            limit(i, 'MACRO_UNARY_CONTEXT_UNKNOWN')
                        continue
                    relation = 'SIZEOF_OPERAND' if first.spelling == 'sizeof' else 'ALIGNOF_OPERAND'
                else:
                    continue
                binding = self.binding(self.nodes[origin].referenced) if origin is not None else None
                edge(relation, i, operand, type=type_fact(typ), binding=binding)
                if relation == 'ADDRESS_OF':
                    flow, destination = self.pointer_destination(i)
                    if flow:
                        edge(flow, i, destination, binding=binding)
            elif kind == K.CALL_EXPR and self.children[i]:
                resolution, target = self.call_target(i, self.children[i][0])
                formals = list(target.get_arguments()) if target else []
                for position, actual in enumerate(node.get_arguments()):
                    a = self.index.get(actual)
                    if a is None:
                        continue
                    original = self.peel(a)
                    before = type_fact(self.nodes[original].type)
                    after = type_fact(actual.type)
                    formal = formals[position] if position < len(formals) else None
                    p = self.index.get(formal)
                    written = type_fact(formal.type) if formal else None
                    if not (before['array_related'] or after['array_related']
                            or (written and written['array_related'])):
                        continue
                    signature = target.type if target else self.nodes[self.children[i][0]].type
                    signature = signature.get_canonical()
                    if signature.kind == T.POINTER:
                        signature = signature.get_pointee().get_canonical()
                    types = list(signature.argument_types()) if signature.kind == T.FUNCTIONPROTO else []
                    edge('ARGUMENT_TO_PARAMETER', a, p, call=i, resolution=resolution, position=position,
                         callee=self.binding(target), parameter=self.binding(formal), written=written,
                         adjusted=type_fact(types[position]) if position < len(types) else None,
                         parameter_type_evidence='resolved_declaration' if target else 'callee_prototype_only',
                         before=before, after=after, binding=self.binding(self.nodes[original].referenced))
                    report['sites'].setdefault(i, self.location(i))
                    if not formal:
                        limit(a, resolution if not target else 'NO_PROTOTYPED_PARAMETER')
        return dict(report, status='OK')


def analyze_file(path, runtime):
    """Return a per-translation-unit graph. Node IDs are local to this graph."""
    return ArrayAnalysis(path, runtime).run()
