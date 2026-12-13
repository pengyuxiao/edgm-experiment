"""Positive, contrary and insufficient-evidence controls over the reviewed rules."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_parser import parse
from edgm_second.mr_v2.position_evaluation import evaluate_attribution
from edgm_second.mr_v3.integration import positions, prepare
from edgm_second.mr_v3.quality import extract_claims, prepare_quality
from mr_v2.test_mr_v3 import RUNTIME, one_plan

BASE = Path(__file__).resolve().parents[2] / "evidence"
EXTENDED_FIXTURES = {
    "V2-09": ("int pick(int n) { return n; }\nint use(void) { return pick(8); }\n", "pick(8)", "pick()", ""),
    "V3-01": ("int skip(void) { goto ready; ready: ; return 4; }\n", "ready:", "", ""),
    "V3-02": ("int value(void) { _Alignas(_Alignof(int)) int x = 4; return x; }\n", "int x", "register int x", ""),
    "V3-03": ("int alias(void) { typedef signed T; typedef int signed T; return 0; }\n",
              "typedef int signed T", "typedef long T", ""),
}

CONTENT_CONTROLS = {
    "V2-13": ("goto enters the scope of a variably modified object",
              "goto remains outside the scope of a variably modified object"),
    "V2-15": ("case label is not an integer constant expression", "case label is an integer constant expression"),
    "V2-16": ("array has incomplete element type", "array element type is complete"),
    "V2-17": ("initializer element is not a compile-time constant", "initializer element is a compile-time constant"),
    "V2-18": ("constant array bound has value 0", "array bound has value 2"),
    "V2-19": ("generic association types are compatible", "generic association types are incompatible"),
    "V2-20": ("compound literal has incomplete type", "compound literal type is complete"),
    "V2-21": ("variable length array is initialized", "initialized array has a constant bound"),
    "V2-22": ("redeclarations disagree on thread-local storage", "redeclarations agree on thread-local storage"),
    "V2-23": ("restrict-qualified pointer points to a function", "restrict-qualified pointer points to an object"),
    "V2-24": ("_Atomic type operand is qualified", "_Atomic type operand is unqualified"),
}


def historical_plans():
    foundation = json.loads((BASE / "mr_v2_foundation/fixed_regression.json").read_text())
    for row in foundation["cases"]:
        yield row["oracle"], row["P0"].encode(), row["P1"].encode()
    integration = BASE / "mr_v2_integration"
    for row in json.loads((integration / "frozen_plan.json").read_text())["cases"]:
        p = row["oracle"]
        source = Path(p["action"]["source"])
        yield p, source.read_bytes(), (integration / f"{p['action']['rule_id']}.c").read_bytes()


def stub_observation(variant, file, point, message, category):
    proc = {"status": "nonzero", "returncode": 1,
            "stderr": f"{file}:{point['line']}:{point['column']}: error: {message}"}
    result = parse(proc, "clang", "22.1.0", "INDEPENDENT_TEXT", sources={file: variant})
    result["diagnostics"][0]["diagnostic_category"] = category
    return result


class StrictReviewTests(unittest.TestCase):
    def test_all_added_content_models_accept_contradict_and_abstain(self):
        checked = set()
        for plan, p0, p1 in historical_plans():
            rule = plan["action"]["rule_id"]
            if rule not in CONTENT_CONTROLS:
                continue
            checked.add(rule)
            model = prepare_quality(plan, p0, p1)
            point = model["positions"]["diagnostic_expectation"]["points"][0]
            positive, negative = CONTENT_CONTROLS[rule]
            for text, expected in ((positive, "CORRECT"), (negative, "INCORRECT"),
                                   ("additional context is required", "UNKNOWN")):
                with self.subTest(rule=rule, expected=expected):
                    observation = stub_observation(p1, plan["variant"], point, text, plan["view"]["category"])
                    review = review_bound(observation["diagnostics"][0], model["content"], p1,
                                          distinguish_unmodeled=True, claim_reader=extract_claims)
                    self.assertEqual(review["status"], expected)
        self.assertEqual(checked, CONTENT_CONTROLS.keys())

    def test_all_historical_rules_get_bounded_positions_or_specific_abstention(self):
        examined = set()
        for plan, p0, p1 in historical_plans():
            rule = plan["action"]["rule_id"]
            examined.add(rule)
            model = prepare_quality(plan, p0, p1)["positions"]
            expected = model["diagnostic_expectation"]
            with self.subTest(rule=rule):
                if rule == "V2-10":
                    self.assertEqual((expected["kind"], expected["basis"]), ("UNKNOWN", "UNPROVED_CONSTRAINT"))
                    continue
                self.assertIn(expected["kind"], ("UNIQUE_EXACT", "MULTIPLE_EXACT"))
                for point in expected["points"]:
                    obs = stub_observation(p1, plan["variant"], point, "fixed text", plan["view"]["category"])
                    self.assertEqual(evaluate_attribution(model, p1, obs)["position_outcome"], "MATCH")
                point = expected["points"][0]
                # Same file and line shape, unrelated source byte. It cannot inherit target identity.
                obs = stub_observation(p1, plan["variant"], {"line": 1, "column": 1},
                                       "fixed text", plan["view"]["category"])
                if all(x["offset"] != 0 for x in expected["points"]):
                    self.assertNotEqual(evaluate_attribution(model, p1, obs)["position_outcome"], "MATCH")
        self.assertEqual(len(examined), 24)

    def test_removed_implementation_only_restrictions(self):
        with TemporaryDirectory(prefix="mr-v3-strict-test-") as folder:
            source, output = (Path(folder) / name for name in ("p0.c", "p1.c"))
            for rule, (text, old, new, _) in EXTENDED_FIXTURES.items():
                with self.subTest(rule=rule):
                    plan, variant = one_plan(rule, source, output, text)
                    self.assertEqual(variant, text.replace(old, new, 1).encode())
                    self.assertEqual(plan["local"]["variant"][0], "DISALLOWED")
                    quality = prepare_quality(plan, text.encode(), variant)
                    self.assertTrue(quality["positions"]["diagnostic_expectation"]["points"])
                    self.assertTrue(quality["content"]["facts"])

    def test_scope_evidence_is_still_required(self):
        refusals = {
            "V2-09": ("int f(int n) { return n; } int g(int n) { return f(++n); }\n",
                      "SOLE_SIMPLE_ARGUMENT_REQUIRED"),
            "V3-01": ("int f(int n) { if(n) goto end; goto end; end: ; return 0; }\n",
                      "SOLE_BOUND_GOTO_REQUIRED"),
            "V3-02": ("int f(void) { _Alignas(_Alignof(long)) int x = 0; return x; }\n",
                      "DIRECT_NATURAL_ALIGNMENT_REQUIRED"),
            "V3-03": ("int f(void) { typedef signed T; { typedef int signed T; } return 0; }\n",
                      "SECOND_SAME_SCOPE_TYPEDEF_REQUIRED"),
        }
        with TemporaryDirectory(prefix="mr-v3-limit-test-") as folder:
            source, output = (Path(folder) / name for name in ("p0.c", "p1.c"))
            for rule, (text, reason) in refusals.items():
                with self.subTest(rule=rule):
                    source.write_text(text)
                    decisions = [prepare(rule, source, RUNTIME, offset, output)
                                 for offset in positions(rule, source, RUNTIME)]
                    self.assertTrue(decisions)
                    self.assertTrue(all(variant is None for _, variant in decisions))
                    self.assertIn(reason, {plan.get("reason") for plan, _ in decisions})
