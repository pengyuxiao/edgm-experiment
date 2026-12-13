"""Exercise the read-only census on known legal inputs and explicit refusals."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second.source_edit import digest
from mr_v2.test_mr_v3 import RUNTIME

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/audit_mr_v3_native_applicability.py"


class NativeCensusTests(unittest.TestCase):
    def test_runtime_admission_changes_qualification_but_not_relation_counts(self):
        scan = runpy.run_path(str(SCRIPT))["scan"]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "control.c"
            source = (b'#include "csmith.h"\n'
                      b'int f(void) { goto ok; ok: return 0; }\n'
                      b'int g(void) { goto no; goto no; no: return 0; }\n')
            path.write_bytes(source)
            seed = {"id": "fixed-census-control", "source": str(path), "sha256": digest(source)}
            with patch("edgm_second.mr_v2.native.apply_edits",
                       side_effect=AssertionError("a read-only scan must not render a variant")):
                missing = scan(seed, runtime_hash=None, width=None)["rules"]["V3-01"]
                actual_hash = digest((RUNTIME / "csmith.h").read_bytes())
                admitted = scan(seed, runtime_hash=actual_hash, width=None)["rules"]["V3-01"]
            self.assertEqual(missing["relationships"], 3)
            self.assertEqual(missing["relationships"], admitted["relationships"])
            self.assertEqual(missing["refusals"], {"PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED": 3})
            self.assertEqual(admitted["refusals"], {"SOLE_BOUND_GOTO_REQUIRED": 2})
            self.assertEqual(admitted["qualified_offsets"], [source.index(b"goto")])
            self.assertEqual([file.name for file in Path(folder).iterdir()], ["control.c"])
            self.assertEqual(path.read_bytes(), source)
