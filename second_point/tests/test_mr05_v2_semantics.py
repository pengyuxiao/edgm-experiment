"""Static checks using legal declarations and independent hypothetical types."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.c11_type_queries import (array_bounds, array_conversion, compatibility,
                                         kind, pointee, qualifiers, structural_equality)
from edgm_second.mr05_v2_semantics import MR05StaticAnalysis, argument_relation


def fact(*levels):
    return {'levels': [dict(kind=x) if isinstance(x, str) else x for x in levels]}


def fixed(n):
    return dict(kind='CONSTANTARRAY', bound=n)


class MR05StaticSemanticsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / 'fixture.c'

    def parse(self, source):
        self.path.write_text(source)
        analysis = MR05StaticAnalysis(self.path, self.directory)
        self.assertEqual(analysis.queries.graph['status'], 'OK')
        return analysis

    def ids(self, analysis, name):
        return [i for i, d in analysis.queries.graph['declarations'].items() if d['name'] == name]

    def test_legacy_two_dimensional_rule_uses_real_declaration(self):
        analysis = self.parse('static int a[2][3]; int get(void) { return 1[a][2] + a[0][0]; }')
        result = analysis.mode_a(self.ids(analysis, 'a')[0])
        self.assertEqual((result['status'], result['rule']), ('PROVED_LOCAL', '6.5.2.1p1'))
        self.assertEqual([b['value'] for b in array_bounds(result['hypothetical'])], [6])
        self.assertEqual(len(result['paths']), 2)
        self.assertEqual({path[0]['original']['base_operand'] for path in result['paths']}, {0, 1})
        for path in result['paths']:
            self.assertEqual(kind(path[0]['original']['result']), 'CONSTANTARRAY')
            self.assertEqual(kind(path[0]['hypothetical']['result']), 'INT')
            self.assertEqual(path[1]['hypothetical']['reason'], 'POINTER_AND_INTEGER_REQUIRED')
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_typedef_three_dimensions_preserve_const_element(self):
        analysis = self.parse('typedef const int Row[3]; typedef Row Plane[4]; static Plane a[2];'
                              'int get(void) { return a[1][2][0]; }')
        result = analysis.mode_a(self.ids(analysis, 'a')[0])
        self.assertEqual(result['status'], 'PROVED_LOCAL')
        self.assertTrue(result['typedef_references'])
        self.assertEqual([b['value'] for b in array_bounds(result['hypothetical'])], [2, 12])
        first, second, final = result['paths'][0]
        self.assertEqual(array_bounds(first['hypothetical']['result'])[0]['value'], 12)
        self.assertEqual(qualifiers(second['hypothetical']['result']['levels'][0]), {'const'})
        self.assertEqual(final['hypothetical']['status'], 'INVALID')

    def test_shadowed_declaration_has_independent_uses(self):
        analysis = self.parse('static int a[2][3]; int get(void){int a[3][4]={{0}}; return a[1][0];}'
                              'int outer(void){return a[0][1];}')
        outer, inner = self.ids(analysis, 'a')
        result = analysis.mode_a(outer)
        local = analysis.mode_a(inner)
        self.assertEqual(result['status'], local['status'])
        self.assertNotEqual(result['declaration']['identity'],local['declaration']['identity'])
        self.assertNotEqual(result['paths'][0][0]['site'],local['paths'][0][0]['site'])

    def test_shape_scope_is_not_expanded_to_pointers_or_one_dimension(self):
        analysis = self.parse('static int a[2]; static int *const slots[2][3]; '
                              'static int (*p)[2] = &a;')
        for name in ('a', 'slots', 'p'):
            with self.subTest(name=name):
                node = self.ids(analysis, name)[0]
                self.assertEqual(analysis.mode_a(node)['status'], 'NOT_APPLICABLE')
        slots = analysis.queries.declaration(self.ids(analysis, 'slots')[0])['type']
        ptr = analysis.queries.declaration(self.ids(analysis, 'p')[0])['type']
        self.assertEqual(qualifiers(slots['levels'][2]), {'const'})
        self.assertEqual(kind(pointee(ptr)), 'CONSTANTARRAY')

    def test_incomplete_vla_and_indirect_use_preserve_unknown(self):
        analysis = self.parse('int get(int n) { int v[n][3]; static int a[2][3]; '
                              'int (*p)[3]=a; return (int)sizeof v + p[0][0]; }')
        for name, reason in [('v', 'NONCONSTANT_OR_INCOMPLETE_ARRAY_BOUND'),
                             ('a', 'PARTIAL_OR_INDIRECT_USE')]:
            with self.subTest(name=name):
                result = analysis.mode_a(self.ids(analysis, name)[0])
                self.assertEqual((result['status'], result['reason']), ('UNKNOWN', reason))
        self.assertEqual(compatibility(fact('POINTER', 'INCOMPLETEARRAY', 'INT'),
                                       fact('POINTER', fixed(3), 'INT')).status, 'COMPATIBLE')

    def test_array_exceptions_and_overlapping_index_are_not_closed(self):
        analysis = self.parse('static int a[2][3]; static int b[2][3];'
                              'int f(void){return (int)sizeof a + (&a)[0][0][0];}'
                              'int g(void){return b[b[0][0]][0];}')
        for name in ('a', 'b'):
            result = analysis.mode_a(self.ids(analysis, name)[0])
            self.assertEqual(result['status'], 'UNKNOWN')
            self.assertEqual(result['scope']['runtime_effect_closure'], 'NOT_COMPUTED')
        a = analysis.queries.declaration(self.ids(analysis, 'a')[0])['type']
        for context in ('address', 'sizeof', 'string_initializer'):
            self.assertEqual(array_conversion(a, context)['status'], 'UNCHANGED')

    def test_legacy_b_uses_call_conversion_with_separate_rule(self):
        analysis = self.parse('typedef const int Row[3]; static Row a[2]; '
                              'static int take(const int p[9][3]) {return p[0][0];}'
                              'int test(void){return take(a);}')
        edge, = [e for e in analysis.queries.graph['edges'] if e['kind']=='ARGUMENT_TO_PARAMETER']
        relation = analysis.call_argument(edge['source'])
        self.assertEqual(relation['compatibility'].status, 'COMPATIBLE')
        self.assertEqual(relation['assignment'].status, 'ALLOWED')
        self.assertIn('6.5.2.2p2', relation['rule'])
        self.assertNotIn('6.5.2.1p1', relation['rule'])
        incompatible = argument_relation(edge['before'], fact('POINTER', fixed(4), dict(kind='INT', const=True)))
        self.assertEqual(incompatible['compatibility'].status, 'INCOMPATIBLE')
        self.assertEqual(incompatible['assignment'].status, 'DISALLOWED')

    def test_compatibility_checks_do_not_confuse_unknown_and_conversion(self):
        source, target = fact('POINTER', 'INT'), fact('POINTER', dict(kind='INT', const=True))
        result = argument_relation(source, target)
        self.assertEqual(structural_equality(source, target).status, 'DIFFERENT')
        self.assertEqual(result['compatibility'].status, 'INCOMPATIBLE')
        self.assertEqual(result['assignment'].status, 'ALLOWED')
        vla = argument_relation(fact('POINTER', 'VARIABLEARRAY', 'INT'), fact('POINTER', fixed(3), 'INT'))
        self.assertEqual(vla['compatibility'].status, 'UNKNOWN')
        self.assertEqual(vla['assignment'].status, 'UNKNOWN')

    def test_redeclaration_and_indirect_call_are_not_mr05_evidence(self):
        analysis = self.parse('static int a[2][3]; static int a[2][3];'
                              'int invoke(int (*fn)(int (*)[3])) { return fn(a); }')
        first, second = self.ids(analysis, 'a')
        self.assertEqual(analysis.queries.canonical_declaration(second),
                         analysis.queries.declaration(first))
        self.assertEqual(analysis.mode_a(first)['reason'], 'REDECLARED_OBJECT')
        edge, = [e for e in analysis.queries.graph['edges'] if e['kind'] == 'ARGUMENT_TO_PARAMETER']
        self.assertEqual(analysis.call_argument(edge['source'])['assignment'].status, 'UNKNOWN')
