"""Fixtures for the legacy comparison projection and format limitations."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/run_stage8r.py'
spec = importlib.util.spec_from_file_location('run_stage8r_fixture', SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class LegacyCrossAuditTests(unittest.TestCase):
    def diag(self, *, message='use of undeclared identifier x', line=3, column=7, severity='error'):
        return dict(raw_message=message, line=line, column=column, severity=severity,
                    file='/fixture/input.c', parse_status='LOCATED')

    def test_projection_retains_raw_location_and_message_without_fabricating_code(self):
        example = self.diag()
        projected, = audit.project('clang', [example, self.diag(severity='warning')])
        self.assertEqual(projected['message'], example['raw_message'])
        self.assertEqual((projected['file'], projected['line'], projected['col']), ('/fixture/input.c',3,7))
        self.assertEqual(projected['code'], '')

    def test_legacy_comparison_ignores_columns_and_keeps_unknown_wildcard(self):
        process = dict(status='nonzero', returncode=1)
        code, errors = audit.compare(dict(gcc=process, clang=process),
            dict(gcc=[self.diag(message='fixture wording unrecognized')],
                 clang=[self.diag(column=11)]))
        self.assertEqual(errors['gcc'][0]['category'], 'unknown')
        self.assertEqual(code, 'BOTH_REJECT_CONSISTENT')

    def test_unlocated_fatal_is_retained_and_marked_incomplete(self):
        process = dict(status='nonzero', returncode=1)
        code, errors = audit.compare(dict(gcc=process, clang=process),
            dict(gcc=[self.diag()], clang=[self.diag(line=None,severity='fatal error')]))
        self.assertEqual(code, 'PARSE_INCOMPLETE')
        self.assertEqual(errors['clang'][0]['sev'], 'fatal')
