import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.mr_v2.decision_context import bind_assistance, context_packet
from edgm_second.mr_v2.integration import inspect_observation, positions, prepare, verify
from edgm_second.source_edit import digest
from mr_v2.fixture_archive import ARCHIVE, ROOT

EVIDENCE = ROOT / "second_point/evidence/mr_v2_integration"
RUNTIME = ROOT / "src/csmithedge/csmith/runtime"


def load(path):
    return json.loads(Path(path).read_bytes())


class SourceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load(EVIDENCE / "frozen_plan.json")
        cls.plans = {c["oracle"]["action"]["rule_id"]: c["oracle"] for c in cls.bundle["cases"]}
        model = load(ARCHIVE / "target_profile.json")
        cls.target = {"profile": model["profile"], "current_identity": model["identity"],
                      "bound_identity": model["identity"]}

    def test_eight_source_bound_proofs_replay_without_receipts(self):
        self.assertEqual(len(self.plans), 8)
        barrier = load(EVIDENCE / "pre_execution.json")
        self.assertEqual(barrier["frozen_plan_sha256"], digest((EVIDENCE / "frozen_plan.json").read_bytes()))
        for mr, oracle in self.plans.items():
            with self.subTest(mr=mr):
                variant = Path(oracle["variant"]).read_bytes()
                self.assertTrue(verify(oracle, RUNTIME, variant, target=self.target))
                self.assertFalse(oracle["formal_execution_eligible"])
                self.assertFalse(oracle["reward_eligible"])
                self.assertTrue(oracle["view"]["targets"])

    def test_native_engineering_array_replay_uses_same_frozen_declaration(self):
        previous = load(ROOT / "second_point/evidence/stage9a5/actions/f6788fd960cf467aae35/Oracle.json")
        with TemporaryDirectory() as tmp:
            plan, variant = prepare("V2-01", previous["source"], RUNTIME, previous["declaration_offset"],
                                    Path(tmp) / "derived.c")
            self.assertIsNotNone(variant, plan)
            self.assertEqual(plan["action"]["source_sha256"], previous["source_sha256"])
            self.assertEqual(digest(variant), previous["p1_sha256"])

    def test_replay_refuses_altered_prediction_or_variant(self):
        plan = self.plans["V2-08"]
        data = Path(plan["variant"]).read_bytes()
        self.assertFalse(verify(plan, RUNTIME, data + b"\n", target=self.target))
        altered = {**plan, "view": {"category": "unknown", "targets": []}}
        self.assertFalse(verify(altered, RUNTIME, data, target=self.target))

    def test_valid_rule_is_not_source_permission_and_macro_refuses(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "original.c"
            path.write_text("#define CAST int\nint f(void){return _Generic((CAST)0, int:1);}\n")
            plan, data = prepare("V2-08", path, RUNTIME, 0, path.with_name("variant.c"))
            self.assertIsNone(data)
            self.assertEqual(plan["status"], "UNKNOWN")
            self.assertEqual(plan["reason"], "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED")
            plan, data = prepare("V2-08", path, RUNTIME, 0, path)
            self.assertIsNone(data)
            self.assertEqual(plan["reason"], "OUTPUT_MUST_BE_SEPARATE")

    def test_extra_pointer_use_blocks_source_rewrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "local.c"
            path.write_text("int g(void){int thing=4; int *p=&thing; int *alias=p; return *p;}\n")
            a = path.read_bytes().index(b"*p;}")
            result, data = prepare("V2-02", path, RUNTIME, a, path.with_name("out.c"))
            self.assertIsNone(data)
            self.assertEqual(result["reason"], "POINTER_HAS_OTHER_USES")

    def test_names_and_values_come_from_input_and_context_has_no_source_identity(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "renamed.c"
            path.write_text("int g(void){int item=8; int *ptr=&item; return *ptr;}\n")
            a = path.read_bytes().index(b"*ptr;}")
            plan, data = prepare("V2-02", path, RUNTIME, a, path.with_name("variant.c"))
            self.assertIn(b"int ptr=item", data)
            self.assertIn(b"return *ptr", data)
            new = context_packet(plan)
            old = context_packet(self.plans["V2-02"])
            self.assertNotEqual(new["context_sha256"], old["context_sha256"])
            self.assertEqual(new["semantic_context_signature"], old["semantic_context_signature"])

    def test_bound_width_refuses_model_drift(self):
        plan = self.plans["V2-05"]
        identity = {**self.target["current_identity"], "flags": ["-std=c99"]}
        target = {**self.target, "current_identity": identity}
        self.assertFalse(verify(plan, RUNTIME, Path(plan["variant"]).read_bytes(), target=target))

    def test_context_transport_and_advisory_grounding(self):
        one = context_packet(self.plans["V2-03"])
        two = context_packet(self.plans["V2-04"])
        candidates = [SimpleNamespace(**x) for x in (one, two)]
        agent = LinUCB(7, {x.action_id: [1.0] for x in candidates},
                       {"schema_version": "transport-test", "dimension": 1}, "test",
                       evidence_kind=SYNTHETIC)
        chosen = agent.choose(candidates)
        self.assertIn(chosen, candidates)
        self.assertEqual(agent.model.update_count, 0)
        proposal = {"action_id": one["action_id"], "context_sha256": one["context_sha256"],
                    "fact_refs": ["types_before", "bindings"], "explanation": "Review argument type",
                    "prior": 0.25}
        self.assertFalse(bind_assistance(one, proposal)["eligible_for_oracle_or_reward"])
        with self.assertRaisesRegex(ValueError, "UNBOUND_ADVISORY_OUTPUT"):
            bind_assistance(two, proposal)
        with self.assertRaisesRegex(ValueError, "UNBOUND_ADVISORY_OUTPUT"):
            bind_assistance(one, {**proposal, "fact_refs": ["compiler_output"]})

    def test_real_saved_receipts_keep_categories_positions_and_content_separate(self):
        rows = load(EVIDENCE / "observations.json")
        for row in rows:
            if row["role"] != "variant":
                continue
            oracle = self.plans[row["mr"]]
            driver = self.bundle["drivers"][row["compiler"]]
            with self.subTest(mr=row["mr"], compiler=row["compiler"]):
                replay = inspect_observation(oracle, RUNTIME, Path(oracle["variant"]).read_bytes(),
                                             row["process"], row["compiler"], driver, target=self.target)
                self.assertEqual(replay["comparison"], row["comparison"])
                self.assertEqual(replay["content"], row["content"])
                self.assertFalse(replay["reward_eligible"])
        self.assertEqual(len(rows), 32)

    def test_positions_preserve_semantic_role(self):
        plan = self.plans["V2-03"]
        self.assertIn({"offset": plan["action"]["offset"], "role": "fixed_record_argument"},
                      positions("V2-03", plan["action"]["source"], RUNTIME))
