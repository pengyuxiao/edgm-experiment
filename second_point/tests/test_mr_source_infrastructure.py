"""Legal-source controls for binding, type traits, and physical source snapshots."""
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from clang.cindex import CursorKind as K

from edgm_second.aggregate_analysis import AggregateQueries
from edgm_second.ast_extract import extract_ast, parse_translation_unit
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.function_call_analysis import DirectCallQueries
from edgm_second.mr_v2.base import compare_facts
from edgm_second.mr_v2.native import Snapshot, Unavailable
from edgm_second.mr_v3.integration import adapter
from edgm_second.mr_v3.source_analysis import PhysicalSnapshot
from edgm_second.semantic_profile import Profiler

SECOND = Path(__file__).resolve().parents[1]
RUNTIME = SECOND.parent / "src/csmithedge/csmith/runtime"


class MRSourceInfrastructureTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="edgm-source-infrastructure-")
        self.addCleanup(scratch.cleanup)
        self.source = Path(scratch.name) / "control.c"

    def test_v2_03_parenthesized_call_uses_original_snapshot_and_record_identity(self):
        self.source.write_text(
            "struct A { int item; }; struct B { int item; };\n"
            "typedef struct A input_t;\n"
            "int receive(input_t a) { return a.item; }\n"
            "int run(void) { struct A first={1}; struct B other={2};"
            " return ((receive))(first) + other.item; }\n"
        )
        snapshot = PhysicalSnapshot(self.source, RUNTIME)
        i, = [i for i, node in enumerate(snapshot.ast.nodes) if node.kind == K.CALL_EXPR]
        query = DirectCallQueries(self.source, RUNTIME, queries=snapshot.aggregates.queries).call(i)
        self.assertEqual((query["status"], query["resolution"]), ("KNOWN", "direct"))
        self.assertEqual(len(query["arguments"]), 1)
        expected = snapshot.data.index(b"receive(")
        self.assertEqual(query["target"]["declaration_offset"], expected)
        rule, (_, _, propose) = adapter("V2-03")
        with patch("edgm_second.function_call_analysis.ArrayQueries",
                   side_effect=AssertionError("must use the edit planner's snapshot")):
            local = propose(snapshot, i)
        self.assertEqual(local.edits[0]["before"], "first")
        self.assertEqual(local.bindings["replacement"]["declaration_offset"], snapshot.data.index(b"other="))
        self.assertEqual(compare_facts(rule, local.before, local.after).status, "PROVED_LOCAL")

    def test_indirect_and_old_style_calls_stay_outside_direct_prototype_subset(self):
        cases = {
            "int f(int x) { return x; } int run(void) { int (*f)(int) = 0; return (f)(1); }":
                "UNKNOWN_INDIRECT_TARGET",
            "int f(); int run(void) { return (f)(1); } int f(int x) { return x; }":
                "NO_PROVEN_PROTOTYPE",
        }
        for source, expected in cases.items():
            with self.subTest(expected=expected):
                self.source.write_text(source)
                query = DirectCallQueries(self.source, RUNTIME)
                i, = [i for i, node in enumerate(query.analysis.nodes) if node.kind == K.CALL_EXPR]
                self.assertEqual(query.call(i)["reason"], expected)

    def test_static_census_recovers_parenthesized_prototype_arity_site(self):
        self.source.write_text("int f(int x) { return x; } int g(void) { return ((f))(3); }")
        audit = runpy.run_path(str(SECOND / "scripts/audit_mr_v3_native_applicability.py"))
        data = self.source.read_bytes()
        row = audit["scan"](
            {"source": str(self.source), "sha256": audit["digest"](data), "id": "call-control"},
            runtime_hash=None, width=None, rule_ids=("V2-09",))
        stats = row["rules"]["V2-09"]
        self.assertEqual(stats["relationships"], 1)
        self.assertEqual(stats["qualified_offsets"], [data.index(b"((f))")])

    def test_sizeof_comment_is_not_operand_and_type_name_remains_distinct(self):
        text = ("struct Box { unsigned int width; };\n"
                "int f(void) { struct Box box={0}; "
                "return sizeof /* operand marker */ (box.width); }\n")
        self.source.write_text(text)
        snapshot = PhysicalSnapshot(self.source, RUNTIME)
        i, = [i for i, node in enumerate(snapshot.ast.nodes) if node.kind == K.CXX_UNARY_EXPR]
        expr = snapshot.expressions.sizeof_expression(i)
        self.assertEqual(snapshot.text(expr), "(box.width)")
        rule, (_, _, propose) = adapter("V2-06")
        local = propose(snapshot, i)
        self.assertEqual(compare_facts(rule, local.before, local.after).status, "PROVED_LOCAL")
        self.source.write_text("unsigned long g(void) { return sizeof /* type */ (int); }\n")
        queries = ExpressionQueries(AggregateQueries(self.source, RUNTIME))
        i, = [i for i, node in enumerate(queries.ast.nodes) if node.kind == K.CXX_UNARY_EXPR]
        self.assertIsNone(queries.sizeof_expression(i))

    def test_snapshot_bytes_remain_bound_when_the_disk_changes(self):
        original = b"/* \xc3\xa9 */ int source_fact = 1;\n"
        changed = b"int unrelated = 2;\n"

        def change_before_parse(*args, **kwargs):
            self.source.write_bytes(changed)
            self.assertEqual(kwargs.get("source_bytes"), original)
            return parse_translation_unit(*args, **kwargs)

        for target in ("edgm_second.ast_extract", "edgm_second.semantic_profile"):
            with self.subTest(caller=target):
                self.source.write_bytes(original)
                with patch(f"{target}.parse_translation_unit", side_effect=change_before_parse):
                    if target.endswith("ast_extract"):
                        result = extract_ast(self.source, RUNTIME)
                        self.assertEqual(result["status"], "ok", result)
                        node, = [node for node in result["nodes"] if node["kind"] == "VAR_DECL"]
                        self.assertEqual(node["offset"], original.index(b"source_fact"))
                    else:
                        profile = Profiler(self.source, RUNTIME)
                        node, = [node for node in profile.nodes if node.kind == K.VAR_DECL]
                        self.assertEqual(node.spelling, "source_fact")
                        self.assertEqual(node.location.offset, original.index(b"source_fact"))

    def test_span_requires_both_endpoints_to_be_physical_main_file(self):
        main = SimpleNamespace(name=str(self.source))
        # A different directory containing a file with the same basename.
        other = SimpleNamespace(name=str(self.source.parent / "header" / self.source.name))
        node = SimpleNamespace(location=SimpleNamespace(file=main), extent=SimpleNamespace(
            start=SimpleNamespace(file=main), end=SimpleNamespace(file=other)))
        snapshot = SimpleNamespace(ast=SimpleNamespace(nodes=[node], location=lambda _: {"range": [0, 5],
                                                                                      "macro": False}),
                                   path=str(self.source), data=b"int x;")
        with self.assertRaisesRegex(Unavailable, "MAIN_FILE_PHYSICAL_RANGE_REQUIRED"):
            Snapshot.span(snapshot, 0)
