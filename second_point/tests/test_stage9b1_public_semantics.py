"""Confirm existing AST/type interface reuse on legal C11 translation units."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.c11_type_queries import (
    assignment_conversion, compatibility, function_compatibility, qualifiers,
)
from edgm_second.native_array_analysis import ArrayQueries


FIXTURE = """
typedef int Signature(const int *);
static int get(const int *);
static int get(const int *p) { return *p; }
static Signature *const via_pointer = get;
int calls(void) {
    int n = 1;
    return get(&n) + (&get)(&n) + via_pointer(&n);
}
struct Leaf { const int value; int *const fixed_pointer; const int *pointer; };
struct Outer { struct Leaf inner; };
int members(struct Outer *x) { return x->inner.value + *x->inner.pointer; }
enum { WIDTH = 3 };
struct Bits { unsigned range : WIDTH; unsigned ordinary; };
unsigned read_bits(struct Bits *b) {
    unsigned *p = &b->ordinary;
    return b->range + b->range + *p + (unsigned)sizeof(b->ordinary);
}
"""


class PublicSemanticReuseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'legal.c'
        path.write_text(FIXTURE, encoding='utf-8')
        cls.query = ArrayQueries(path, tmp.name)
        if cls.query.graph['status'] != 'OK':
            raise AssertionError(cls.query.graph['diagnostics'])

    def declarations(self, name):
        return [(i, record) for i, record in self.query.graph['declarations'].items()
                if record['name'] == name]

    def test_function_definition_binds_to_prototype(self):
        declaration, definition = [i for i, _ in self.declarations('get')]
        self.assertTrue(self.query.analysis.nodes[definition].is_definition())
        self.assertEqual(self.query.canonical_declaration(definition),
                         self.query.declaration(declaration))

    def test_call_positions_conversion_and_unknown_indirect_target(self):
        edges = {edge['resolution']: edge for edge in self.query.graph['edges']
                 if edge['kind'] == 'ARGUMENT_TO_PARAMETER'}
        self.assertEqual(set(edges), {'direct', 'resolved_function_designator',
                                      'UNKNOWN_INDIRECT_TARGET'})
        for resolution, edge in edges.items():
            with self.subTest(resolution=resolution):
                self.assertEqual(edge['position'], 0)
                self.assertEqual(assignment_conversion(edge['adjusted'], edge['before']).status,
                                 'ALLOWED')
                if resolution == 'UNKNOWN_INDIRECT_TARGET':
                    self.assertIsNone(edge['parameter'])
                    self.assertEqual(edge['parameter_type_evidence'], 'callee_prototype_only')
                else:
                    self.assertEqual(edge['parameter_type_evidence'], 'resolved_declaration')
                    self.assertIsNotNone(edge['parameter'])

    def test_function_typedef_preserves_prototype(self):
        typedef, _ = self.declarations('Signature')[0]
        function, _ = self.declarations('get')[0]
        analysis = self.query.analysis
        alias = analysis.nodes[typedef].underlying_typedef_type.get_canonical()
        target = analysis.nodes[function].type.get_canonical()
        alias_args = [analysis.fact(t) for t in alias.argument_types()]
        target_args = [analysis.fact(t) for t in target.argument_types()]
        self.assertEqual(function_compatibility(
            analysis.fact(alias.get_result()), analysis.fact(target.get_result()),
            alias_args, target_args).status, 'COMPATIBLE')
        uses = self.query.direct_uses(typedef)['relations']
        self.assertEqual(len(uses['TYPEDEF_REFERS_TO']), 1)

    def test_member_binding_and_qualifier_layers(self):
        for name, expected, count in (
            ('value', [{'const'}], 1),
            ('fixed_pointer', [{'const'}, set()], 0),
            ('pointer', [set(), {'const'}], 1),
        ):
            with self.subTest(name=name):
                field, record = self.declarations(name)[0]
                self.assertEqual([qualifiers(level) for level in record['type']['levels']],
                                 expected)
                uses = self.query.direct_uses(field)['relations']
                self.assertEqual(len(uses.get('REFERENCES_DECLARATION', [])), count)
        _, inner = self.declarations('inner')[0]
        self.assertEqual(inner['type']['levels'][0]['kind'], 'RECORD')
        self.assertEqual(compatibility(inner['type'], None).status, 'UNKNOWN')

    def test_bitfield_width_and_multiple_field_references(self):
        for name, bitfield in (('range', True), ('ordinary', False)):
            field, _ = self.declarations(name)[0]
            cursor = self.query.analysis.nodes[field]
            self.assertEqual(cursor.is_bitfield(), bitfield)
            if bitfield:
                self.assertEqual(cursor.get_bitfield_width(), 3)
            uses = self.query.direct_uses(field)['relations']
            # direct_uses also includes relations whose parent is the field.
            member_sites = [entry for entry in uses['REFERENCES_DECLARATION']
                            if entry['site']['kind'] == 'MEMBER_REF_EXPR'
                            and entry['edge']['target'] == field]
            self.assertEqual(len(member_sites), 2)
