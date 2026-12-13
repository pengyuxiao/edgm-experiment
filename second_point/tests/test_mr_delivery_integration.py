"""Independent preservation and diagnostic text controls."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.legal_source_preservation import validate_diversification
from edgm_second.mr_v3.quality import archived_claims, extract_claims
from edgm_second.source_edit import digest


class DeliveryIntegrationTests(unittest.TestCase):
    def test_legal_shadowing_cannot_change_an_original_reference(self):
        before = b"int value; int f(void) { return value; }\n"
        addition = b"int value = 7; "
        start = before.index(b"return")

        def remap(offset):
            if offset < start:
                return offset
            return offset - len(addition) if offset >= start + len(addition) else None

        with TemporaryDirectory() as directory:
            source, candidate = (Path(directory) / name for name in ("S.c", "P0.c"))
            source.write_bytes(before)
            candidate.write_bytes(before[:start] + addition + before[start:])
            with patch("edgm_second.legal_source_preservation.insertion_mapping", return_value=(remap, [])):
                with self.assertRaisesRegex(ValueError, "ORIGINAL_AST_TYPE_SCOPE_OR_BINDING_CHANGED"):
                    validate_diversification(source, candidate, directory, 0, "unused")

    def test_compatible_typedef_redeclaration_does_not_count_as_a_new_identity(self):
        before = b"typedef int Existing;\n"
        addition = b"typedef signed int Existing;\n"
        with TemporaryDirectory() as directory:
            source, candidate = (Path(directory) / name for name in ("S.c", "P0.c"))
            source.write_bytes(before)
            candidate.write_bytes(before + addition)
            def mapping(offset):
                return offset if offset < len(before) else None

            with patch("edgm_second.legal_source_preservation.insertion_mapping", return_value=(mapping, [])):
                with self.assertRaisesRegex(ValueError, "INTRODUCED_DECLARATION_REUSES_EXISTING_IDENTITY"):
                    validate_diversification(source, candidate, directory, 0, "unused")

    def review(self, message, key, expected, *, reader=extract_claims, located=True):
        data = b"int example;\n"
        file = "/tmp/edgm-diagnostic-independent.c"
        diag = dict(file=file, byte_offset=4, coordinate_status="EXACT" if located else "INVALID_COORDINATE",
                    raw_message=message)
        evidence = dict(path=file, source_sha256=digest(data),
                        targets=[dict(target_id="case", expression=dict(start_offset=0, end_offset=12),
                                      anchors=[dict(file=file)])],
                        facts={key: dict(expected=expected, proven=True, reference="independent semantic control")})
        return review_bound(diag, evidence, data, distinguish_unmodeled=True, claim_reader=reader)

    def test_aggregate_and_generic_propositions_have_independent_polarity(self):
        for message, key, expected, verdict in (
            ("array has incomplete element type 'struct Example'", "array_element_complete", False, "CORRECT"),
            ("array type has complete element type 'struct Other'", "array_element_complete", False, "INCORRECT"),
            ("type 'signed int' in generic association compatible with previously specified type 'int'",
             "generic_association_types_compatible", True, "CORRECT"),
            ("'_Generic' specifies two incompatible types", "generic_association_types_compatible", True, "INCORRECT"),
            ("expression is not an integer constant expression", "case_label_is_ice", False, "UNKNOWN"),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.review(message, key, expected)["status"], verdict)
                self.assertEqual(self.review(message, key, expected, located=False)["status"], "UNKNOWN")

    def test_generic_type_uses_c11_specifier_equivalence_without_changing_frozen_fact(self):
        prefix = "'_Generic' selector of type "
        suffix = " is not compatible with any association"
        for spelling, expected in (("long int", "CORRECT"), ("int signed long", "CORRECT"),
                                   ("int", "INCORRECT"), ("unsigned long", "UNKNOWN")):
            message = f"{prefix}'{spelling}'{suffix}"
            self.assertEqual(self.review(message, "control_type", "long")["status"], expected)
        old = self.review(f"{prefix}'long int'{suffix}", "control_type", "long", reader=archived_claims)
        self.assertEqual(old["reason"], "RESTRICTED_MESSAGE_TEMPLATE")

    def test_alignment_reader_does_not_invent_the_object_name(self):
        review = self.review("'_Alignas' attribute cannot be applied to a variable with 'register' storage class",
                             "register_alignment_conflict", True)
        self.assertEqual(review["status"], "CORRECT")
        self.assertNotIn("object_name", review["claims"])
        self.assertEqual(self.review("alignment is forbidden for this declaration",
                                     "register_alignment_conflict", True)["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
