import json
from pathlib import Path
import random
import tempfile
import unittest

from edgm_second.environment import load_config
from edgm_second.legal_semantic_features import LegalFeatureMock
from edgm_second.llm_provider import ChatProvider, DOUBLE, config_from_env
from edgm_second.offline_bandit import OfflineLinUCB, reward_components
from edgm_second.offline_evaluation import CONTROLS, evaluate_features, simulate


class OfflineBanditTests(unittest.TestCase):
    def test_known_reward_and_uncertainty(self):
        learner = OfflineLinUCB(2, alpha=0.5, seed=10)
        contexts = {"low": [1, 0], "high": [0, 1]}
        chooser = random.Random(10)
        wins = baseline = 0
        for _ in range(120):
            selected = learner.choose(contexts)
            wins += selected == "high"
            baseline += chooser.choice(list(contexts)) == "high"
            learner.update(contexts[selected], .8 if selected == "high" else .2)
        self.assertGreater(wins, baseline + 25)
        mean, uncertainty = learner.model.score_context([0, 1])
        self.assertGreater(mean, .7)
        self.assertLess(uncertainty, .2)

    def test_checkpoint_restores_ties_and_updates(self):
        learner = OfflineLinUCB(2, seed=33)
        contexts = {"left": [1, 0], "right": [0, 1]}
        learner.choose(contexts)
        learner.update([1, 1], .25)
        learner.update([1, 0], None)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            learner.save(path)
            restored = OfflineLinUCB.load(path)
            self.assertEqual(learner.model.snapshot(), restored.model.snapshot())
            self.assertEqual([learner.choose(contexts) for _ in range(20)],
                             [restored.choose(contexts) for _ in range(20)])
            invalid = json.loads(path.read_text())
            invalid["A"][0][1] = 100
            path.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                OfflineLinUCB.load(path)

    def test_reward_math_and_independent_identity(self):
        kwargs = dict(parse_ok=True, prior_visits=3, agreeing=2, observations=3)
        score = reward_components("CONFIRMED_DEFECT", **kwargs, defect_id="id")
        self.assertEqual(score["D"], 1)
        self.assertEqual(score["N"], .5)
        self.assertAlmostEqual(score["E"], 2/3)
        self.assertAlmostEqual(score["reward"], .825)
        repeated = reward_components("CONFIRMED_DEFECT", **kwargs, defect_id="id", seen_defects={"id"})
        self.assertEqual(repeated["D"], 0)
        self.assertAlmostEqual(repeated["reward"], .225)
        for state in ("UNKNOWN", "MISMATCH"):
            self.assertIsNone(reward_components(state, **kwargs)["reward"])
        self.assertIsNone(reward_components("MATCH", **{**kwargs, "parse_ok": False})["reward"])
        with self.assertRaises(ValueError):
            reward_components("CONFIRMED_DEFECT", **kwargs)


class LegalFeatureTests(unittest.TestCase):
    def test_api_wire_schema_with_injected_transport(self):
        mock = LegalFeatureMock()
        payload = {"witnesses": {"w0": {"relation": "nested_switch"}}}
        configuration = config_from_env({"LLM_BASE_URL": "https://provider.example",
                                        "LLM_MODEL": "fixture", "LLM_API_KEY": "test-token",
                                        "LLM_OUTPUT_MODE": "json_schema"})

        def transport(url, body, key, timeout):
            self.assertEqual(url, "https://provider.example/chat/completions")
            request = json.loads(body)
            self.assertEqual(request["response_format"]["json_schema"]["schema"],
                             mock.contract.output_schema())
            return json.dumps({"choices": [{"finish_reason": "stop", "message": {
                "content": mock.generate(payload)["content"]}}]})

        provider = ChatProvider(configuration, "test-token", transport=transport,
                                evidence_kind=DOUBLE, contract=mock.contract)
        self.assertEqual(provider.contract.validate(provider.generate(payload)["content"],
                                                  payload)["status"], "VALID")

    def test_frozen_references_mock_cache_and_repeat(self):
        with tempfile.TemporaryDirectory() as temp:
            report, vectors = evaluate_features(LegalFeatureMock(), Path(temp), load_config()["runtime"])
            self.assertEqual(set(vectors), set(CONTROLS))
            self.assertEqual(report["requests"], 16)
            self.assertEqual(report["hits"], 8)
            self.assertTrue(all(r["matched_fields"] == 6 and r["independent_repeat_equal"]
                                and r["cache_replay"] for r in report["rows"]))
            self.assertEqual(simulate(vectors, 100), simulate(vectors, 100))

    def test_reject_forged_json_and_abstain(self):
        provider = LegalFeatureMock()
        payload = dict(witnesses={"w0": {"relation": "nested_switch"}})
        result = json.loads(provider.generate(payload)["content"])
        result["nested_switch"]["witness"] = "outside"
        with self.assertRaises(ValueError):
            provider.contract.validate(json.dumps(result), payload)
        result["nested_switch"] = dict(value=None, witness=None)
        self.assertEqual(provider.contract.validate(json.dumps(result), payload)["status"], "MISSING")
        with self.assertRaises(ValueError):
            provider.contract.validate('{"nested_switch": 1, "nested_switch": 2}', payload)
