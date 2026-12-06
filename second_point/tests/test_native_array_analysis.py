"""Hand-authored expectations from legal C11 examples."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second.environment import load_config, inspect_environment, run_process
from edgm_second import native_array_analysis
from edgm_second.native_array_analysis import analyze_file, validate_cached_source
from edgm_second.source_edit import digest


FIXTURES = {
    'types': """
typedef const unsigned short Row[3];
typedef Row Grid[2];
static Grid matrix;
static Row *pointer;
static int *slots[2];
extern int incomplete[];
void local(int n) { int vla[n][3]; (void)sizeof vla; }
""",
    'uses': """
static int a[2][3];
static int f(int p[12][3]) { return p[0][1]; }
void use(void) {
    int (*q)[3] = a;
    q = a;
    a[0][0] = 3;
    a[0][1] += 2;
    (void)&a[1][0];
    (void)sizeof a;
    (void)sizeof a[0];
    (void)f(a);
    (void)(&f)(a);
    { int a[1]; a[0] = 1; }
}
""",
    'qualified_parameter': """
struct S { int values[3]; };
typedef int Row[3];
static int use(int a[static restrict 2][3]) { return 0[a][1]; }
int caller(void) {
    int matrix[2][3] = {{0}};
    struct S s = {{0}};
    return use(matrix) + s.values[0] + (int)sizeof(Row);
}
""",
    'layered_qualifiers': """
typedef int *Ptr;
typedef Ptr Row[3];
static const volatile Row table[2];
static const int *points[3];
void dimensions(int a[static /* modifier */ restrict sizeof(const int)][3],
                int b[sizeof(const int)][3]) {
    (void)a[0][0];
    (void)b[0][0];
}
""",
    'row_decay': """
void rows(void) {
    int matrix[2][3] = {{0}};
    int *row = matrix[0];
    row[0] = 1;
}
""",
    'unknown': """
