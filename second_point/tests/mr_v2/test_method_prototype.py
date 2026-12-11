import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.mr_v2.advisory import SCHEMA, accept, replay, request
from edgm_second.mr_v2.integration import canonical, prepare, verify
from edgm_second.mr_v2.native import Snapshot
from edgm_second.mr_v2.position_attribution import sizeof_operand_model
from edgm_second.mr_v2.simulation import hidden_outcomes, pool, run
from edgm_second.source_edit import digest
from mr_v2.fixture_archive import ARCHIVE, ROOT

RUNTIME = ROOT / "src/csmithedge/csmith/runtime"
METHOD = ROOT / "second_point/evidence/mr_v2_method"


class MethodPrototypeTests(unittest.TestCase):
    def test_runtime_include_requires_opt_in_and_real_header_resolution(self):
        sha = digest((RUNTIME / "csmith.h").read_bytes())
        with TemporaryDirectory() as tmp:
            p0 = Path(tmp) / "control.c"
            original = b'#include "csmith.h"\n' + (ARCHIVE / "MR04/control.c").read_bytes()
            p0.write_bytes(original)
            offset = original.index(b"*p;}")
            rejected, variant = prepare("V2-02", p0, RUNTIME, offset, p0.with_name("variant.c"))
            self.assertIsNone(variant)
            self.assertEqual(rejected["reason"], "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED")
            oracle, variant = prepare("V2-02", p0, RUNTIME, offset, p0.with_name("variant.c"),
                                      runtime_header_sha256=sha)
            self.assertIsNotNone(variant, oracle)
            self.assertTrue(verify(oracle, RUNTIME, variant))
            (Path(tmp) / "csmith.h").write_text("/* wrong header */")
            self.assertFalse(verify(oracle, RUNTIME, variant))

    def test_runtime_opt_in_does_not_accept_other_preprocessor_forms(self):
        sha = digest((RUNTIME / "csmith.h").read_bytes())
        with TemporaryDirectory() as tmp:
            p0 = Path(tmp) / "control.c"
            p0.write_text('#include "csmith.h"\n#define EXTRA 1\nint x;\n')
            with self.assertRaisesRegex(ValueError, "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED"):
                Snapshot(p0, RUNTIME, runtime_header_sha256=sha)

    def test_admitted_augmentation_rebuilds_three_independent_plans(self):
        file = METHOD / "augmentation_results.json"
        evidence = json.loads(file.read_bytes())
        seal = json.loads((METHOD / "oracle_seal.json").read_bytes())
        self.assertEqual(digest(file.read_bytes()), seal["augmented_oracles_sha256"])
        self.assertEqual(len(seal["sealed_actions"]), 3)
        for row in evidence["results"]:
            plan = row["oracle"]
            a = plan["action"]
            rebuilt, variant = prepare(a["rule_id"], a["source"], RUNTIME, a["offset"], plan["variant"],
                                       runtime_header_sha256=plan["preprocessing"]["runtime_header_sha256"])
            self.assertEqual(canonical(rebuilt), canonical(plan))
            self.assertTrue(verify(plan, RUNTIME, variant))
            self.assertFalse(row["qualification"]["formal_experiment_eligible"])
            self.assertFalse(Path(plan["variant"]).exists())
            if a["rule_id"] == "V2-06":
                point = sizeof_operand_model(plan, RUNTIME, variant)["point"]
                self.assertTrue(variant[point["offset"]:].startswith(b"("))
                self.assertNotIn(point["offset"], {x["offset"] for x in plan["view"]["targets"][0]["anchors"]})

    def test_advisory_cache_replay_and_forged_identity_rejection(self):
        packet = pool()[0]
        req = request(packet, model="mock", mode="SIMULATED")
        response = {"identity": req["identity"], "model": "mock", "schema": SCHEMA,
                    "fact_refs": ["dependency"], "explanation": "simulated", "prior": .5}
        raw = canonical(response)
        cached = accept(req, packet, raw)
        self.assertTrue(replay(req, packet, raw, cached))
        self.assertFalse(cached["bound"]["eligible_for_oracle_or_reward"])
        altered = {**req["identity"], "position_id": -1}
        with self.assertRaisesRegex(ValueError, "IDENTITY_MISMATCH"):
            accept({**req, "identity": altered}, packet, canonical({**response, "identity": altered}))
        with self.assertRaisesRegex(ValueError, "DUPLICATE_ADVISORY_KEY"):
            accept(req, packet, b'{"duplicate":1,"duplicate":2}')

    def test_context_changes_the_live_scoring_path_without_real_feedback(self):
        schema = {"schema_version": "counterfactual", "dimension": 2}
        one = SimpleNamespace(action_id="x", semantic_context_signature="x")
        two = SimpleNamespace(action_id="y", semantic_context_signature="y")
        choices = []
        for features in ({"x": [1, 0], "y": [0, 1]}, {"x": [0, 1], "y": [1, 0]}):
            agent = LinUCB(1, features, schema, "counterfactual", evidence_kind=SYNTHETIC, theta_prior=[.9, .1])
            choices.append(agent.choose([one, two]).action_id)
        self.assertEqual(choices, ["x", "y"])

    def test_simulation_replays_and_rejects_real_context(self):
        rows = pool()
        outcomes = hidden_outcomes(rows, "context_linked", 1101)
        params = dict(seed=1101, budget=8, scenario="context_linked", ts=None)
        result = run("linucb", rows, outcomes, **params)
        self.assertEqual(canonical(result), canonical(run("linucb", rows, outcomes, **params)))
        self.assertEqual(result["final_state"]["model_update_count"], 8)
        denied = {r["action_id"] for r in rows if not r["simulation_available"]}
        self.assertTrue(denied.isdisjoint(t["action_id"] for t in result["trace"]))
        with self.assertRaisesRegex(ValueError, "SIMULATED_ACTIONS_REQUIRED"):
            run("random", [{**rows[0], "seed_id": "PRODUCTION"}, *rows[1:]], outcomes, **params)
