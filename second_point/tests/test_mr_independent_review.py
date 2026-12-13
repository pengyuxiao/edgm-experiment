"""Independent metric and production-source controls without compiling MR fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.legal_c11_enrichment import append_c11_relations
from mr_v2_manual_labeling import axis_score, load, load_labels
from mr_diagnostic_review import BOOK, COUNT, MAPPING, OUTPUT


class IndependentStudyTests(unittest.TestCase):
    def test_determinate_precision_recall_f1_and_abstention_denominators(self):
        metrics = axis_score([
            ("错误", "错误", ""), ("错误", "正确", ""), ("正确", "错误", ""),
            ("正确", "正确", ""), ("正确", "正确", ""), ("错误", None, "UNKNOWN"),
            ("", "错误", ""), ("无法判断", None, ""), ("未表达", None, ""),
            ("不适用", "正确", ""),
        ])
        for key, pair in {
            "accuracy": (3, 5), "precision": (1, 2), "recall": (1, 2), "f1": (2, 4),
            "abstention_rate": (1, 6), "error_detection_including_abstentions": (1, 3),
        }.items():
            self.assertEqual((metrics[key]["numerator"], metrics[key]["denominator"]), pair)
        self.assertEqual(metrics["counts"]["unlabeled"], 1)
        self.assertIsNone(axis_score([("", None, "")])["f1"]["value"])

    def test_published_workbook_contains_no_human_labels(self):
        manifest = load(OUTPUT / MAPPING)
        rows = load_labels(OUTPUT / BOOK, manifest["samples"])
        self.assertEqual(len(rows), COUNT)
        self.assertTrue(all(not any(fields) for fields in rows.values()))

    def test_independent_suffix_binds_the_file_object_despite_local_shadow(self):
        text = b"typedef unsigned long Word;\nstatic Word input = 4;\nint f(void){int input = 1;return input;}\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "code.c", root / "stage.c"
            source.write_bytes(text)
            output.touch()
            result = append_c11_relations(source, output, root, 5)
            self.assertEqual(result["bound_object"]["name"], "input")
            self.assertEqual(result["bound_object"]["canonical_type"], "unsigned long")
            self.assertEqual(source.read_bytes(), text)
            self.assertEqual(output.read_bytes()[:result["suffix_offset"]], text)
            self.assertEqual(len(result["relations"]), 6)


if __name__ == "__main__":
    unittest.main()
