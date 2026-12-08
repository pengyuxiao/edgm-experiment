"""Independent N1570 expectations on legal syntax and abstract type facts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clang.cindex import CursorKind
from edgm_second.c11_type_queries import compatibility, function_compatibility, kind, qualifiers
from edgm_second.function_call_analysis import DirectCallQueries, fixed_argument_conversion


FIXTURE = """
struct A { int x; };
struct B { int x; };
typedef struct A Alias;
typedef int Callback(int);
static int leaf(Alias);
static int leaf(const Alias a) { return a.x; }
static int scalar(double v) { return (int)v; }
static int array(const int a[2], int *const p) { return a[0] + *p; }
static int identity(int x) { return x; }
static int apply(Callback f) { return f(1); }
extern int old();
static int knr(x) int x; { return x; }
extern int variadic(int, ...);
int probe(void) {
    Alias a = {1}; const struct A b = {3};
    struct B other = {2}; int x[2] = {1, 2};
    int y = leaf(a) + leaf(b) + scalar(x[0]) + array(x, x)
          + old(1) + knr(1) + apply(identity) + variadic(1, 2);
    { int (*leaf)(int) = identity; y += leaf(1); }
    return y + other.x;
}
extern int nullable(const int *);
int null_probe(void) { return nullable(0); }
"""


class FunctionCallAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'calls.c'
        path.write_text(FIXTURE, encoding='utf-8')
        cls.query = DirectCallQueries(path, tmp.name)
        graph = cls.query.queries.graph
        if graph['status'] != 'OK':
            raise AssertionError(graph['diagnostics'])

    def calls(self, name):
        return [self.query.call(i) for i, node in enumerate(self.query.analysis.nodes)
                if node.kind == CursorKind.CALL_EXPR and node.spelling == name]

    def arg(self, name, position=0):
        return self.calls(name)[0]['arguments'][position]

    def test_record_typedef_and_two_call_sites(self):
        direct = [row for row in self.calls('leaf') if row['status'] == 'KNOWN']
        self.assertEqual(len(direct), 2)
        first, second = direct
        self.assertEqual(first['target'], second['target'])
        self.assertNotEqual(first['site']['offset'], second['site']['offset'])
        self.assertEqual([d['definition'] for d in first['declarations']], [False, True])
        argument = first['arguments'][0]
        self.assertEqual(argument['written_parameter']['written'], 'const Alias')
        self.assertEqual(argument['actual_typedefs'], argument['parameter_typedefs'])
        self.assertIsNotNone(first['definition'])
        result = first['prototype']['result']
        self.assertEqual(function_compatibility(
            result, result, [argument['written_parameter']], [argument['signature']]).status,
            'COMPATIBLE')
        for call in direct:
            self.assertEqual(call['arguments'][0]['decision']['status'], 'ALLOWED')

    def test_record_identity_and_missing_identity(self):
        facts = {d['name']: d['type'] for d in self.query.queries.graph['declarations'].values()}
        formal = self.arg('leaf')['signature']
        self.assertEqual(compatibility(formal, facts['other']).status, 'INCOMPATIBLE')
        self.assertEqual(fixed_argument_conversion(formal, facts['other']).status, 'DISALLOWED')
        unidentified = dict(levels=[dict(kind='RECORD')])
        self.assertEqual(fixed_argument_conversion(formal, unidentified).reason, 'TAG_IDENTITY_MISSING')

    def test_arithmetic_conversion_is_distinct_from_compatibility(self):
        arg = self.arg('scalar')
        self.assertEqual(kind(arg['before']), 'INT')
        self.assertEqual(kind(arg['observed_after']), 'DOUBLE')
        self.assertEqual(compatibility(arg['signature'], arg['before']).status, 'INCOMPATIBLE')
        self.assertEqual(arg['decision']['status'], 'ALLOWED')

    def test_array_decay_and_top_pointer_qualifier(self):
        array, pointer = self.calls('array')[0]['arguments']
        self.assertEqual(kind(array['written_parameter']), 'CONSTANTARRAY')
        self.assertEqual(kind(array['before']), 'CONSTANTARRAY')
        self.assertEqual(kind(array['signature']), 'POINTER')
        self.assertEqual(qualifiers(array['signature']['levels'][1]), {'const'})
        self.assertEqual(qualifiers(pointer['written_parameter']['levels'][0]), {'const'})
        self.assertEqual(qualifiers(pointer['signature']['levels'][0]), set())
        self.assertEqual(fixed_argument_conversion(pointer['signature'], array['signature']).reason,
                         'DROPPED_POINTEE_QUALIFIER')
        self.assertEqual(array['decision']['status'], 'ALLOWED')

    def test_function_adjustment_and_unknown_target(self):
        argument = self.arg('apply')
        self.assertEqual(kind(argument['written_parameter']), 'FUNCTIONPROTO')
        self.assertEqual(kind(argument['signature']), 'POINTER')
        self.assertEqual(kind(argument['before']), 'FUNCTIONPROTO')
        self.assertEqual(kind(argument['observed_after']), 'POINTER')
        self.assertEqual(argument['decision']['status'], 'UNKNOWN')
        self.assertEqual(self.calls('f')[0]['reason'], 'UNKNOWN_INDIRECT_TARGET')
        self.assertIn('UNKNOWN_INDIRECT_TARGET', {call['reason'] for call in self.calls('leaf')})

    def test_no_prototype_variadic_and_expression_proof_needed(self):
        self.assertEqual(self.calls('old')[0]['reason'], 'NO_PROVEN_PROTOTYPE')
        self.assertEqual(self.calls('knr')[0]['reason'], 'NO_PROVEN_PROTOTYPE')
        self.assertEqual(self.arg('variadic')['decision']['status'], 'ALLOWED')
        self.assertEqual(self.arg('variadic', 1)['decision']['reason'], 'VARIADIC_EXTRA_ARGUMENT')
        self.assertEqual(self.arg('nullable')['decision']['reason'],
                         'INTEGER_VALUE_NEEDED_FOR_NULL_POINTER_CONSTANT')
