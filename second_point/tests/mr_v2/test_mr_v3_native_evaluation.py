"""Independent text and source-role controls; no compiler or generated variants."""
import json
import unittest

from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.mr_v2.position_evaluation import evaluate_attribution
from edgm_second.mr_v3.quality import extract_claims, prepare_quality
from mr_v2.test_mr_v3_strict_review import BASE, CONTENT_CONTROLS, historical_plans, stub_observation

# Columns are independently counted on the archived ASCII source lines at
# the listed semantic roles. No compiler receipt or Oracle point list is used.
ATTRIBUTION_CONTROLS = {
    "V2-01": ((1, 44), (1, 40)), "V2-02": ((1, 38), (1, 39)), "V2-03": ((2, 92), (2, 90)),
    "V2-04": ((2, 41), (2, 40)), "V2-05": ((1, 30), (1, 24)), "V2-06": ((2, 42), (2, 45)),
    "V2-07": ((2, 16), (2, 1)), "V2-08": ((1, 29), (1, 30)), "V2-09": ((2, 22), (2, 27)),
    "V2-11": ((2, 12),), "V2-12": ((2, 39), (2, 43)), "V2-13": ((1, 38),),
    "V2-14": ((1, 47), (1, 52)), "V2-15": ((2, 29), (2, 34)), "V2-16": ((2, 10), (2, 8)),
    "V2-17": ((2, 21),), "V2-18": ((2, 12),), "V2-19": ((1, 40),), "V2-20": ((2, 31), (2, 23)),
    "V2-21": ((1, 52), (1, 59)), "V2-22": ((2, 19), (2, 1)), "V2-23": ((2, 12), (2, 21)),
    "V2-24": ((1, 8), (1, 16)), "V3-01": ((1, 18), (1, 23)), "V3-02": ((1, 21), (1, 35)),
    "V3-03": ((1, 52),),
}

# False statements are authored from the fixed source. Some fact families
# deliberately have no supported textual contradiction or exhaustive spelling model.
ADDITIONAL_TEXTS = {
    "V2-01": ("subscripted value is neither array nor pointer nor vector",
              "subscript base is a pointer to int", "UNKNOWN"),
    "V2-02": ("indirection requires pointer operand ('int' invalid)",
              "indirection requires pointer operand ('long' invalid)", "INCORRECT"),
    "V2-03": ("incompatible type for argument 1 of 'f'", "incompatible type for argument 2 of 'f'", "INCORRECT"),
    "V2-04": ("cannot assign to variable 'a' with nested const-qualified data member 'x'",
              "cannot assign to variable 'b' with nested const-qualified data member 'y'", "INCORRECT"),
    "V2-05": ("width of bit-field 'field' (33 bits) exceeds the width of its type (32 bits)",
              "width of bit-field 'field' (35 bits) exceeds the width of its type (32 bits)", "INCORRECT"),
    "V2-06": ("invalid application of 'sizeof' to bit-field", "sizeof applies to a non-bit-field", "UNKNOWN"),
    "V2-07": ("static assertion expression is not an integral constant expression",
              "static assertion operand is an integral constant expression", "UNKNOWN"),
    "V2-08": ("controlling expression type 'long' not compatible with any generic association type",
              "controlling expression type 'int' not compatible with any generic association type", "UNKNOWN"),
    "V2-09": ("too few arguments to function call, expected 2, have 1",
              "too few arguments to function call, expected 3, have 1", "INCORRECT"),
    "V2-11": ("redeclaration of 'samples' with a different type: 'int[4]' vs 'int[3]'",
              "redeclaration of 'samples' with a different type: 'int[5]' vs 'int[3]'", "INCORRECT"),
    "V2-12": ("address of bit-field requested", "address of an ordinary member requested", "UNKNOWN"),
    "V2-14": ("duplicate case value '1'", "duplicate case value '3'", "INCORRECT"),
    "V3-01": ("use of undeclared label 'finish'", "use of undeclared label 'elsewhere'", "INCORRECT"),
    "V3-02": ("alignment specified for 'register' object 'obj'",
              "alignment specified for 'register' object 'different'", "INCORRECT"),
    "V3-03": ("typedef redefinition with different types ('signed long int' vs 'int')",
              "typedef redefinition with different types ('int' vs 'long')", "INCORRECT"),
}
TEXT_CONTROLS = {**{key: (*texts, "INCORRECT") for key, texts in CONTENT_CONTROLS.items()}, **ADDITIONAL_TEXTS}


def all_plans():
    yield from historical_plans()
    saved = json.loads((BASE / "mr_v3_validation/results.json").read_bytes())
    for case in saved["fixed_pairs"]["frozen"]["cases"].values():
        yield case["plan"], case["P0"].encode(), case["P1"].encode()


class NativeEvaluationControls(unittest.TestCase):
    def test_predeclared_coordinates_and_unrelated_source(self):
        examined = set()
        for plan, p0, p1 in all_plans():
            rid, category = plan["action"]["rule_id"], plan["view"]["category"]
            model = prepare_quality(plan, p0, p1)["positions"]
            file = plan["variant"]
            if rid == "V2-10":
                self.assertEqual(model["diagnostic_expectation"]["kind"], "UNKNOWN")
                continue
            examined.add(rid)
            with self.subTest(rule=rid):
                for line, column in ATTRIBUTION_CONTROLS[rid]:
                    obs = stub_observation(p1, file, {"line": line, "column": column}, "test wording", category)
                    self.assertEqual(evaluate_attribution(model, p1, obs)["position_outcome"], "MATCH")
                unrelated = stub_observation(p1, file + ".unrelated.c",
                                             {"line": line, "column": column}, "test wording", category)
                self.assertEqual(evaluate_attribution(model, p1, unrelated)["position_outcome"], "UNKNOWN")
        self.assertEqual(examined, ATTRIBUTION_CONTROLS.keys())

    def test_predeclared_message_claims_and_evidence_limits(self):
        checked = set()
        for plan, p0, p1 in all_plans():
            rid = plan["action"]["rule_id"]
            evidence = prepare_quality(plan, p0, p1)["content"]
            if rid == "V2-10":
                self.assertFalse(evidence["facts"])
                continue
            checked.add(rid)
            correct, contrary, expected_contrary = TEXT_CONTROLS[rid]
            line, column = ATTRIBUTION_CONTROLS[rid][0]
            for text, expected in ((correct, "CORRECT"), (contrary, expected_contrary),
                                   ("this message asserts no interpretable claim", "UNKNOWN")):
                with self.subTest(rule=rid, expected=expected):
                    obs = stub_observation(p1, plan["variant"], {"line": line, "column": column},
                                           text, plan["view"]["category"])
                    review = review_bound(obs["diagnostics"][0], evidence, p1,
                                          distinguish_unmodeled=True, claim_reader=extract_claims)
                    self.assertEqual(review["status"], expected)
                    self.assertFalse(review["positive_production_eligible"])
        self.assertEqual(checked, TEXT_CONTROLS.keys())
