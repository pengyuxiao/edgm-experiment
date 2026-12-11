from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Purpose, Review, assess_phases
from edgm_second.mr_v2.frozen_features import encode_archive
from edgm_second.mr_v2.integration import prepare, verify
from edgm_second.mr_v2.legal_augmentation import augment_bound_assertion
from edgm_second.source_edit import digest
from mr_v2.fixture_archive import ROOT

RUNTIME = ROOT / "src/csmithedge/csmith/runtime"
BASE = ROOT / "second_point/evidence"
FINAL = BASE / "mr_v2_finalization"


class FinalizationTests(unittest.TestCase):
    def setUp(self):
        self.candidate = ActionEvidence(
            "V2-07", "policy-test", Origin.STRUCTURE_AUGMENTED, preconditions=True, ast_identity=True,
            source_edit=True, standard_constraint=True, frozen_before_observation=True,
            independently_replayed=True, legal_control_accepted=True, protocol_approved=True)

    def test_no_post_observation_requirement_for_pre_observation_entry(self):
        row = assess_phases(self.candidate, purpose=Purpose.PROSPECTIVE, impact_scope_verified=True)
        self.assertTrue(row["formal_entry_ready"])
        self.assertFalse(row["learning_feedback_ready"])

    def test_unknown_does_not_invalidate_static_oracle_or_produce_feedback(self):
        record = replace(self.candidate, diagnostics=Review.UNKNOWN, online_feedback_reviewed=True)
        row = assess_phases(record, purpose=Purpose.PROSPECTIVE, impact_scope_verified=True)
        self.assertTrue(row["sealed_oracle_replayed"])
        self.assertFalse(row["learning_feedback_ready"])
        self.assertFalse(row["positive_feedback_ready"])

    def test_replayed_or_fixture_actions_do_not_get_prospective_entry(self):
        for p in (Purpose.HISTORICAL_REPLAY, Purpose.FIXTURE_VALIDATION):
            row = assess_phases(self.candidate, purpose=p, impact_scope_verified=True)
            self.assertIn("NONPROSPECTIVE_ACTION", row["entry_blockers"])
        row = assess_phases(replace(self.candidate, origin=Origin.FIXTURE),
                            purpose=Purpose.PROSPECTIVE, impact_scope_verified=True)
        self.assertFalse(row["formal_entry_ready"])

    def test_the_three_seed_bound_p0s_rebuild_and_bind_original_declarations(self):
        plan = json.loads((FINAL/"plan.json").read_bytes())
        artifact = json.loads((FINAL/"pre_observation_oracles.json").read_bytes())
        for item, record in zip(plan["cases"], artifact["oracles"], strict=True):
            with self.subTest(seed=item["seed_id"]):
                p0 = augment_bound_assertion(item["source"], RUNTIME, item["source_sha256"])
                self.assertEqual(p0.data, Path(item["p0"]).read_bytes())
                oracle = record["oracle"]
                _, p1 = prepare("V2-07", item["p0"], RUNTIME, item["new_relation_offset"], oracle["variant"],
                                runtime_header_sha256=plan["runtime_header_sha256"])
                self.assertTrue(verify(oracle, RUNTIME, p1))
                self.assertEqual(oracle["bindings"]["sizeof_operand_declaration"]["offset"],
                                 item["source_declaration"]["offset"])
                self.assertTrue(item["source_declaration"]["prior_reference_offsets"])
                self.assertTrue(p1.startswith(Path(item["source"]).read_bytes()))

    def test_legal_array_size_expression_remains_out_of_scope(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.c"
            prefix = "static int xs[2]; enum {size=sizeof(xs)};\n"
            path.write_text(prefix + '_Static_assert(size, "ok");\n')
            result, variant = prepare("V2-07", path, RUNTIME, len(prefix), path.with_name("p1.c"))
            self.assertIsNone(variant)
            self.assertEqual(result["reason"], "SCALAR_SIZEOF_VALUE_UNPROVED")

    def test_feature_projection_is_bound_and_has_no_outcomes(self):
        p = BASE / "stage9a5"
        first = json.loads((p/"selection.json").read_bytes())["actions"][0]
        witness = json.loads((p/"actions"/first["id"]/"Oracle.json").read_bytes())
        row = encode_archive(first, witness)
        self.assertFalse(row["eligible_for_training"])
        self.assertNotIn("reward", row)
        with self.assertRaisesRegex(ValueError, "FEATURE_SOURCE_OR_WITNESS_MISMATCH"):
            encode_archive({**first, "sha256": digest(b"not the original source")}, witness)
