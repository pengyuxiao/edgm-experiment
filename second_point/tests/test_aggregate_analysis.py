"""Independent C11 expectations on legal aggregate syntax and type facts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.aggregate_analysis import AggregateQueries, K, modifiability, record_key
from edgm_second.c11_type_queries import compatibility, kind, qualifiers


FIXTURE = """
struct Later;
unsigned early(struct Later *p) { return sizeof &*p; }
struct Later { int value; };
struct Missing;
extern struct Missing missing;
struct Leaf { const int frozen; int open; };
typedef const int ConstArray[2];
union Choice { struct Leaf branch; int plain; };
struct Middle { union Choice content[2]; };
struct Deep { struct Middle middle; int *const fixed; };
struct Table { ConstArray rows; };
struct Link { const int *pointer; struct Link *next; };
struct Fixed { int *const pointer; };
struct Leaf build(void) { return (struct Leaf){1, 2}; }
int probe(int *p) {
    struct Deep a = {{{{{1, 2}}, {{3, 4}}}}, p};
    struct Table table = {{1, 2}};
    struct Link x = {p, 0}, y = {p, &x};
    struct Fixed fixed = {p};
    const struct Leaf frozen = {1, 2};
    x = y;
    a.middle.content[0].branch.open = 9;
    { struct Leaf { int frozen; }; struct Leaf local = {0}; local.frozen = 1; }
    return build().open + frozen.open + a.middle.content[0].branch.frozen +
           table.rows[0] + *fixed.pointer + (int)sizeof &missing;
}
"""


class AggregateAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'aggregate.c'
        path.write_text(FIXTURE, encoding='utf-8')
        cls.query = AggregateQueries(path, tmp.name)
        graph = cls.query.queries.graph
        if graph['status'] != 'OK':
            raise AssertionError(graph['diagnostics'])

    def declaration(self, name):
        return next(d for d in self.query.queries.graph['declarations'].values()
                    if d['name'] == name and d['identity']['kind'] == 'VAR_DECL')

    def expression(self, text):
        ast = self.query.ast
        return next(i for i, n in enumerate(ast.nodes)
                    if n.kind in {K.MEMBER_REF_EXPR, K.DECL_REF_EXPR}
                    and ast.data[slice(*ast.extent(i))].decode() == text)

    def type_verdict(self, name):
        return modifiability(self.declaration(name)['type'],
                             lvalue=True, record_fields=self.query.fields, complete=True)

    def test_nested_union_array_path_and_member_write(self):
        expr = self.expression('a.middle.content[0].branch.open')
        member = self.query.member(expr)
        self.assertEqual([p['field']['kind'] for p in member['path']], ['FIELD_DECL'] * 4)
        self.assertEqual(self.query.member_role(expr), 'WRITE')
        self.assertEqual(self.query.expression(expr)['status'], 'MODIFIABLE')
        verdict = self.type_verdict('a')
        self.assertEqual(verdict['reason'], 'CONST_MEMBER')
        self.assertEqual(len(verdict['path']), 4)

    def test_const_array_element_and_const_pointer(self):
        for name in ('table', 'fixed'):
            verdict = self.type_verdict(name)
            self.assertEqual(verdict['reason'], 'CONST_MEMBER')
            self.assertEqual(len(verdict['path']), 1)
        fid = self.declaration('fixed')['type']['levels'][0]['declaration_identity']
        field = self.query.fields(fid)[0]
        self.assertEqual(qualifiers(field['type']['levels'][0]), {'const'})
        self.assertEqual(qualifiers(field['type']['levels'][1]), set())

    def test_pointer_to_const_and_recursive_pointer_are_not_const_subobjects(self):
        self.assertEqual(self.type_verdict('x')['status'], 'MODIFIABLE')
        self.assertEqual(self.query.expression(self.expression('x'))['status'], 'MODIFIABLE')
        lid = self.declaration('x')['type']['levels'][0]['declaration_identity']
        fields = self.query.fields(lid)
        self.assertEqual(kind(fields[1]['type']), 'POINTER')
        self.assertEqual(qualifiers(fields[0]['type']['levels'][1]), {'const'})

    def test_initializer_does_not_need_modifiable_lvalue(self):
        verdict = self.type_verdict('frozen')
        self.assertEqual(verdict['reason'], 'CONST_OBJECT')
        field = self.query.expression(self.expression('frozen.open'))
        self.assertTrue(field['lvalue'])
        self.assertEqual(field['reason'], 'CONST_OBJECT')

    def test_member_of_function_result_is_not_lvalue(self):
        verdict = self.query.expression(self.expression('build().open'))
        self.assertFalse(verdict['lvalue'])
        self.assertEqual(verdict['reason'], 'NOT_LVALUE')

    def test_same_spelling_tags_and_fields_have_distinct_identity(self):
        ast = self.query.ast
        leaf = [ast.fact(n.type) for n in ast.nodes if n.kind == K.STRUCT_DECL and n.spelling == 'Leaf']
        self.assertEqual(len(leaf), 2)
        self.assertEqual(compatibility(*leaf).status, 'INCOMPATIBLE')
        fields = [self.query.fields(t['levels'][0]['declaration_identity'])[0] for t in leaf]
        self.assertNotEqual(record_key(fields[0]['identity']), record_key(fields[1]['identity']))
        for field in fields:
            references = self.query.references[record_key(field['identity'])]
            self.assertTrue(references)
            self.assertTrue(all(ast.nodes[i].kind == K.MEMBER_REF_EXPR for i in references))

    def test_incomplete_unknown_and_missing_type(self):
        missing = self.query.expression(self.expression('missing'))
        self.assertEqual(missing['reason'], 'INCOMPLETE_TYPE')
        fact = self.declaration('x')['type']
        self.assertEqual(modifiability(fact, lvalue=True, record_fields=lambda _: None,
                                      complete=True)['reason'], 'RECORD_FIELDS_UNAVAILABLE')
        self.assertEqual(modifiability(fact, lvalue=None, record_fields=self.query.fields,
                                      complete=True)['reason'], 'LVALUE_CATEGORY_UNPROVED')
        self.assertEqual(modifiability(None, lvalue=True, record_fields=self.query.fields)['status'],
                         'UNKNOWN')

    def test_completeness_is_evaluated_at_the_expression_site(self):
        ast = self.query.ast
        dereference = next(i for i, node in enumerate(ast.nodes)
                           if node.kind == K.UNARY_OPERATOR
                           and ast.data[slice(*ast.extent(i))] == b'*p')
        result = self.query.expression(dereference)
        self.assertTrue(result['lvalue'])
        self.assertFalse(result['complete'])
        self.assertEqual(result['reason'], 'INCOMPLETE_TYPE')
