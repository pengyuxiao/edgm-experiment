"""Fixed legal controls for using the historical diversifier from second_point."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/prepare_legal_corpus.py"
FIXTURES = {
    "existing_goto": (
        '#include "csmith.h"\n'
        'static long __undefined;\nstatic int g_value = 3;\n'
        'int f(void)\n{\n    goto ready;\nready: return g_value;\n}\n'
    ),
    "standalone": (
        '#include <stdint.h>\n'
        'int g(void)\n{\n    int x = 1;\n    return x;\n}\n'
    ),
}


class LegalCorpusReuseTests(unittest.TestCase):
    def test_fixed_legal_controls_and_structure_provenance(self):
        prepare = runpy.run_path(str(SCRIPT))["prepare"]
        for name, text in FIXTURES.items():
            with self.subTest(name=name), TemporaryDirectory() as folder:
                source = Path(folder) / f"{name}.c"
                output = Path(folder) / "enriched.c"
                source.write_text(text)
                result = prepare(source, output, seed=17, strict=True)
                self.assertEqual(result["status"], "ACCEPTED", result)
                self.assertEqual(result["origin"], "enriched")
                self.assertEqual(source.read_text(), text)
                self.assertTrue(output.is_file())
                for compiler in ("gcc", "clang"):
                    self.assertEqual(result["control_admission"][compiler]["returncode"], 0)
                    self.assertEqual(result["candidate_admission"][compiler]["returncode"], 0)
                before = result["input"]["counts"]
                after = result["candidate"]["counts"]
                for feature, inc in {"typedef": 7, "enum": 2, "enumerator": 6, "switch": 1,
                                     "case": 2, "while": 2, "do_while": 4}.items():
                    self.assertEqual(after.get(feature, 0) - before.get(feature, 0), inc)
                expected_goto = 1 if name == "existing_goto" else 0
                for feature in ("goto", "bound_goto", "label"):
                    self.assertEqual(before.get(feature, 0), expected_goto)
                    self.assertEqual(after.get(feature, 0), expected_goto)
                with self.assertRaises(FileExistsError):
                    prepare(source, output, seed=17, strict=True)

    def test_rejected_compiler_observation_prevents_publication(self):
        prepare = runpy.run_path(str(SCRIPT))["prepare"]
        real_admission = prepare.__globals__["admission"]

        def check(path, environment, strict):
            if path == source:
                return real_admission(path, environment, strict)
            return {"gcc": {"status": "ok"}, "clang": {"status": "nonzero", "returncode": 1}}

        with TemporaryDirectory() as folder:
            source, output = (Path(folder) / name for name in ("input.c", "output.c"))
            source.write_text(FIXTURES["standalone"])
            with patch.dict(prepare.__globals__, {"admission": check}):
                result = prepare(source, output, seed=17, strict=True)
            self.assertEqual(result["status"], "OUTPUT_REJECTED")
            self.assertFalse(output.exists())

    def test_global_only_injection_is_not_full_coverage(self):
        prepare = runpy.run_path(str(SCRIPT))["prepare"]
        with TemporaryDirectory() as folder:
            source, output = (Path(folder) / name for name in ("input.c", "output.c"))
            source.write_text("#include <stdint.h>\nint x;\n")
            result = prepare(source, output, seed=17, strict=True)
            self.assertEqual(result["status"], "PARTIAL_STRUCTURE", result)
            self.assertIn("switch", result["missing_growth"])
            self.assertFalse(output.exists())

    def test_changed_local_include_context_prevents_publication(self):
        prepare = runpy.run_path(str(SCRIPT))["prepare"]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root / "input.c", root / "new/enriched.c"
            (root / "csmith.h").write_text("#include <stdint.h>\n")
            source.write_text(FIXTURES["existing_goto"])
            result = prepare(source, output, seed=17, strict=True)
            self.assertEqual(result["status"], "INCLUDE_CONTEXT_CHANGED", result)
            self.assertFalse(output.exists())
