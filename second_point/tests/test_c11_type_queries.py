"""C11 expectations defined independently of the parsed type observations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.c11_type_queries import (array_bounds, array_conversion, array_element,
    assignment_conversion, base_type, compatibility, function_compatibility, kind,
    parameter_types, pointee, qualifiers, structural_equality, subscript_type)
from edgm_second.native_array_analysis import ArrayQueries, validate_cached_source


FIXTURE = '''
typedef int Row[3];
typedef Row Matrix[2];
typedef int *Pointer;
typedef Pointer Slots[2];
static const Slots qualified;
static const int *volatile *restrict layered;
static Matrix grid;
static int (*rows)[3] = grid;
extern int incomplete[];
struct First { int x; };
struct Second { int x; };
union Member { int x; };
enum Count { ONE = 1 };
static struct First first;
static struct First *first_pointer;
static struct Second *second_pointer;
static union Member member;
static enum Count count;
static char text[] = "ab";
static int fetch(int a[static restrict 2][3]) { return a[0][0]; }
void declarations(int a[2][3]);
void declarations(int (*a)[3]);
int uses(int n) {
    int vla[n][3];
    int *whole = &grid[0][0];
    int (*p)[2][3] = &grid;
    int result = 1[grid][2] + rows[0][1] + fetch(grid);
    { int grid[2] = {0, 1}; result += grid[1]; }
    return result + (int)sizeof vla + (int)sizeof *p + *whole;
}
'''


def describe(*levels):
    return dict(written=None, canonical=None, levels=[
        dict(kind=level) if isinstance(level, str) else level for level in levels])


def fixed(bound):
    return dict(kind='CONSTANTARRAY', bound=bound)


class C11TypeQueriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name)/'specimen.c'
        cls.path.write_text(FIXTURE)
        cls.query = ArrayQueries(cls.path, cls.tmp.name)
        if cls.query.graph['status'] != 'OK':
            raise AssertionError(cls.query.graph['diagnostics'])

    def declarations(self, name):
        return [(i, d) for i, d in self.query.graph['declarations'].items() if d['name'] == name]

    def fact(self, name):
        return self.declarations(name)[0][1]['type']

    def test_array_pointer_shapes_and_canonical_typedef(self):
        matrix = self.fact('grid')
        self.assertEqual(matrix['written'], 'Matrix')
        self.assertEqual(matrix['rank'], 2)
        self.assertEqual(array_bounds(matrix), [dict(kind='CONSTANTARRAY', value=2),
                                                dict(kind='CONSTANTARRAY', value=3)])
        self.assertEqual(kind(array_element(array_element(matrix))), 'INT')
        self.assertEqual(array_bounds(pointee(self.fact('rows')))[0]['value'], 3)
        self.assertEqual(kind(array_element(self.fact('qualified'))), 'POINTER')
        self.assertEqual(structural_equality(matrix, describe(fixed(2),fixed(3),'INT')).status, 'EQUAL')

    def test_qualifiers_remain_at_their_own_levels(self):
        self.assertEqual([qualifiers(x) for x in self.fact('qualified')['levels']],
                         [set(), {'const'}, set()])
        self.assertEqual([qualifiers(x) for x in self.fact('layered')['levels']],
                         [{'restrict'}, {'volatile'}, {'const'}])

    def test_decay_exception_contexts(self):
        text = self.fact('text')
        for context in ('sizeof', 'address', 'string_initializer'):
            with self.subTest(context=context):
                self.assertEqual(array_conversion(text, context)['after'], text)
        conversion = array_conversion(text)
        self.assertEqual(conversion['before'], text)
        self.assertEqual(kind(conversion['after']), 'POINTER')
        self.assertIn(kind(pointee(conversion['after'])), {'CHAR_S', 'CHAR_U'})
        self.assertEqual(array_conversion(text, register=True)['status'], 'UNDEFINED')

    def test_subscripts_forward_reverse_and_multilevel(self):
        integer = describe('INT')
        first = subscript_type(self.fact('grid'), integer)
        reverse = subscript_type(integer, self.fact('grid'))
        self.assertEqual(first['status'], 'VALID')
        self.assertEqual(reverse['base_operand'], 1)
        self.assertEqual(first['result'], reverse['result'])
        self.assertTrue(first['result_is_array'])
        self.assertEqual(array_bounds(first['result'])[0]['value'], 3)
        self.assertTrue(subscript_type(first['result'],integer)['lvalue'])
        self.assertEqual(kind(subscript_type(first['result'],integer)['result']), 'INT')
        self.assertEqual(kind(subscript_type(self.fact('qualified'),integer)['result']), 'POINTER')
        self.assertEqual(kind(subscript_type(self.fact('rows'),integer)['result']), 'CONSTANTARRAY')
        self.assertEqual(subscript_type(describe('POINTER','INCOMPLETEARRAY','INT'),integer)['status'], 'INVALID')
        self.assertEqual(subscript_type(describe('UNEXPOSED'),integer)['status'], 'UNKNOWN')

    def test_parameter_object_vs_signature_and_static_requirement(self):
        result = parameter_types(self.fact('a'), bracket_qualifiers=('restrict',), static_minimum=True)
        self.assertEqual(result['written']['rank'], 2)
        self.assertEqual(result['access_requirement'], dict(status='REQUIRED', minimum=2))
        self.assertEqual(qualifiers(result['adjusted']['levels'][0]), {'restrict'})
        self.assertEqual(qualifiers(result['signature']['levels'][0]), set())
        self.assertEqual(kind(parameter_types(describe(fixed(5),'INT'))['adjusted']), 'POINTER')
        self.assertEqual(kind(pointee(parameter_types(describe('POINTER',fixed(3),'INT'))['signature'])),
                         'CONSTANTARRAY')
        self.assertEqual(parameter_types(self.fact('a'), bracket_qualifiers=None)['status'], 'UNKNOWN')

    def test_outer_bound_disappears_inner_bound_remains(self):
        integer = describe('INT')
        original = [describe(fixed(2),fixed(3),'INT')]
        for other in (describe(fixed(9),fixed(3),'INT'), describe('POINTER',fixed(3),'INT')):
            self.assertEqual(function_compatibility(integer,integer,original,[other]).status,'COMPATIBLE')
        self.assertEqual(function_compatibility(integer,integer,original,[describe(fixed(2),fixed(4),'INT')]).status,
                         'INCOMPATIBLE')
        self.assertEqual(function_compatibility(integer,integer,original,None).reason,'NO_PROVEN_PROTOTYPE')

    def test_incomplete_and_variable_bounds_are_explicit(self):
        incomplete, vla = self.fact('incomplete'), self.fact('vla')
        self.assertEqual(array_bounds(incomplete),[dict(kind='INCOMPLETEARRAY',value=None)])
        self.assertEqual(array_bounds(vla)[0],dict(kind='VARIABLEARRAY',value=None))
        self.assertEqual(compatibility(incomplete,describe(fixed(4),'INT')).status,'COMPATIBLE')
        self.assertEqual(structural_equality(incomplete,describe(fixed(4),'INT')).status,'DIFFERENT')
        self.assertEqual(compatibility(vla,vla).status,'UNKNOWN')
        self.assertEqual(subscript_type(vla,describe('INT'))['status'],'VALID')

    def test_declaration_identity_not_type_spelling(self):
        self.assertEqual(base_type(self.fact('first'))['declaration_identity']['kind'],'STRUCT_DECL')
        self.assertEqual(base_type(self.fact('member'))['declaration_identity']['kind'],'UNION_DECL')
        self.assertEqual(base_type(self.fact('count'))['declaration_identity']['kind'],'ENUM_DECL')
        self.assertEqual(compatibility(self.fact('first'),pointee(self.fact('first_pointer'))).status,'COMPATIBLE')
        result=compatibility(self.fact('first_pointer'), self.fact('second_pointer'))
        self.assertEqual(result.status,'INCOMPATIBLE')
        self.assertEqual(compatibility(self.fact('count'), describe('UINT')).status,'UNKNOWN')
        self.assertEqual(compatibility(self.fact('grid'), self.fact('grid'),
                                       same_translation_unit=False).reason,'CROSS_TRANSLATION_UNIT')

    def test_equality_compatibility_and_assignment_differ(self):
        source=describe('POINTER','INT')
        destination=describe('POINTER',dict(kind='INT',const=True))
        self.assertEqual(structural_equality(destination,source).status,'DIFFERENT')
        self.assertEqual(compatibility(destination,source).status,'INCOMPATIBLE')
        self.assertEqual(assignment_conversion(destination,source).status,'ALLOWED')
        self.assertEqual(assignment_conversion(source,destination).status,'DISALLOWED')
        self.assertEqual(assignment_conversion(describe('POINTER','VOID'),source).status,'ALLOWED')

    def test_ast_queries_separate_shadowed_bindings_and_expose_edges(self):
        outer, inner = self.declarations('grid')
        first = self.query.direct_uses(outer[0])
        second = self.query.direct_uses(inner[0])
        self.assertNotEqual(outer[1]['identity']['lexical_scope'],inner[1]['identity']['lexical_scope'])
        self.assertEqual(len(first['relations']['ARGUMENT_TO_PARAMETER']),1)
        self.assertIn('TYPEDEF_REFERS_TO',first['relations'])
        self.assertEqual(len(second['relations']['SUBSCRIPT_BASE']),1)
        self.assertEqual(first['scope']['runtime_effect_closure'],'NOT_COMPUTED')
        functions = self.declarations('declarations')
        self.assertEqual(self.query.canonical_declaration(functions[1][0]),functions[0][1])

    def test_inference_interfaces_consume_public_graph_facts(self):
        base = next(e for e in self.query.graph['edges']
                    if e['kind'] == 'SUBSCRIPT_BASE' and e['operand'] == 1)
        result = self.query.subscript(base['source'])
        self.assertEqual(result['base_operand'], 1)
        self.assertEqual(array_bounds(result['result'])[0]['value'], 3)
        self.assertEqual(self.query.subscript(-1)['status'], 'UNKNOWN')
        array_param = self.declarations('a')[0][0]
        self.assertEqual(self.query.parameter(array_param)['access_requirement']['minimum'], 2)
        pointer_param = self.declarations('a')[-1][0]
        self.assertEqual(kind(self.query.parameter(pointer_param)['signature']), 'POINTER')
        self.assertEqual(self.query.parameter(-1)['status'], 'UNKNOWN')

    def test_fresh_queries_do_not_reuse_cache_across_dependencies(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            source, header=root/'source.c',root/'width.h'
            source.write_text('#include "width.h"\nint changing[WIDTH];\n')
            header.write_text('#define WIDTH 2\n')
            first=ArrayQueries(source,root)
            header.write_text('#define WIDTH 3\n')
            validate_cached_source(first.graph,source)  # Source-only check.
            second=ArrayQueries(source,root)
            self.assertEqual(first.graph['ast_cache']['reuse'],'DISABLED')
            self.assertEqual([array_bounds(q.graph['declarations'][next(iter(q.graph['declarations']))]['type'])[0]['value']
                              for q in (first,second)], [2,3])
            source.write_text('int changing[4];\n')
            with self.assertRaises(ValueError):
                validate_cached_source(first.graph,source)
