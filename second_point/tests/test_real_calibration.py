import json
from pathlib import Path
import unittest

from edgm_second.clang23_calibration import evaluate_receipt
from edgm_second.environment import PROJECT
from edgm_second.llm_provider import ChatProvider, DOUBLE, config_from_env
from edgm_second.real_feature_audit import FeatureAuditContract, call, score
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
        output = FeatureAuditContract.decode(json.dumps(result))
        metrics = score(output, reference, {"known": {"type": "int", "binding_offset": 7, "scope": "file"}})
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
                                  "LLM_OUTPUT_MODE": "json_schema"})
        expected = dict(features=dict.fromkeys(FIELDS, False), claims=[])

        def transport(url, body, key, timeout):
            request = json.loads(body)
            self.assertEqual(url, "https://provider.example/v1/chat/completions")
            self.assertNotIn("temperature", request)
            self.assertEqual(timeout, 12)
            self.assertEqual(request["response_format"]["json_schema"]["schema"],
                             FeatureAuditContract.output_schema())
            return json.dumps({"model": "fixture", "choices": [{"finish_reason": "stop",
                               "message": {"content": json.dumps(expected)}}]})

        provider = ChatProvider(config, "placeholder", contract=FeatureAuditContract(),
                                evidence_kind=DOUBLE, transport=transport)
        self.assertEqual(call(provider, {"witnesses": {}})["output"], expected)
