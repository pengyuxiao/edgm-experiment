"""Legal AST cases and independent C11 constraint facts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.bitfield_queries import (
    BitFieldQueries, address_constraint, integer_constant, sizeof_constraint, width_constraint,
)
from edgm_second.c11_type_queries import kind
from edgm_second.expression_queries import ExpressionQueries


FIXTURE = """
#define SIZE(x) sizeof(x)
enum { WIDTH = 3 };
struct Bits { unsigned bit : WIDTH; unsigned : 0; unsigned wide : 1+2; unsigned ordinary; };
extern int external(double);
int probe(struct Bits *p, int n) {
    int rows[n][2];
    unsigned *a = &p->ordinary;
    unsigned x = p->bit + p->bit;
    return external((double)rows[0][1]) + *a + (int)sizeof(p->ordinary)
           + (int)sizeof(rows) + (int)sizeof(int[n]) + (int)_Alignof(int)
           + (int)SIZE(p->ordinary) + (int)(0[rows][0] ? x : 0);
}
"""


class ExpressionBitfieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'expressions.c'
        path.write_text(FIXTURE, encoding='utf-8')
        cls.agg = AggregateQueries(path, tmp.name)
        if cls.agg.queries.graph['status'] != 'OK':
            raise AssertionError(cls.agg.queries.graph['diagnostics'])
        cls.expr = ExpressionQueries(cls.agg)
        cls.bits = BitFieldQueries(cls.expr)

    def node(self, tag, text):
        ast = self.agg.ast
        return next(i for i, node in enumerate(ast.nodes) if node.kind == tag
                    and ast.data[slice(*ast.extent(i))].decode() == text)

    def test_field_identity_width_states_and_repeated_uses(self):
        fields = {node.spelling: self.bits.field(i) for i, node in enumerate(self.agg.ast.nodes)
                  if node.kind == K.FIELD_DECL}
        self.assertEqual(fields['bit']['observed_width'], 3)
        self.assertEqual(fields['bit']['ice']['value'], 3)
        self.assertEqual(len(fields['bit']['uses']), 2)
        self.assertFalse(fields['']['named'])
        self.assertEqual(fields['']['observed_width'], 0)
        self.assertEqual(fields['wide']['ice']['status'], 'UNKNOWN')
        self.assertEqual(fields['wide']['observed_width'], 3)
        self.assertFalse(fields['ordinary']['bitfield'])

    def test_independent_width_address_and_size_constraints(self):
        two = integer_constant(dict(kind='INTEGER_LITERAL', value=2))
        self.assertEqual(width_constraint(two, named=True, type_kind='UINT', max_width=1).status,
                         'DISALLOWED')
        self.assertEqual(width_constraint(two, named=True, type_kind='UINT').reason, 'BASE_WIDTH_UNPROVED')
        self.assertEqual(address_constraint(bitfield=True, category='LVALUE', register=False).reason,
                         'DESIGNATES_BITFIELD')
        self.assertEqual(address_constraint(bitfield=False, category='LVALUE', register=True).status,
                         'DISALLOWED')
        self.assertEqual(sizeof_constraint(dict(levels=[dict(kind='INT')]), bitfield=True, complete=True).status,
                         'DISALLOWED')

    def test_ordinary_field_can_be_addressed_and_measured(self):
        i = self.node(K.UNARY_OPERATOR, '&p->ordinary')
        operand = self.expr.operands(i)['operands'][0]
        self.assertEqual(self.bits.operand(operand['node'])['address']['status'], 'ALLOWED')
        i = self.node(K.CXX_UNARY_EXPR, 'sizeof(p->ordinary)')
        operand = self.expr.operands(i)['operands'][0]
        self.assertEqual(operand['evaluation'], 'UNEVALUATED_SIZEOF')
        self.assertEqual(self.bits.operand(operand['node'])['sizeof']['status'], 'ALLOWED')

    def test_vla_sizeof_and_type_form_distinctions(self):
        i = self.node(K.CXX_UNARY_EXPR, 'sizeof(rows)')
        self.assertEqual(self.expr.operands(i)['operands'][0]['evaluation'], 'VLA_EVALUATION_DEPENDENT')
        for text in ('sizeof(int[n])', '_Alignof(int)'):
            i = self.node(K.CXX_UNARY_EXPR, text)
            self.assertEqual(self.expr.operands(i)['status'], 'UNKNOWN')

    def test_reversed_subscript_and_call_cast_operands(self):
        i = self.node(K.ARRAY_SUBSCRIPT_EXPR, '0[rows]')
        operands = self.expr.operands(i)['operands']
        self.assertEqual([o['role'] for o in operands], ['index', 'base'])
        self.assertEqual(kind(operands[1]['before']), 'VARIABLEARRAY')
        self.assertEqual(kind(operands[1]['after']), 'POINTER')
        i = self.node(K.CALL_EXPR, 'external((double)rows[0][1])')
        function, actual = self.expr.operands(i)['operands']
        self.assertEqual(function['category'], 'FUNCTION_DESIGNATOR')
        self.assertEqual(kind(actual['before']), 'DOUBLE')
        cast = self.expr.operands(actual['original'])
        self.assertEqual(kind(cast['operands'][0]['before']), 'INT')

    def test_macro_type_trait_remains_unknown(self):
        macro = [i for i, n in enumerate(self.agg.ast.nodes)
                 if n.kind == K.CXX_UNARY_EXPR and self.agg.ast.location(i)['macro']]
        self.assertTrue(macro)
        self.assertTrue(all(self.expr.operands(i)['status'] == 'UNKNOWN' for i in macro))
