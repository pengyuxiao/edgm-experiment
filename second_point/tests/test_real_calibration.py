import json
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import unittest

from edgm_second.clang23_calibration import evaluate_receipt
from edgm_second.environment import PROJECT
from edgm_second.llm_provider import ChatProvider, DOUBLE, config_from_env
from edgm_second.real_feature_audit import (FeatureAuditContract, call, comparison_metrics, decision_vector,
                                            evidence_issues, progress, reference_output,
                                            score, usage_summary)
from edgm_second.offline_bandit import OfflineLinUCB
from edgm_second.legal_semantic_features import FIELDS

PANEL = PROJECT / "evidence/clang23_real_calibration"


class FixedCalibrationTests(unittest.TestCase):
    def test_saved_calibration_dimensions_and_fail_closed(self):
        saved = json.loads((PANEL / "calibration.json").read_text())
        records = {r["id"]: r["evaluation"] for r in saved["new_clang23"]}
        self.assertEqual(records[1]["assessed_facts"]["formal_type"], "MATCH")
        self.assertEqual(records[1]["content"], "UNKNOWN")
        self.assertEqual(records[1]["errors"][0]["notes"][0]["column"], 20)
        self.assertEqual(records[2]["content"], "MATCH")
        self.assertEqual(records[3]["capture"], "NO_ERROR_OBSERVED")
        self.assertEqual(records[4]["warnings"][0]["severity"], "warning")
        self.assertEqual(records[5]["location"], "MISMATCH")
        self.assertEqual(records[6]["errors"][0]["severity"], "fatal error")
        self.assertFalse(records[6]["errors"][0]["exact"])
        self.assertEqual(saved["archived_gcc_duplicate_control"]["duplicate_errors"], 1)
        self.assertEqual(saved["failed_capture_control"]["evaluation"]["capture"], "CAPTURE_FAILED")

    def test_unparsed_text_not_classified_as_missing_error(self):
        result = evaluate_receipt(
            dict(status="nonzero", returncode=1, stderr="format changed error occurred"),
            "clang", "23.1.8", str(Path("/tmp/input.c")), b"int i;\n", {})
        self.assertEqual(result["capture"], "UNKNOWN_CAPTURE")
        self.assertEqual(result["category"], "UNKNOWN")
        self.assertEqual(len(result["unparsed"]), 1)


