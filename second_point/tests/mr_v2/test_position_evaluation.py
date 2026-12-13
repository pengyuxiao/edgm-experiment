from copy import deepcopy
import unittest

from edgm_second.diagnostic_parser import parse
from edgm_second.mr_v2.position_evaluation import evaluate_attribution, prepare_position_oracle
from edgm_second.source_edit import digest

P0 = "/tmp/position-unit-control.c"
P1 = "/tmp/position-unit-variant.c"


def fixture(rule, clause, category, reason, source, old, new, witness):
    p0 = source.encode()
    old, new = old.encode(), new.encode()
    start = p0.index(old)
    p1 = p0[:start] + new + p0[start + len(old):]
    witness = witness.encode()
    witness_start = p1.index(witness)
    plan = {"action": {"rule_id": rule, "source": P0, "source_sha256": digest(p0)},
            "action_id": "INDEPENDENT_TEXT_FIXTURE", "variant": P1, "variant_sha256": digest(p1),
            "standard": {"constraint": clause}, "status": "QUALIFIED_BOUNDED_CONFORMANCE",
            "local": {"variant": ["DISALLOWED", reason]},
            "edits": [{"start": start, "end": start + len(old), "before": old.decode(), "after": new.decode()}],
            "view": {"category": category, "targets": [
                {"target_id": "node", "category": category,
                 "expression": {"start_offset": witness_start, "end_offset": witness_start + len(witness)}}]}}
    return plan, p0, p1


def observation(p1, line=None, column=None, message=None, *, severity="error", returncode=1, path=P1):
    header = f"{path}:{line}:{column}: {severity}: {message}" if message else ""
    return parse({"status": "nonzero" if returncode else "ok", "returncode": returncode, "stderr": header},
                 "clang", "22.1.0", "TEXT_ONLY", sources={P1: p1}, rule_set="c11-diagnostic-quality-v2")


