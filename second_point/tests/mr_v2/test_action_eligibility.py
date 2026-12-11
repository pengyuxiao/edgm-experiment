from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr_v2.decision_context import verify_context
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Review, assess
from edgm_second.mr_v2.integration import inspect_observation, positions, prepare
from mr_v2.fixture_archive import ARCHIVE, ROOT

EVIDENCE = ROOT / "second_point/evidence/mr_v2_integration"
RUNTIME = ROOT / "src/csmithedge/csmith/runtime"


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        self.complete = ActionEvidence(
            "V2-01", "isolated-policy-test", Origin.NATIVE, preconditions=True, ast_identity=True,
            source_edit=True, standard_constraint=True, impact_reviewed=True,
            frozen_before_observation=True, independently_replayed=True,
            legal_control_accepted=True, diagnostics=Review.INDEPENDENTLY_REVIEWED,
            protocol_approved=True, online_feedback_reviewed=True, substantive_feedback_confirmed=True,
        )

    def test_action_blocked_per_missing_independent_gate(self):
        for field in ("preconditions", "ast_identity", "source_edit", "standard_constraint",
                      "impact_reviewed", "frozen_before_observation", "independently_replayed",
                      "legal_control_accepted", "protocol_approved"):
            with self.subTest(field=field):
                state = assess(replace(self.complete, **{field: False}))
                self.assertFalse(state["formal_experiment_eligible"])
                self.assertFalse(state["learning_feedback_eligible"])
                self.assertTrue(state["blockers"])

    def test_fixture_and_unknown_cannot_supply_learning(self):
        fixture = assess(replace(self.complete, origin=Origin.FIXTURE))
        self.assertTrue(fixture["fixture_validation"])
        self.assertFalse(fixture["formal_experiment_eligible"])
        unknown = assess(replace(self.complete, diagnostics=Review.UNKNOWN))
        self.assertFalse(unknown["formal_experiment_eligible"])
        self.assertFalse(unknown["positive_feedback_eligible"])

    def test_confirmed_substantive_evidence_only_controls_positive_path(self):
        outcome = assess(replace(self.complete, substantive_feedback_confirmed=False))
        self.assertTrue(outcome["formal_experiment_eligible"])
        self.assertTrue(outcome["learning_feedback_eligible"])
        self.assertFalse(outcome["positive_feedback_eligible"])

    def test_preprocessing_after_comment_is_rejected_even_when_macro_unused(self):
        with TemporaryDirectory() as temp:
            source = Path(temp) / "control.c"
            source.write_bytes(b"/* prefix */ #define UNUSED 1\n" +
                               (ARCHIVE / "MR04/control.c").read_bytes())
            result, variant = prepare("V2-02", source, RUNTIME, 52, source.with_name("variant.c"))
            self.assertIsNone(variant)
            self.assertEqual(result["reason"], "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED")

    def test_generic_nested_in_static_assert_requires_separate_proof(self):
        source = ROOT / "second_point/c11_standard_controls/generic.c"
        with TemporaryDirectory() as temp:
            site, = positions("V2-08", source, RUNTIME)
            result, variant = prepare("V2-08", source, RUNTIME, site["offset"], Path(temp) / "variant.c")
            self.assertIsNone(variant)
            self.assertEqual(result["reason"], "GENERIC_CONSUMER_CONSTRAINT_UNPROVED")

    def test_transported_context_must_match_verified_plan(self):
        packet = json.loads((EVIDENCE / "frozen_plan.json").read_bytes())["cases"][0]
        self.assertTrue(verify_context(packet["oracle"], packet["context"]))
        altered = {**packet["context"], "facts": {"bindings": {"forged": True}}}
        self.assertFalse(verify_context(packet["oracle"], altered))

    def test_receipt_refuses_the_same_name_with_changed_source_bytes(self):
        source = ARCHIVE / "MR04/control.c"
        with TemporaryDirectory() as temp:
            output = Path(temp) / "variant.c"
            plan, data = prepare("V2-02", source, RUNTIME, 39, output)
            output.write_bytes(data + b"\n")
            with self.assertRaisesRegex(ValueError, "OBSERVATION_SOURCE_BYTES_MISMATCH"):
                inspect_observation(plan, RUNTIME, data, {}, "gcc", {})
