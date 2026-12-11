from dataclasses import replace
import unittest

from edgm_second.diagnostic_evaluation import evaluate
from edgm_second.diagnostic_parser import parse
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Purpose, assess_automatic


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
