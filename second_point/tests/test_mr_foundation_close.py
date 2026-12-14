"""Check the pre-existing blind book with case-level grouping and synthetic metric controls."""
import unittest

from mr_diagnostic_review import BOOK, MAPPING, OUTPUT, case_statistics, score_study


class FoundationCloseTests(unittest.TestCase):
    def test_frozen_workbook_does_not_multiply_semantic_cases_by_observation(self):
        scored = score_study(OUTPUT / BOOK, OUTPUT / MAPPING)
        self.assertEqual(scored["denominators"]["diagnostic_observations"], 114)
        self.assertEqual(scored["denominators"]["distinct_full_source_pairs"], 57)
        self.assertEqual(scored["denominators"]["semantic_fixture_cases"], 27)
        self.assertEqual(scored["denominators"]["case_sizes"], {4: 24, 6: 3})
        for axis in scored["case_axes"].values():
            self.assertEqual(axis["cases_with_determinate_human_labels"], 0)
            self.assertIsNone(axis["macro_accuracy"])

    def test_macro_does_not_overweight_many_receipts_of_one_fixture(self):
        def auto(status):
            return {"automated": {"dimensions": dict(category=status, exact_position=status, content=status),
                                  "modeled_field_results": []}}

        groups = {"one": ["a", "b", "c"], "two": ["d"], "three": ["e"]}
        labels = {i: ["", "", "", "错误", "", ""] for i in "abcde"}
        samples = {**{i: auto("MISMATCH") for i in "abc"}, "d": auto("MATCH"), "e": auto("UNKNOWN")}
        category = case_statistics(groups, labels, samples)["category"]
        self.assertEqual(category["cases_with_determinate_human_labels"], 3)
        self.assertEqual(category["cases_with_determinate_comparisons"], 2)
        self.assertEqual(category["macro_accuracy"], 0.5)
        self.assertAlmostEqual(category["macro_abstention_rate"], 1 / 3)


if __name__ == "__main__":
    unittest.main()