class FeatureMetricTests(unittest.TestCase):
    def test_valid_schema_wrong_facts_unsupported_and_unknown(self):
        reference = dict.fromkeys(FIELDS, False)
        result = dict(features={**reference, FIELDS[0]: True}, claims=[
            {"witness": "known", "type": "long", "binding_offset": 7, "scope": None},
            {"witness": "unknown", "type": "int", "binding_offset": None, "scope": None},
        ])
        metrics = score(result, reference, {"known": {"type": "int", "binding_offset": 7, "scope": "file"}})
        self.assertEqual(metrics["axes"]["semantic"]["incorrect"], 1)
        self.assertEqual(metrics["axes"]["type"]["incorrect"], 1)
        self.assertEqual(metrics["axes"]["type"]["unsupported"], 1)
        self.assertEqual(metrics["axes"]["binding_offset"]["correct"], 1)
        self.assertEqual(metrics["axes"]["scope"]["unexpressed"], 1)
        self.assertEqual(metrics["unsupported_witnesses"], 1)

    def test_timeout_temperature_and_token_settings(self):
        cfg = config_from_env({"LLM_TIMEOUT_SECONDS": "12.5", "LLM_TEMPERATURE": "omit",
                               "LLM_MAX_OUTPUT_TOKENS": "1200"})
        self.assertEqual(cfg["timeout_seconds"], 12.5)
        self.assertIsNone(cfg["temperature"])
        self.assertEqual(cfg["max_tokens"], 1200)
        for invalid in ("0", "nan", "-1"):
            with self.assertRaises(ValueError):
                config_from_env({"LLM_TIMEOUT_SECONDS": invalid})

    def test_audit_contract_through_chat_wire_adapter(self):
        config = config_from_env({"LLM_BASE_URL": "https://provider.example/v1",
                                  "LLM_MODEL": "fixture", "LLM_API_KEY": "placeholder",
                                  "LLM_TIMEOUT_SECONDS": "12", "LLM_TEMPERATURE": "omit",
                                  "LLM_OUTPUT_MODE": "json_schema", "LLM_ENABLE_THINKING": "false"})
        expected = dict(features=dict.fromkeys(FIELDS, False), claims=[])
        wire_output = dict(features=dict.fromkeys(FIELDS, "absent"), claims=[])

        def transport(url, body, key, timeout):
            request = json.loads(body)
            self.assertEqual(url, "https://provider.example/v1/chat/completions")
            self.assertNotIn("temperature", request)
            self.assertEqual(timeout, 12)
            self.assertIs(request["enable_thinking"], False)
            self.assertEqual(request["response_format"]["json_schema"]["schema"],
                             FeatureAuditContract.output_schema())
            return json.dumps({"model": "fixture", "choices": [{"finish_reason": "stop",
                               "message": {"content": json.dumps(wire_output)}}]})

        provider = ChatProvider(config, "placeholder", contract=FeatureAuditContract(),
                                evidence_kind=DOUBLE, transport=transport)
        self.assertEqual(call(provider, {"witnesses": {}})["output"], expected)

    def test_usage_survives_schema_failure_and_truncation(self):
        env = dict(LLM_BASE_URL="https://provider.example/v1", LLM_MODEL="fixture",
                   LLM_API_KEY="test-secret")
        envelope = dict(id="test-secret", model="fixture",
                        usage=dict(prompt_tokens=12, completion_tokens=3, total_tokens=15),
                        choices=[dict(finish_reason="stop", message=dict(content="{}"))])
        provider = ChatProvider(config_from_env(env), env["LLM_API_KEY"],
                                evidence_kind=DOUBLE, contract=FeatureAuditContract(),
                                transport=lambda *args: json.dumps(envelope))
        invalid = call(provider, {})
        self.assertEqual(invalid["status"], "INVALID_SCHEMA")
        self.assertEqual(invalid["schema_failure"], "REQUIRED_FIELD_MISSING")
        self.assertEqual(invalid["schema_path"], "$.features")
        self.assertNotIn(env["LLM_API_KEY"], invalid["raw_response"])
        self.assertEqual(invalid["response_id"], "<REDACTED>")
        self.assertEqual(invalid["returned_model"], "fixture")
        self.assertEqual(invalid["usage"]["total_tokens"], 15)
        envelope["choices"][0]["finish_reason"] = "length"
        envelope["usage"] = dict(prompt_tokens=12, completion_tokens=True, total_tokens=-1)
        incomplete = call(provider, {})
        self.assertEqual(incomplete["status"], "INCOMPLETE_OUTPUT")
        self.assertEqual(incomplete["usage"], {"prompt_tokens": 12})
        self.assertEqual(usage_summary([invalid, incomplete])["total_tokens"],
                         dict(observed=15, reported_requests=1, complete=False))
        stream = StringIO()
        with redirect_stderr(stream):
            progress("control.c", 1, 2, 2, 16, incomplete)
        self.assertIn("completed=2/16 status=INCOMPLETE_OUTPUT elapsed=", stream.getvalue())
        self.assertIn("completion_tokens=unknown", stream.getvalue())
        self.assertNotIn(env["LLM_API_KEY"], stream.getvalue())

    def test_local_validation_has_field_paths_and_preserves_abstentions(self):
        features = dict.fromkeys(FIELDS, "absent")
        features[FIELDS[0]] = "unknown"
        features[FIELDS[1]] = "not_applicable"
        output = FeatureAuditContract.decode(json.dumps(dict(features=features, claims=[])))
        self.assertIsNone(output["features"][FIELDS[0]])
        self.assertEqual(output["features"][FIELDS[1]], "not_applicable")
        features[FIELDS[0]] = False
        with self.assertRaisesRegex(ValueError, r"features\.enum_array_bound: INVALID_STATE"):
            FeatureAuditContract.decode(json.dumps(dict(features=features, claims=[])))

    def test_offline_admission_rejects_missing_and_unsupported_features(self):
        payload = dict(witnesses={"w0": dict(relation=FIELDS[0], declaration_offset=3,
                                             type="int", scope="file")})
        reference = {key: key == FIELDS[0] for key in FIELDS}
        output = reference_output(payload)
        metric = score(output, reference, {})
        vector = decision_vector(output, metric, evidence_issues(output, payload))
        self.assertEqual(vector, [1, 0, 0, 0, 0, 0])
        for prefix in ([1], [1, .5]):
            learner = OfflineLinUCB(len(prefix) + len(vector), seed=0)
            self.assertEqual(learner.choose({"checked": prefix + vector}), "checked")
            self.assertEqual(learner.model.update_count, 0)
        output["claims"].clear()
        self.assertIsNone(decision_vector(output, metric, evidence_issues(output, payload)))
        for missing in (None, "not_applicable"):
            output = reference_output(payload)
            output["features"][FIELDS[1]] = missing
            metric = score(output, reference, {})
            self.assertIsNone(decision_vector(output, metric, evidence_issues(output, payload)))

    def test_http_error_body_is_retained_without_credentials(self):
        import io
        from urllib.error import HTTPError

        key = "local-fixture-key"
        config = config_from_env(dict(LLM_BASE_URL="https://provider.example/v1",
                                      LLM_MODEL="fixture", LLM_API_KEY=key))
        config["capture_http_error_body"] = True

        def transport(*args):
            body = io.BytesIO(json.dumps({"message": f"Bearer {key}", "code": "invalid"}).encode())
            raise HTTPError("https://provider.example", 400, "Error", {}, body)

        provider = ChatProvider(config, key, evidence_kind=DOUBLE, transport=transport)
        result = call(provider, {})
        self.assertEqual(result["status"], "HTTP_400")
        self.assertEqual(json.loads(result["raw_response"])["code"], "invalid")
        self.assertNotIn(key, result["raw_response"])

    def test_metrics_keep_unavailable_and_unknown_denominators_separate(self):
        reference = dict.fromkeys(FIELDS, False)
        output = dict(features={**reference, FIELDS[0]: None, FIELDS[1]: "not_applicable"},
                      claims=[])
        valid = dict(output=output, evidence_issues=[{"reason": "RELATION_APPLIES_TO_FROZEN_FILE"}],
                     decision_vector=None)
        metrics = comparison_metrics([valid, {}], [valid], [], score(output, reference, {})["axes"])
        self.assertEqual(metrics["schema_pass"]["rate"], .5)
        self.assertEqual(metrics["answered"], dict(count=4, denominator=12, rate=4 / 12))
        self.assertEqual(metrics["answered_accuracy"]["rate"], 1)
        self.assertEqual(metrics["unknown_among_valid"]["count"], 1)
        self.assertEqual(metrics["not_applicable_among_valid"]["count"], 1)
        self.assertEqual(metrics["unavailable_schema_fields"], 6)
        self.assertIsNone(metrics["repeat_equal"]["rate"])
        self.assertEqual(metrics["eligible"]["count"], 0)
