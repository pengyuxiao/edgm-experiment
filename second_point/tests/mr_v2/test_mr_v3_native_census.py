"""Read-only applicability controls that fail if a source renderer is called."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second.source_edit import digest
from second_point.scripts.audit_mr_v3_native_applicability import scan, summarize


class NativeCensusTests(unittest.TestCase):
    def test_census_separates_structure_and_complete_local_preconditions(self):
        source = (
            b"int declared(int n) { return n; }\n"
            b"int consume(int n) { return declared(4) + declared(++n); }\n"
            b"int call_label(void) { goto ready; ready: return 4; }\n"
            b"int guarded(void){ int a[2][2]={{1,2},{3,4}}; return a[0][0]; }\n"
        )
        with TemporaryDirectory(prefix="mrv3-native-control-") as directory:
            path = Path(directory) / "control.c"
            path.write_bytes(source)
            with (patch("edgm_second.mr05_edit_validation.apply_edits", side_effect=AssertionError("rendered")),
                  patch("edgm_second.mr_v2.native.apply_edits", side_effect=AssertionError("rendered"))):
                row = scan({"source": str(path), "id": "LEGAL", "group": "control", "sha256": digest(source)},
                           runtime_hash=None, width=None)
            self.assertEqual(row["parse"], "OK")
            self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["control.c"])
            self.assertEqual(path.read_bytes(), source)
            observed = summarize([row], {"control"})
            self.assertEqual(observed["V2-09"]["relation_sites"], 2)
            self.assertEqual(observed["V2-09"]["eligible_sites"], 1)
            self.assertEqual(observed["V2-09"]["refusals"], {"SOLE_SIMPLE_ARGUMENT_REQUIRED": 1})
            self.assertEqual(observed["V2-01"]["eligible_sites"], 1)
            self.assertEqual(observed["V3-01"]["eligible_sites"], 1)
            self.assertEqual(observed["V2-10"]["no_related_structure_seeds"], 1)

    def test_source_identity_is_a_prerequisite(self):
        with TemporaryDirectory(prefix="mrv3-native-identity-") as directory:
            path = Path(directory) / "control.c"
            path.write_text("int value(void) { return 1; }\n")
            with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
                scan({"source": str(path), "id": "MISMATCH", "sha256": "bad"}, runtime_hash=None, width=None)
