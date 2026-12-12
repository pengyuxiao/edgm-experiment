from dataclasses import replace
import unittest

from edgm_second.diagnostic_evaluation import evaluate
from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_parser import parse
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Purpose, assess_automatic
from edgm_second.source_edit import digest


class AutomaticEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.path = "/tmp/edgm-automatic-fixture.c"
        self.source = b"abcdefg\n"
        self.view = {"category": "nonconstant_static_assert", "targets": [{
            "category": "nonconstant_static_assert", "target_id": "T",
            "expression": {"start_offset": 0, "end_offset": 7},
            "anchors": [{"file": self.path, "offset": 2, "line": 1, "role": "operand"}],
        }]}

    def parse(self, message, *, column=3, severity="error", returncode=1):
        text = f"{self.path}:1:{column}: {severity}: {message}" if message else ""
        return parse({"status": "nonzero" if returncode else "ok", "returncode": returncode, "stderr": text},
                     "gcc", "15.1.0", "SYNTHETIC", sources={self.path: self.source},
                     rule_set="stage7a-c11-v1")

    def test_clean_match_no_signoff_and_content_difference(self):
        obs = self.parse("expression in static assertion is not constant")
        result = evaluate(self.view, obs, [{"diagnostic_id": "gcc:1", "status": "CORRECT"}])
        self.assertEqual(result["status"], "MATCH")
        self.assertFalse(result["manual_review_required_for_result"])
        result = evaluate(self.view, obs, [{"diagnostic_id": "gcc:1", "status": "INCORRECT"}])
        self.assertEqual((result["status"], result["strict_status"]), ("MISMATCH", "NORMAL"))
        self.assertFalse(result["positive_feedback_eligible"])

    def test_unknown_and_normative_diagnostic_are_independent(self):
        obs = self.parse("unsupported diagnostic")
        result = evaluate(self.view, obs)
        self.assertEqual((result["status"], result["standard_diagnostic_obligation"]),
                         ("UNKNOWN", "MINIMUM_DIAGNOSTIC_OBSERVED"))
        obs = self.parse("", returncode=0)
        result = evaluate(self.view, obs)
        self.assertEqual((result["status"], result["standard_diagnostic_obligation"]), ("MISMATCH", "UNKNOWN"))
        obs = self.parse("valid warning header", severity="warning", returncode=0)
        result = evaluate(self.view, obs)
        self.assertEqual((result["status"], result["standard_diagnostic_obligation"]),
                         ("MISMATCH", "MINIMUM_DIAGNOSTIC_OBSERVED"))
        self.assertEqual(evaluate(self.view, self.parse(""))["status"], "UNKNOWN")

    def test_strict_dimensions_survive_content_abstention(self):
        observation = self.parse("expression in static assertion is not constant")
        diagnostic, = observation["diagnostics"]
        evidence = {"path": self.path, "source_sha256": digest(self.source),
                    "targets": self.view["targets"]}
        for facts, content, overall in (
            ({}, "NOT_MODELED", "MATCH"),
            ({"assertion_not_ice": {"expected": True}}, "UNKNOWN", "UNKNOWN"),
            ({"assertion_not_ice": {"expected": False, "proven": True, "reference": "test proof"}},
             "INCORRECT", "MISMATCH"),
        ):
            with self.subTest(content=content):
                review = review_bound(diagnostic, {**evidence, "facts": facts}, self.source,
                                      distinguish_unmodeled=True)
                result = evaluate(self.view, observation, [
                    {"diagnostic_id": diagnostic["diagnostic_id"], **review}])
                self.assertEqual(result["status"], overall)
                self.assertEqual(result["dimensions"], {
                    "error_fatal_presence": "OBSERVED", "category": "MATCH", "exact_position": "MATCH",
                    "category_and_position_contract": "MATCH", "content": content})

    def test_category_and_coordinates_are_independent(self):
        bad_category = self.parse("duplicate case value")
        bad_anchor = self.parse("expression in static assertion is not constant", column=4)
        for observation, category, position in ((bad_category, "MISMATCH", "MATCH"),
                                                 (bad_anchor, "MATCH", "MISMATCH")):
            result = evaluate(self.view, observation)
            self.assertEqual(result["status"], "MISMATCH")
            self.assertEqual((result["dimensions"]["category"], result["dimensions"]["exact_position"]),
                             (category, position))
        result = evaluate(self.view, self.parse("unrecognized diagnostic"))
        self.assertEqual((result["dimensions"]["category"], result["dimensions"]["exact_position"]),
                         ("UNKNOWN", "MATCH"))
        result = evaluate(self.view, self.parse("duplicate case value"), oracle_valid=False)
        self.assertEqual((result["status"], result["standard_diagnostic_obligation"]), ("UNKNOWN", "UNKNOWN"))

    def test_numeric_content_and_category_lexicon(self):
        path = self.path
        def parse_new(message):
            return parse({"status": "nonzero", "returncode": 1, "stderr": f"{path}:1:3: error: {message}"},
                         "clang", "22.1.0", "SYNTHETIC", sources={path: self.source},
                         rule_set="c11-diagnostic-quality-v2")["diagnostics"][0]

        tests = (
            ("too few arguments to function call, expected 4, have 2",
             "required_parameter_count", 4, "CORRECT"),
            ("too few arguments to function call, expected 5, have 2",
             "required_parameter_count", 4, "INCORRECT"),
            ("too few arguments to function 'compute'",
             "required_parameter_count", 4, "NOT_EXPRESSED"),
            ("too few arguments to function 'compute'; expected 4, have 3",
             "supplied_argument_count", 2, "INCORRECT"),
            ("duplicate case value '-7'", "repeated_case_value", -7, "CORRECT"),
            ("duplicate case value '-9'", "repeated_case_value", -7, "INCORRECT"),
            ("duplicate case value", "repeated_case_value", -7, "NOT_EXPRESSED"),
        )
        for message, key, expected, verdict in tests:
            evidence = {"path": path, "source_sha256": digest(self.source), "targets": self.view["targets"],
                        "facts": {key: {"expected": expected, "proven": True, "reference": "static fixture"}}}
            review = review_bound(parse_new(message), evidence, self.source, distinguish_unmodeled=True)
            self.assertEqual(review["claims"][key]["status"], verdict)
        array = parse_new("redeclaration of 'cells' with a different type: 'long[8]' vs 'long[7]'")
        scalar = parse_new("redeclaration of 'item' with a different type: 'int' vs 'long'")
        self.assertEqual(array["diagnostic_category"], "conflicting_array_declarations")
        self.assertEqual(scalar["diagnostic_category"], "unknown")
        evidence = {"path": path, "source_sha256": digest(self.source), "targets": self.view["targets"],
                    "facts": {"parameter_index": {"expected": 2, "proven": True, "reference": "static fixture"}}}
        recognized_fact = parse_new("parameter position is 2")
        self.assertEqual(recognized_fact["diagnostic_category"], "unknown")
        self.assertEqual(review_bound(recognized_fact, evidence, self.source,
                                      distinguish_unmodeled=True)["status"], "CORRECT")
        review = review_bound(scalar, evidence, self.source, distinguish_unmodeled=True)
        self.assertEqual((review["status"], review["reason"]), ("UNKNOWN", "UNRECOGNIZED_WORDING"))

    def test_disposition_has_no_manual_or_reward_gate_for_matches(self):
        obs = self.parse("expression in static assertion is not constant")
        result = {"action_id": "X", **evaluate(self.view, obs)}
        evidence = ActionEvidence("V2-07", "X", Origin.NATIVE)
        disposition = assess_automatic(evidence, purpose=Purpose.HISTORICAL_REPLAY, result=result)
        self.assertEqual(disposition["automatic_disposition"], "RECORD_AUTOMATICALLY")
        self.assertFalse(disposition["entry_ready"])
        self.assertFalse(disposition["positive_feedback_ready"])
        with self.assertRaisesRegex(ValueError, "ACTION_UNBOUND"):
            assess_automatic(replace(evidence, action_id="Y"), purpose=Purpose.HISTORICAL_REPLAY, result=result)

    def test_pre_entry_needs_static_proof_and_protocol_but_no_diagnostic(self):
        e = ActionEvidence("V2-07", "X", Origin.NATIVE, preconditions=True, ast_identity=True,
                           source_edit=True, standard_constraint=True, frozen_before_observation=True,
                           independently_replayed=True, legal_control_accepted=True)
        missing = assess_automatic(e, purpose=Purpose.PROSPECTIVE, impact_scope_verified=True)
        self.assertEqual(missing["entry_blockers"], ["FORMAL_PROTOCOL_NOT_APPROVED"])
        ready = assess_automatic(replace(e, protocol_approved=True), purpose=Purpose.PROSPECTIVE,
                                 impact_scope_verified=True)
        self.assertTrue(ready["entry_ready"])


if __name__ == "__main__":
    unittest.main()
