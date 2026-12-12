"""Validate the public per-rule command paths with fixed local fixtures."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from edgm_second.environment import PROJECT
from edgm_second.mr_v2.rule_cli import EVIDENCE


class RuleCommandTests(unittest.TestCase):
    def invoke(self, module, *args, check=True):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(PROJECT / "src")
        return subprocess.run([sys.executable, "-m", f"edgm_second.mr_v2.{module}", *args],
                              cwd=PROJECT.parent, env=env, capture_output=True, text=True, check=check)

    def test_every_rule_has_a_working_fixed_command(self):
        folder = PROJECT / "src/edgm_second/mr_v2"
        rows = []
        for module in sorted(folder.glob("v2_*.py")):
            with self.subTest(module=module.stem):
                result = self.invoke(module.stem, "--fixture")
                self.assertEqual(result.stderr, "")
                rows.append(json.loads(result.stdout))
        self.assertEqual([r["rule"] for r in rows], [f"V2-{i:02}" for i in range(1, 25)])
        self.assertTrue(all(row["new_compiler_calls"] == 0 for row in rows))
        cases = Counter(r["fixture"] for r in rows)
        self.assertEqual(cases, {"FROZEN_PAIRED_SOURCE_AND_RECEIPTS": 8, "LEGAL_AST_ONLY": 16})
        verdicts = Counter(s for r in rows for s in r.get("automatic", {}).values())
        self.assertEqual(verdicts, {"MATCH": 13, "MISMATCH": 2, "UNKNOWN": 1})

    def test_direct_source_command_preserves_fixture_and_refuses_overwrite(self):
        frozen = json.loads((EVIDENCE / "frozen_plan.json").read_bytes())
        expected = next(r["oracle"] for r in frozen["cases"] if r["oracle"]["action"]["rule_id"] == "V2-02")
        control = expected["action"]["source"]
        offset = str(expected["action"]["offset"])
        with TemporaryDirectory() as directory:
            output = Path(directory) / "fixed-test.c"
            args = ("--source", control, "--offset", offset, "--output", str(output))
            result = self.invoke("v2_02_indirection", *args)
            plan = json.loads(result.stdout)
            original = output.read_bytes()
            self.assertEqual(original, Path(expected["variant"]).read_bytes())
            self.assertEqual(plan["variant_sha256"], expected["variant_sha256"])
            self.assertEqual(plan["action_id"], expected["action_id"])
            declined = self.invoke("v2_02_indirection", *args, check=False)
            self.assertEqual(declined.returncode, 2)
            self.assertEqual(output.read_bytes(), original)
