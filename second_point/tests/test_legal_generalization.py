import json
from pathlib import Path
import tempfile
import unittest

from edgm_second.environment import load_config
from edgm_second.legal_generalization import (MODEL, ablate, choose_sources, estimate_cost,
                                               inputs, request_plan)
from edgm_second.legal_generalization_features import HighContract, high_reference, high_score


class HeldOutLegalTests(unittest.TestCase):
    def test_panel_selection_is_fixed_one_source_per_seed(self):
        rows = list(choose_sources())
        self.assertEqual(rows, list(choose_sources()))
        self.assertEqual(len(rows), 100)
        self.assertEqual(len({r["seed"] for r in rows if r["seed"] is not None}), 92)
        self.assertEqual(len({r["sha256"] for r in rows}), 100)

    def test_two_suites_share_fixed_request_slots(self):
        panel = dict(rows=[dict(id="a"), dict(id="b")], repeat=["b"])
        plan = list(request_plan(panel))
        self.assertEqual(set(plan), {("a", "basic", 1), ("a", "high", 1),
                                    ("b", "basic", 1), ("b", "basic", 2),
                                    ("b", "high", 1), ("b", "high", 2)})
        self.assertEqual(len(plan), 6)

    def test_reference_anchors_resolve_cross_statement_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "control.c"
            source = "int f(int x) { x = 0; return x; }\n"
            path.write_text(source)
            ast = high_reference(path, load_config()["runtime"])
        self.assertEqual(ast["reference"]["binding_scope"]["label"], "parameter")
        self.assertEqual(ast["reference"]["declared_type_family"]["label"], "integer")
        pair = ast["reference"]["cross_statement_binding"]
        self.assertEqual(pair["label"], "same_declaration")
        self.assertEqual(pair["declaration_offsets"], [source.index("x"), source.index("x")])
        row = dict(provenance=dict(sha256="hash"), basic={}, high=ast)
        query = inputs(row, source)["high"]
        self.assertNotIn("reference", query)
        self.assertNotIn("reference_evidence", query)
        answer = HighContract.decode(json.dumps(ast["reference"]))
        self.assertIsNotNone(high_score(answer, ast["reference"])["vector"])
        answer["cross_statement_binding"]["declaration_offsets"] = [0, 0]
        self.assertIsNone(high_score(answer, ast["reference"])["vector"])
        answer["cross_statement_binding"] = dict(label="unknown", declaration_offsets=[])
        self.assertIsNone(high_score(answer, ast["reference"])["vector"])

    def test_ablation_requires_real_common_pool_and_never_updates(self):
        rows = {"a": dict(high=dict(surface=[0, 0], reference={}), provenance={"stratum": "x"}),
                "b": dict(high=dict(surface=[1, 0], reference={}), provenance={"stratum": "y"})}
        self.assertIsNone(ablate(rows, {}, 7)["common_panel"])
        common = {"a": {"basic": [1.0], "high": [1.0]}, "b": {"basic": [0.0], "high": [1.0]}}
        result = ablate(rows, common, 7)
        self.assertEqual(len(result["common_panel"]), 4)
        self.assertTrue(all(value["updates"] == 0 for value in result["common_panel"].values()))
        self.assertIsNone(result["policy_value"])

    def test_cost_requires_verified_complete_usage(self):
        provider = dict(base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        usage = {"prompt_tokens": {"complete": True, "observed": 1000},
                 "completion_tokens": {"complete": True, "observed": 1000}}
        call = dict(returned_model=MODEL, usage=dict(prompt_tokens=1000))
        self.assertEqual(estimate_cost(provider, usage, [call])["usd"], "0.001377")
        usage["prompt_tokens"]["complete"] = False
        self.assertNotIn("usd", estimate_cost(provider, usage, [call]))
