"""Static migration of the legacy MR05 A decision to public C11 facts.

No rendering, candidate enumeration, Oracle generation, or compiler execution.
"""
from collections import defaultdict

from .c11_type_queries import (Decision, INTEGER_KINDS, array_bounds, array_conversion,
    assignment_conversion, base_type, compatibility, qualifiers, structural_equality,
    subscript_type)
from .native_array_analysis import ArrayQueries


MR05_CLAUSE = '6.5.2.1p1'
ARGUMENT_CLAUSES = ('6.7.6.3p7', '6.7.6.3p15', '6.7.6.2p6', '6.5.2.2p2', '6.5.16.1p1')


class MR05StaticAnalysis:
    """Use one fresh public AST snapshot to analyze a specified declaration."""

    def __init__(self, path, runtime):
        self.queries = ArrayQueries(path, runtime)

    def mode_a(self, declaration_id, *, axis=None):
        """Evaluate a merge of adjacent fixed dimensions, innermost by default."""
        graph = self.queries.graph
        declaration = self.queries.declaration(declaration_id)
        result = dict(rule=MR05_CLAUSE, declaration=declaration, paths=[],
                      scope=graph['use_analysis'])
        if graph['status'] != 'OK' or declaration is None:
            return dict(result, status='UNKNOWN', reason='AST_OR_DECLARATION_UNAVAILABLE')
        identity = declaration['identity']
        if (identity['kind'] != 'VAR_DECL' or declaration['linkage'] not in {'INTERNAL', 'NO_LINKAGE'}
                or declaration['storage_class'] == 'REGISTER'):
            return dict(result, status='NOT_APPLICABLE', reason='UNSUPPORTED_OBJECT_STORAGE_OR_LINKAGE')
        if identity['canonical_node'] != declaration_id:
            return dict(result, status='NOT_APPLICABLE', reason='REDECLARED_OBJECT')
        direct = self.queries.direct_uses(declaration_id)['relations']
        result['typedef_references'] = direct.get('TYPEDEF_REFERS_TO', [])
        if direct.get('REDECLARATION_OF'):
            return dict(result, status='NOT_APPLICABLE', reason='REDECLARED_OBJECT')
        before = declaration['type']
        bounds = array_bounds(before)
        if any(b['kind'] != 'CONSTANTARRAY' or b['value'] is None for b in bounds):
            return dict(result, status='UNKNOWN', reason='NONCONSTANT_OR_INCOMPLETE_ARRAY_BOUND')
        if (not 2 <= len(bounds) <= 5 or any(b['value'] <= 0 for b in bounds)
                or len(before['levels']) != len(bounds) + 1
                or base_type(before)['kind'] not in INTEGER_KINDS - {'ENUM'}
                or 'volatile' in qualifiers(base_type(before))):
            return dict(result, status='NOT_APPLICABLE', reason='LEGACY_ARRAY_SHAPE_RESTRICTION')
        axis = len(bounds)-2 if axis is None else axis
        if not 0 <= axis < len(bounds)-1:
            return dict(result, status='NOT_APPLICABLE', reason='MERGE_AXIS_OUT_OF_RANGE')
        derived = [dict(level, spelling=None, reported_qualifiers=None)
                   for level in before['levels']]
        derived[axis]['bound'] *= derived.pop(axis+1)['bound']
        after = dict(before, written=None, canonical=None, rank=before['rank']-1,
                     levels=derived)
        result.update(before=before, hypothetical=after, axis=axis)

        refs = direct.get('REFERENCES_DECLARATION', [])
        if not refs:
            return dict(result, status='NOT_APPLICABLE', reason='NO_DIRECT_USE')
        if graph['sites'][declaration_id]['macro'] or any(ref['site']['macro'] for ref in refs):
            return dict(result, status='UNKNOWN', reason='MACRO_USE_OR_DECLARATION')
        by_operand = defaultdict(list)
        for entry in direct.get('SUBSCRIPT_BASE', []):
            by_operand[entry['edge']['operand_root']].append(entry)

        for ref in refs:
            path, reason = self._path(ref['edge']['source'], before, after, by_operand, len(bounds))
            if reason:
                return dict(result, status='UNKNOWN', reason=reason)
            result['paths'].append(path)
        # When a changed use is itself inside another subscript's index,
        # independent use-path deductions cannot assume that index is unchanged.
        spans = [path[-1]['site']['range'] for path in result['paths']]
        if any(a <= c and d <= b for i, (a, b) in enumerate(spans)
               for j, (c, d) in enumerate(spans) if i != j):
            return dict(result, status='UNKNOWN', reason='OVERLAPPING_SUBSCRIPT_PATHS')
        return dict(result, status='PROVED_LOCAL', reason='FINAL_SUBSCRIPT_HAS_NO_POINTER_OPERAND')

    def _path(self, node_id, before, after, by_operand, rank):
        path = []
        for depth in range(rank):
            edges = by_operand[node_id]
            if len(edges) != 1:
                return path, 'PARTIAL_OR_INDIRECT_USE'
            entry, = edges
            edge, site = entry['edge'], entry['site']
            if site['macro']:
                return path, 'MACRO_SUBSCRIPT'
            node_id = edge['source']
            operands = self.queries.subscript_operands(node_id)
            if operands is None:
                return path, 'MISSING_OPERAND_FACTS'
            position = edge['operand']
            if structural_equality(before, operands[position]).status != 'EQUAL':
                return path, 'UNPROVED_ORIGINAL_OPERAND_CHAIN'
            reproduced = subscript_type(*operands)
            if reproduced['status'] != 'VALID':
                return path, 'UNPROVED_ORIGINAL_SUBSCRIPT'
            proposed = list(operands)
            proposed[position] = after
            inferred = subscript_type(*proposed)
            expected = 'INVALID' if depth == rank-1 else 'VALID'
            if inferred['status'] != expected:
                return path, 'UNPROVED_HYPOTHETICAL_SUBSCRIPT_CHAIN'
            path.append(dict(site=site, node_id=node_id, original=reproduced, hypothetical=inferred,
                             context=edge['consumer_context']))
            before, after = reproduced['result'], inferred['result']
        if by_operand[node_id] or path[-1]['context'] in {'UNARY_OPERATOR:&', 'UNARY_OPERATOR:*'}:
            return path, 'EXTENDED_OR_ADDRESS_USE'
        return path, None

    def call_argument(self, argument_id):
        """Evaluate the recorded direct, prototyped call separately from MR05."""
        rows = [e for e in self.queries.graph['edges']
                if e['kind'] == 'ARGUMENT_TO_PARAMETER' and e['source'] == argument_id]
        if len(rows) != 1 or rows[0]['resolution'] != 'direct' or rows[0]['parameter'] is None:
            return dict(rule=ARGUMENT_CLAUSES, compatibility=Decision('UNKNOWN', 'NO_DIRECT_PARAMETER'),
                        assignment=Decision('UNKNOWN', 'NO_DIRECT_PARAMETER'))
        edge, = rows
        return argument_relation(edge['before'], edge['adjusted'])


def argument_relation(actual, signature_parameter):
    """Call-side decay, then compatibility and assignment to adjusted parameter."""
    converted = array_conversion(actual)['after']
    return dict(rule=ARGUMENT_CLAUSES, source=actual, converted=converted, parameter=signature_parameter,
                compatibility=compatibility(converted, signature_parameter),
                assignment=assignment_conversion(signature_parameter, actual))
