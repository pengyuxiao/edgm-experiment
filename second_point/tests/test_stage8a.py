"""Artificial fixtures for historical evidence contracts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second import stage8a
from edgm_second.joint_reward import qualify


class TestHistoricalDiagnosticEvidence(unittest.TestCase):
    def record(self, record_id='FIXTURE-1'):
        record = dict.fromkeys(stage8a.REQUIRED)
        record.update(schema_version='historical-diagnostic-bug-v1', compiler='gcc',
                      record_id=record_id, root_cause_group='FIXTURE-ROOT')
        return record

    def test_schema_and_unknown_source(self):
        record = self.record()
        self.assertIs(stage8a.validate(record), record)
        record.pop('official_status')
        with self.assertRaisesRegex(ValueError, 'HISTORICAL_FIELDS'):
            stage8a.validate(record)

    def test_merge_uses_root_identity(self):
        first, second = self.record(), self.record('FIXTURE-2')
        self.assertEqual(stage8a.merge([first, second]), {'FIXTURE-ROOT': ['FIXTURE-1', 'FIXTURE-2']})
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_RECORD_ID'):
            stage8a.merge([first, first])

    def test_hash_binding(self):
        with TemporaryDirectory() as directory, patch.object(stage8a, 'run_process') as runner:
            path = Path(directory) / 'fixture.c'
            path.write_text('int fixture;\n')
            with self.assertRaisesRegex(ValueError, 'TRIGGER_SHA_CHANGED'):
                stage8a.observe({}, path, 'invalid', [], path.parent / 'run', {})
            with self.assertRaisesRegex(ValueError, 'COMPILER_SHA_CHANGED'):
                stage8a.observe({'path': str(path), 'sha256': 'invalid'}, path,
                                stage8a.hashfile(path), [], path.parent / 'run', {})
            runner.assert_not_called()

    def test_process_outcomes(self):
        expected = dict(normal='reject', normal_regex='fixture constraint')
        process = dict(status='ok', returncode=0, stderr='')
        self.assertEqual(stage8a.classify(process, [], expected), 'REPORTED_SYMPTOM')
        self.assertEqual(stage8a.classify(dict(process, status='timeout'), [], expected), 'TOOL_FAILURE')
        failed = dict(process, status='nonzero', returncode=1)
        unrelated = [dict(severity='error', raw_message='unrelated constraint')]
        self.assertEqual(stage8a.classify(failed, unrelated, expected), 'OTHER_OBSERVATION')
        target = [dict(severity='error', raw_message='fixture constraint')]
        self.assertEqual(stage8a.classify(failed, target, expected), 'EXPECTED_NORMAL')

    def test_only_bound_historical_native_evidence_is_eligible(self):
        record = dict(in_scope=True, confirmation_evidence=['fixture'],
                      independent_semantic_evidence='fixture', fix_commit='fixture',
                      current_mr_compatibility='EXACT_MECHANISM_COVERED')
        evidence = dict(evidence_kind=stage8a.KIND, version_binding_verified=True,
                        mode='source_native', role='historical', stable_reported_symptom=True)
        self.assertTrue(stage8a.positive(record, evidence))
        for changes in (dict(role='fixed'), dict(evidence_kind='OFFICIAL_REPORT'),
                        dict(version_binding_verified=False), dict(mode='strict_c11'),
                        dict(stable_reported_symptom=False)):
            with self.subTest(changes=changes):
                self.assertFalse(stage8a.positive(record, dict(evidence, **changes)))
        self.assertFalse(stage8a.positive(dict(record, current_mr_compatibility='CONSTRAINT_ONLY_COVERED'),
                                        evidence))

    def test_historical_cannot_enter_production(self):
        with self.assertRaisesRegex(ValueError, 'PRODUCTION_REQUIRES_ONLINE_REAL'):
            qualify(dict(evidence_kind=stage8a.KIND), None, 'FIXTURE')
