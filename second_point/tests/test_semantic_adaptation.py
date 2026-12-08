"""Independent rule and provenance tests for the stage 9C boundary."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.semantic_adaptation import (
    checked_fixture_edit, declaration_scope, generic_selection, integer_expression, judge,
    scalar_type_name_operand, sizeof_type_name, unsigned_int_width,
)
from edgm_second.source_edit import ByteEdit, digest


def type_fact(kind, *tail):
    return dict(levels=[dict(kind=kind), *(dict(kind=t) for t in tail)])


class SemanticAdaptationTests(unittest.TestCase):
    def test_array_and_pointer_constraints_stay_separate(self):
        self.assertEqual(judge('MR04', dict(operand=type_fact('INT')))['status'], 'DISALLOWED')
        self.assertEqual(judge('MR04', dict(operand=type_fact('POINTER', 'INT')))['status'], 'ALLOWED')
        self.assertEqual(judge('MR05', dict(operands=[type_fact('INT'), type_fact('INT')]))['status'],
                         'DISALLOWED')

    def test_unknown_and_scope_retained(self):
        result = judge('MR07', dict(direct_prototype=False), root={'kind': 'call'})
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertEqual(result['reason'], 'DIRECT_PROTOTYPE_UNPROVED')
        self.assertFalse(result['edit_eligible'])
        self.assertEqual(judge('MR19', {})['reason'], 'NO_STAGE9C_RULE_ADAPTER')
        self.assertEqual(judge('MR05', {})['reason'], 'SUBSCRIPT_OPERANDS_UNPROVED')
        self.assertEqual(judge('MR01', dict(bitfield=True, category='LVALUE'))['reason'],
                         'DESIGNATES_BITFIELD')
        self.assertEqual(judge('MR01', {})['status'], 'UNKNOWN')

    def test_generic_match_missing_default_and_unknown(self):
        association = dict(type=type_fact('INT'), complete_non_vm=True)
        for control, expected in [('INT', 'ALLOWED'), ('LONG', 'DISALLOWED')]:
            self.assertEqual(generic_selection(type_fact(control), [association], context_proven=True).status,
                             expected)
        self.assertEqual(generic_selection(type_fact('LONG'), [dict(default=True)],
                                           context_proven=True).reason, 'DEFAULT_ASSOCIATION')
        self.assertEqual(generic_selection(type_fact('LONG'), [association], context_proven=False).status,
                         'UNKNOWN')

    def test_ice_and_width_proof_are_separate(self):
        expr = dict(form='object_read', direct_value_operand=True)
        self.assertEqual(integer_expression(expr)['status'], 'NOT_ICE')
        self.assertEqual(judge('MR31', dict(expression=expr))['status'], 'DISALLOWED')
        self.assertEqual(judge('MR36', dict(expression=expr))['status'], 'DISALLOWED')
        self.assertEqual(judge('MR35', dict(expression=dict(form='literal', value=17),
                                          named=True, type_kind='UINT'))['status'], 'UNKNOWN')

    def test_target_width_with_non_32_bit_model_and_identity(self):
        profile = dict(status='VERIFIED', facts=dict(int_width=16, char_bit=8,
                                                    sizeof_int=2, int_max=32767))
        identity = {'flags': ['-std=c11'], 'hash': 'same'}
        decision, width = unsigned_int_width(profile, identity, identity, clang_size=2)
        self.assertEqual((decision.status, width), ('KNOWN', 16))
        self.assertEqual(unsigned_int_width(profile, identity, {}, clang_size=2)[0].reason,
                         'TARGET_IDENTITY_MISMATCH')
        self.assertEqual(unsigned_int_width(profile, identity, identity, clang_size=4)[0].status,
                         'UNKNOWN')

    def test_physical_edit_requires_hash_and_nonmacro_range(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'fixture.c'
            original = b'int x;\n'
            source.write_bytes(original)
            edit = ByteEdit(0, 3, b'int', b'long')
            site = dict(range=[0, 5], macro=False)
            self.assertEqual(checked_fixture_edit(source, digest(original), edit, site), b'long x;\n')
            with self.assertRaisesRegex(ValueError, 'EDIT_SITE_UNPROVED'):
                checked_fixture_edit(source, digest(original), edit, dict(site, macro=True))
            with self.assertRaisesRegex(ValueError, 'SHA256'):
                checked_fixture_edit(source, digest(b'int y;'), edit, site)

    def test_type_name_and_scope_from_legal_ast(self):
        code = ('int x; int f(void){ int x=0; return x+sizeof(int)+_Alignof(double); }')
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.c'
            path.write_text(code)
            aggregates = AggregateQueries(path, directory)
            self.assertEqual(aggregates.queries.graph['status'], 'OK')
            expressions = ExpressionQueries(aggregates)
            locations = [i for i, node in enumerate(expressions.ast.nodes)
                         if node.kind == K.CXX_UNARY_EXPR]
            traits = [scalar_type_name_operand(expressions, i) for i in locations]
            self.assertEqual([(t['operator'], t['status']) for t in traits],
                             [('sizeof', 'ALLOWED'), ('_Alignof', 'ALLOWED')])
            names = [declaration_scope(aggregates.queries, i) for i, node in enumerate(expressions.ast.nodes)
                     if node.kind == K.VAR_DECL and node.spelling == 'x']
            self.assertEqual(len(names), 2)
            self.assertNotEqual(names[0]['identity']['canonical_node'], names[1]['identity']['canonical_node'])
            self.assertNotEqual(names[0]['linkage'], names[1]['linkage'])
        self.assertEqual(sizeof_type_name(type_fact('VOID'), complete=False).status, 'DISALLOWED')