class PositionEvaluationTests(unittest.TestCase):
    def call_fixture(self):
        plan, p0, p1 = fixture("V2-09", "6.5.2.2p2", "argument_count", "FIXED_ARITY_MISMATCH",
                               "int fn(int, int);\nint wrap(void){ return fn(7, 9); }\n",
                               ", 9", "", "fn(7)")
        plan["after"] = {"fixed_prototype": True, "parameters": 2, "arguments": 1}
        return plan, p0, p1

    def test_multiple_exact_points_and_no_distance_tolerance(self):
        plan, p0, p1 = self.call_fixture()
        model = prepare_position_oracle(plan, p0, p1)
        expectation = model["diagnostic_expectation"]
        self.assertEqual(expectation["kind"], "MULTIPLE_EXACT")
        self.assertEqual([(p["line"], p["column"]) for p in expectation["points"]], [(2, 24), (2, 28)])
        self.assertEqual(model["mutation_locations"][0]["p0"]["source_text"], ", 9")
        self.assertEqual(model["violation_locations"][0]["witness_range"]["source_text"], "fn(7)")
        for column, expected in ((24, "MATCH"), (28, "MATCH"), (27, "POSITION_CONTRACT_DIFFERENCE")):
            with self.subTest(column=column):
                obs = observation(p1, 2, column, "too few arguments to function call")
                result = evaluate_attribution(model, p1, obs)
                self.assertEqual(result["position_outcome"], expected)
                self.assertEqual(result["standard_outcome"], "MINIMUM_DIAGNOSTIC_OBSERVED")
                self.assertEqual(result["defect_confirmation"], "NOT_EVALUATED")
        other_file = observation(p1, 2, 24, "too few arguments to function call", path="/tmp/other-fixture.c")
        self.assertEqual(evaluate_attribution(model, p1, other_file)["position_outcome"], "UNKNOWN")
        unrelated_line = observation(p1, 1, 5, "too few arguments to function call")
        self.assertEqual(evaluate_attribution(model, p1, unrelated_line)["position_outcome"], "UNKNOWN")

    def test_sizeof_operator_and_operand_are_bound_without_edit_location(self):
        plan, p0, p1 = fixture("V2-06", "6.5.3.4p1", "sizeof_bitfield", "DESIGNATES_BITFIELD",
                               "struct A { unsigned int count; };\n"
                               "int test(void) { struct A x = {0}; return sizeof (x.count); }\n",
                               "count;", "count:1;", "sizeof (x.count)")
        model = prepare_position_oracle(plan, p0, p1)
        self.assertEqual(model["mutation_locations"][0]["p0"]["line"], 1)
        points = model["diagnostic_expectation"]["points"]
        self.assertEqual([p["line"] for p in points], [2, 2, 2, 2])
        self.assertEqual([p["node_identity"] for p in points], ["operator", "operand", "member_expr", "member_name"])
        self.assertEqual([chr(p1[p["offset"]]) for p in points], ["s", "(", "x", "c"])

    def test_unique_semantic_bound_and_absence_is_not_a_strict_position_failure(self):
        plan, p0, p1 = fixture("V2-18", "6.7.6.2p1", "nonpositive_array_bound", "NONPOSITIVE_CONSTANT_ARRAY_BOUND",
                               "enum { size = 2 };\nint values[size];\n", "= 2", "= 0", "int values[size]")
        model = prepare_position_oracle(plan, p0, p1)
        kind = model["diagnostic_expectation"]
        self.assertEqual(kind["kind"], "UNIQUE_EXACT")
        point, = kind["points"]
        self.assertEqual((point["line"], point["column"]), (2, 12))
        for column, expected in ((12, "MATCH"), (13, "POSITION_CONTRACT_DIFFERENCE")):
            bound = observation(p1, 2, column, "synthetic: bound value is zero")
            # This isolates the location policy from wording coverage.
            bound["diagnostics"][0]["diagnostic_category"] = "nonpositive_array_bound"
            self.assertEqual(evaluate_attribution(model, p1, bound)["position_outcome"], expected)
        quiet = observation(p1, returncode=0)
        result = evaluate_attribution(model, p1, quiet)
        self.assertEqual(result["position_outcome"], "NOT_OBSERVED")
        self.assertEqual(result["standard_outcome"], "UNKNOWN")
        self.assertEqual(result["quality_expectation_differences"], ["EXPECTED_ERROR_FATAL_NOT_OBSERVED"])
        attestation = {"reference": "synthetic complete capture", "unsuppressed": True,
                       "stdout": "", "stderr": "", "returncode": 0, "command": ["cc", "-std=c11", P1],
                       "source_sha256": digest(p1)}
        self.assertEqual(evaluate_attribution(model, p1, quiet, complete_capture=attestation)["standard_outcome"],
                         "STANDARD_DIAGNOSTIC_OBLIGATION_VIOLATION")
        invalid_captures = (
            {"source_sha256": None}, {"source_sha256": digest(p0)},
            {"command": ["cc", "-std=c11", P0]}, {"command": ["cc", P1]},
            {"command": ["cc", "-std=c11", "-std=gnu11", P1]},
            {"command": ["cc", "-std=c11", "-w", P1]}, {"unsuppressed": False},
        )
        for fields in invalid_captures:
            with self.subTest(fields=fields):
                result = evaluate_attribution(model, p1, quiet, complete_capture={**attestation, **fields})
                self.assertEqual(result["standard_outcome"], "UNKNOWN")

    def test_unproved_or_unmodeled_position_does_not_fall_back_to_edit(self):
        plan, p0, p1 = self.call_fixture()
        plan["action"]["rule_id"] = "V2-10"
        plan["status"] = "SEMANTIC_TRANSITION_DIAGNOSTIC_UNKNOWN"
        plan["standard"]["constraint"] = None
        result = prepare_position_oracle(plan, p0, p1)
        self.assertEqual(result["diagnostic_expectation"]["kind"], "UNKNOWN")
        self.assertEqual(result["violation_locations"], [])
        self.assertTrue(result["mutation_locations"])
        with self.assertRaisesRegex(ValueError, "UNBOUND_POSITION_SOURCE"):
            prepare_position_oracle(plan, p0, p1 + b" ")
        bad = deepcopy(plan)
        bad["edits"][0]["after"] = " "
        with self.assertRaisesRegex(ValueError, "EDIT_REPLAY_MISMATCH"):
            prepare_position_oracle(bad, p0, p1)

    def test_content_and_category_findings_do_not_follow_from_position(self):
        plan, p0, p1 = self.call_fixture()
        model = prepare_position_oracle(plan, p0, p1)
        obs = observation(p1, 2, 24, "too few arguments to function call")
        review = {"diagnostic_id": "clang:1", "target": "node", "status": "INCORRECT",
                  "claims": {"count": {"status": "INCORRECT", "evidence": {"proven": True, "reference": "fixture"}}}}
        result = evaluate_attribution(model, p1, obs, [review])
        self.assertEqual(result["position_outcome"], "MATCH")
        self.assertEqual(result["semantic_outcome"], "PROVED_SEMANTIC_CONTRADICTION")
        different = observation(p1, 2, 24, "duplicate case value")
        result = evaluate_attribution(model, p1, different)
        self.assertEqual(result["position_outcome"], "UNKNOWN")
        self.assertEqual(result["quality_expectation_differences"], ["DIAGNOSTIC_CATEGORY_EXPECTATION_DIFFERENCE"])
        warning = observation(p1, 2, 24, "too few arguments to function call", severity="warning", returncode=0)
        self.assertEqual(evaluate_attribution(model, p1, warning)["standard_outcome"], "MINIMUM_DIAGNOSTIC_OBSERVED")
