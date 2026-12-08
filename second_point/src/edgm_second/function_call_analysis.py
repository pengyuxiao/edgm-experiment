"""Read-only C11 fixed-argument analysis for direct function calls."""
from collections import defaultdict

from clang import cindex

from .c11_type_queries import ARRAY_KINDS, Decision, assignment_conversion, compatibility, kind, parameter_types
from .native_array_analysis import ArrayQueries


def fixed_argument_conversion(formal, actual):
    """§6.5.2.2p2,p7 and §6.5.16.1p1, without using the observed converted type."""
    destination = parameter_types(formal)['signature']
    if kind(destination) == kind(actual) == 'RECORD':
        # Value conversion removes outer qualifiers and preserves tag identity.
        source = parameter_types(actual)['signature']
        match = compatibility(destination, source)
        return Decision({'COMPATIBLE': 'ALLOWED', 'INCOMPATIBLE': 'DISALLOWED',
                         'UNKNOWN': 'UNKNOWN'}[match.status], match.reason)
    return assignment_conversion(destination, actual)


def typedef_references(typ, analysis):
    """Retain typedef identities on the available written derived-type path."""
    aliases = []
    while typ.kind != cindex.TypeKind.INVALID:
        if typ.kind == cindex.TypeKind.ELABORATED:
            typ = typ.get_named_type()
        elif typ.kind == cindex.TypeKind.TYPEDEF:
            declaration = typ.get_declaration()
            identity = analysis.binding(declaration)
            if identity in aliases:
                break
            aliases.append(identity)
            typ = declaration.underlying_typedef_type
        elif typ.kind == cindex.TypeKind.POINTER:
            typ = typ.get_pointee()
        elif typ.kind.name in ARRAY_KINDS:
            typ = typ.get_array_element_type()
        else:
            break
    return aliases


class DirectCallQueries:
    """Call IDs and declaration IDs are scoped to one fresh main-file AST graph."""

    def __init__(self, path, runtime):
        self.queries = ArrayQueries(path, runtime)
        self.analysis = self.queries.analysis
        self.arguments = defaultdict(list)
        self.declarations = defaultdict(list)
        for edge in self.queries.graph['edges']:
            if edge['kind'] == 'ARGUMENT_TO_PARAMETER':
                self.arguments[edge['call']].append(edge)
        for i, declaration in self.queries.graph['declarations'].items():
            if declaration['identity']['kind'] == 'FUNCTION_DECL':
                identity = declaration['identity']
                self.declarations[self.identity_key(identity)].append(
                    dict(identity=identity, definition=self.analysis.nodes[i].is_definition()))

    @staticmethod
    def identity_key(identity):
        return tuple(identity[key] for key in ('file', 'offset', 'usr'))

    def call(self, node_id):
        """Return identity, visible prototype, and independent positional decisions."""
        analysis = self.analysis
        unknown = dict(status='UNKNOWN', target=None, declarations=[], prototype=None, arguments=[])
        if self.queries.graph['status'] != 'OK':
            return dict(unknown, reason='AST_ERROR')
        if not (0 <= node_id < len(analysis.nodes)
                and analysis.nodes[node_id].kind == cindex.CursorKind.CALL_EXPR):
            return dict(unknown, reason='NOT_CALL_EXPR')
        children = analysis.children[node_id]
        site = analysis.location(node_id)
        if not children:
            return dict(unknown, site=site, reason='NO_CALLEE_EXPRESSION')
        resolution, target = analysis.call_target(node_id, children[0])
        identity = analysis.binding(target)
        result = dict(unknown, site=site, target=identity, resolution=resolution)
        if resolution != 'direct':
            return dict(result, reason=('NON_DIRECT_FUNCTION_DESIGNATOR' if target is not None
                                        else 'UNKNOWN_INDIRECT_TARGET'))
        callee = analysis.nodes[analysis.peel(children[0])]
        prototype = callee.type.get_canonical()
        result['declarations'] = self.declarations.get(self.identity_key(identity), [])
        definition = target.get_definition()
        result['definition'] = analysis.binding(definition)
        if prototype.kind != cindex.TypeKind.FUNCTIONPROTO:
            return dict(result, reason='NO_PROVEN_PROTOTYPE')
        params = [analysis.fact(t) for t in prototype.argument_types()]
        result['prototype'] = dict(type=analysis.fact(callee.type),
                                   result=analysis.fact(prototype.get_result()),
                                   parameters=params, variadic=prototype.is_function_variadic(),
                                   typedefs=typedef_references(callee.type, analysis))
        formal_cursors = list(target.get_arguments())
        arguments = []
        for edge in sorted(self.arguments[node_id], key=lambda item: item['position']):
            pos, actual = edge['position'], edge['source']
            fixed = pos < len(params)
            if not fixed:
                reason = ('VARIADIC_EXTRA_ARGUMENT' if result['prototype']['variadic']
                          else 'NO_CORRESPONDING_FIXED_PARAMETER')
                decision = Decision('UNKNOWN', reason)
            else:
                decision = fixed_argument_conversion(params[pos], edge['before'])
            parameter = self.queries.parameter(edge['target']) if edge['target'] is not None else None
            bare = analysis.peel(actual)
            arguments.append(dict(position=pos, site=analysis.location(actual),
                                  original_site=analysis.location(bare),
                                  actual_typedefs=typedef_references(analysis.nodes[bare].type, analysis),
                                  parameter_typedefs=typedef_references(formal_cursors[pos].type, analysis)
                                  if pos < len(formal_cursors) else [],
                                  parameter=edge['parameter'], written_parameter=edge['written'],
                                  parameter_types=parameter,
                                  signature=params[pos] if fixed else None,
                                  before=edge['before'], observed_after=edge['after'],
                                  actual_binding=edge['binding'], decision=decision._asdict()))
        return dict(result, status='KNOWN', reason='DIRECT_VISIBLE_PROTOTYPE', arguments=arguments)