#define ELEMENT(x) (x)[0][1]
extern int g[2][3];
extern int g[2][3];
static int a[2][3];
void consume(int (*fn)(int (*)[3])) {
    (void)fn(a);
    (void)ELEMENT(a);
}
""",
}


class NativeArrayAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = inspect_environment(load_config())

    def graph(self, name):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fixture.c'
            path.write_text(FIXTURES[name])
            report = analyze_file(path, self.env['runtime']['path'])
        self.assertEqual(report['status'], 'OK', report['diagnostics'])
        return report

    def test_fixtures_legal_in_both_compilers(self):
        with TemporaryDirectory() as tmp:
            for name, source in FIXTURES.items():
                path = Path(tmp) / (name + '.c')
                path.write_text(source)
                for compiler in self.env['compilers'].values():
                    with self.subTest(fixture=name, compiler=compiler['version']):
                        result = run_process([compiler['path'], '-std=c11', '-fsyntax-only', '-w', str(path)], 10)
                        self.assertEqual(result['returncode'], 0, result['stderr'])

    def test_array_kind_bounds_order_and_typedefs(self):
        graph = self.graph('types')
        declarations = {d['name']: d['type'] for d in graph['declarations'].values()}
        self.assertEqual(declarations['matrix']['written'], 'Grid')
        self.assertEqual([x['bound'] for x in declarations['matrix']['levels'][:2]], [2, 3])
        self.assertEqual(declarations['matrix']['levels'][-1]['kind'], 'USHORT')
        self.assertTrue(declarations['matrix']['levels'][-1]['const'])
        self.assertEqual([x['kind'] for x in declarations['pointer']['levels']],
                         ['POINTER', 'CONSTANTARRAY', 'USHORT'])
        self.assertEqual([x['kind'] for x in declarations['slots']['levels']],
                         ['CONSTANTARRAY', 'POINTER', 'INT'])
        self.assertEqual(declarations['vla']['levels'][0]['kind'], 'VARIABLEARRAY')
        self.assertIsNone(declarations['vla']['levels'][0]['bound'])
        self.assertEqual(declarations['incomplete']['levels'][0]['kind'], 'INCOMPLETEARRAY')
        typedefs = [e for e in graph['edges'] if e['kind'] == 'TYPEDEF_REFERS_TO']
        self.assertEqual({graph['declarations'][e['target']]['name'] for e in typedefs}, {'Row', 'Grid'})

    def test_shadowing_and_subscript_access(self):
        graph = self.graph('uses')
        objects = [(i, d) for i, d in graph['declarations'].items() if d['name'] == 'a']
        self.assertEqual(len(objects), 2)
        self.assertNotEqual(objects[0][1]['identity']['usr'], objects[1][1]['identity']['usr'])
        for i, d in objects:
            refs = [e for e in graph['edges'] if e['kind'] == 'REFERENCES_DECLARATION' and e['target'] == i]
            self.assertEqual(len(refs), 9 if d['type']['rank'] == 2 else 1)
        subscript = [e for e in graph['edges'] if e['kind'] == 'SUBSCRIPT_RESULT_TYPE']
        self.assertEqual(sum(e['depth'] == 2 for e in subscript), 4)
        self.assertEqual({e['access'] for e in subscript if e['depth'] == 2},
                         {'read', 'write', 'read_write', 'address'})

    def test_decay_sizeof_and_pointer_uses(self):
        graph = self.graph('uses')
        edges = graph['edges']
        for kind, expected in [('POINTER_INITIALIZATION', 1), ('POINTER_ASSIGNMENT', 1),
                               ('SIZEOF_OPERAND', 2), ('ADDRESS_OF', 1)]:
            self.assertEqual(sum(e['kind'] == kind for e in edges), expected)
        sizeof = [e for e in edges if e['kind'] == 'SIZEOF_OPERAND']
        decay_sources = {e['source'] for e in edges if e['kind'] == 'ARRAY_TO_POINTER_CONVERSION'}
        self.assertTrue(all(e['target'] not in decay_sources for e in sizeof))
        self.assertTrue(all(e['type']['rank'] > 0 for e in sizeof))

    def test_parameter_adjustment_and_actual_binding(self):
        graph = self.graph('uses')
        adjustment, = [e for e in graph['edges'] if e['kind'] == 'PARAMETER_TYPE_ADJUSTMENT']
        self.assertEqual([l['bound'] for l in adjustment['written']['levels'][:2]], [12, 3])
        self.assertEqual(adjustment['adjusted']['levels'][0]['kind'], 'POINTER')
        self.assertEqual(adjustment['adjusted']['levels'][1]['bound'], 3)
        calls = [e for e in graph['edges'] if e['kind'] == 'ARGUMENT_TO_PARAMETER']
        self.assertEqual({e['resolution'] for e in calls}, {'direct', 'resolved_function_designator'})
        self.assertTrue(all(e['target'] == adjustment['source'] and e['position'] == 0 for e in calls))
        self.assertTrue(all(e['before']['levels'][0]['bound'] == 2 for e in calls))

    def test_redeclaration_macro_and_indirect_call_limits(self):
        graph = self.graph('unknown')
        reasons = {e['reason'] for e in graph['limitations']}
        self.assertTrue({'EXTERNAL_TRANSLATION_UNITS', 'MACRO_REFERENCE', 'UNKNOWN_INDIRECT_TARGET'} <= reasons)
        redeclaration, = [e for e in graph['edges'] if e['kind'] == 'REDECLARATION_OF']
        self.assertNotEqual(redeclaration['source'], redeclaration['target'])
        self.assertEqual(graph['declarations'][redeclaration['source']]['identity']['usr'],
                         graph['declarations'][redeclaration['target']]['identity']['usr'])
        later = graph['declarations'][redeclaration['source']]['identity']
        self.assertEqual(later['canonical_node'], redeclaration['target'])
        self.assertNotEqual(later['declaration_offset'], later['offset'])
        indirect, = [e for e in graph['edges'] if e['kind'] == 'ARGUMENT_TO_PARAMETER']
        self.assertIsNone(indirect['parameter'])
        self.assertIsNone(indirect['callee'])
        self.assertEqual(indirect['parameter_type_evidence'], 'callee_prototype_only')
        self.assertEqual(indirect['adjusted']['levels'][1]['bound'], 3)

    def test_array_field_and_static_parameter_qualifier(self):
        graph = self.graph('qualified_parameter')
        adjustment, = [e for e in graph['edges'] if e['kind'] == 'PARAMETER_TYPE_ADJUSTMENT']
        self.assertTrue(adjustment['declarator']['static_minimum'])
        self.assertEqual(adjustment['declarator']['pointer_qualifiers'], ['restrict'])
        self.assertEqual(adjustment['adjusted']['levels'][1]['bound'], 3)
        fields = [i for i, d in graph['declarations'].items() if d['identity']['kind'] == 'FIELD_DECL']
        field, = fields
        self.assertTrue(any(e['target'] == field and e['kind'] == 'REFERENCES_DECLARATION'
                            for e in graph['edges']))
        self.assertTrue(any(e['depth'] == 2 for e in graph['edges'] if e['kind'] == 'SUBSCRIPT_RESULT_TYPE'))
        size, = [e for e in graph['edges'] if e['kind'] == 'SIZEOF_OPERAND']
        self.assertEqual(size['type']['levels'][0]['bound'], 3)


    def test_effective_array_qualifiers_stop_at_pointer(self):
        graph = self.graph('layered_qualifiers')
        by_name = {d['name']: d['type']['levels'] for d in graph['declarations'].values()}
        layers = by_name['table']
        self.assertEqual([x['kind'] for x in layers], ['CONSTANTARRAY', 'CONSTANTARRAY', 'POINTER', 'INT'])
        self.assertEqual([x['const'] for x in layers], [False, False, True, False])
        self.assertEqual([x['volatile'] for x in layers], [False, False, True, False])
        self.assertEqual([x['const'] for x in by_name['points']], [False, False, True])
        self.assertTrue(any(x['reported_qualifiers']['const'] for x in layers))

    def test_parameter_bound_tokens_do_not_qualify_the_pointer(self):
        graph = self.graph('layered_qualifiers')
        first, second = [e for e in graph['edges'] if e['kind'] == 'PARAMETER_TYPE_ADJUSTMENT']
        self.assertTrue(first['declarator']['static_minimum'])
        self.assertEqual(first['declarator']['pointer_qualifiers'], ['restrict'])
        self.assertEqual(second['declarator']['pointer_qualifiers'], [])
        for adjustment in (first, second):
            self.assertFalse(adjustment['adjusted']['levels'][0]['restrict'])
            self.assertEqual(adjustment['adjusted']['levels'][1]['bound'], 3)
            self.assertEqual(adjustment['written']['rank'], 2)
        self.assertTrue(first['parameter_object_levels'][0]['restrict'])
        self.assertFalse(second['parameter_object_levels'][0]['const'])

    def test_row_decay_binding_is_direct_syntax_only(self):
        graph = self.graph('row_decay')
        edge, = [e for e in graph['edges'] if e['kind'] == 'POINTER_INITIALIZATION']
        obj = graph['declarations'][edge['binding']['node']]
        self.assertEqual(obj['name'], 'matrix')
        self.assertEqual(edge['binding']['lexical_scope'], obj['lexical_parent'])
        self.assertEqual(edge['binding']['semantic_scope'], obj['semantic_parent'])
        self.assertEqual(graph['use_analysis']['runtime_effect_closure'], 'NOT_COMPUTED')
        # The later subscript binds to a pointer declaration. There is no
        # claim in the graph that its runtime target is the original array.
        final_base = [e for e in graph['edges'] if e['kind'] == 'SUBSCRIPT_BASE'][-1]
        self.assertNotEqual(final_base['binding']['node'], edge['binding']['node'])

    def test_cache_hash_matches_exact_main_file_parse_snapshot(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'snapshot.c'
            before = b'static int before[2];\n'
            after = b'static int after[3];\n'
            path.write_bytes(before)
            original_parse = native_array_analysis.parse_translation_unit

            def changed_after_read(*args, **kwargs):
                path.write_bytes(after)
                return original_parse(*args, **kwargs)

            with patch.object(native_array_analysis, 'parse_translation_unit', changed_after_read):
                report = analyze_file(path, self.env['runtime']['path'])
            self.assertEqual(report['sha256'], digest(before))
            self.assertEqual([x['name'] for x in report['declarations'].values()], ['before'])
            with self.assertRaisesRegex(ValueError, 'source or schema mismatch'):
                validate_cached_source(report, path)
            path.write_bytes(before)
            validate_cached_source(report, path)
            with self.assertRaises(ValueError):
                validate_cached_source(dict(report, schema='native-array-analysis-v1'), path)
            other = Path(tmp) / 'other.c'
            other.write_bytes(before)
            with self.assertRaises(ValueError):
                validate_cached_source(report, other)
