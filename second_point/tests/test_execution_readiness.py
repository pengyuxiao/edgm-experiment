"""Offline identity and strict comparison tests; no compiler subprocesses."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.diagnostic_comparison import compare
from edgm_second.execution_readiness import (
    FLAGS, VerifiedHistoricalAction, capabilities, qualify_for_execution, replay_observation, verify_historical_action,
)
from edgm_second.source_edit import digest


class ExecutionReadinessTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'case.c'
        self.data = b'sizeof(r.m)\n'
        self.path.write_bytes(self.data)
        loc = dict(file=str(self.path), offset=0, line=1, column=1, role='operator')
        self.target = dict(target_id='test:0', category='sizeof_bitfield',
                           anchors=[loc], expression=dict(start_offset=0,end_offset=11),
                           root='shared-field')
        self.oracle = dict(category='sizeof_bitfield', targets=[self.target])

    def replay(self, message='', rc=1, *, oracle='default', command=None, sha=None):
        if oracle == 'default':
            oracle = self.oracle
        process = dict(command=command or ['/pinned/gcc', *FLAGS, str(self.path)],
                       status='ok' if rc == 0 else 'nonzero', returncode=rc,
                       stdout='', stderr=message)
        return replay_observation(source_path=self.path, source_sha256=sha or digest(self.data),
                                  oracle=oracle, process=process, compiler='gcc',
                                  executable='/pinned/gcc', reference='synthetic')

    def test_exact_and_offset_mismatch_both_keep_category(self):
        exact = self.replay(f'{self.path}:1:1: error: sizeof applied to a bit-field\n')
        self.assertEqual(exact['strict']['status'], 'NORMAL')
        shifted = self.replay(f'{self.path}:1:7: error: sizeof applied to a bit-field\n')
        self.assertEqual(shifted['parsed']['diagnostics'][0]['diagnostic_category'], 'sizeof_bitfield')
        self.assertIn('TARGET_LOCATION_MISMATCH', shifted['strict']['anomaly_types'])
        self.assertFalse(shifted['positive_production_eligible'])

    def test_identity_command_oracle_and_anchor_refusal(self):
        with self.assertRaisesRegex(ValueError, 'SOURCE_HASH'):
            self.replay(sha='unbound')
        with self.assertRaisesRegex(ValueError, 'COMMAND'):
            self.replay(command=['/pinned/gcc', *FLAGS, '-Werror', str(self.path)])
        with self.assertRaisesRegex(ValueError, 'ORACLE_REQUIRED'):
            self.replay(oracle=None)
        self.target['anchors'][0]['offset'] = 1
        with self.assertRaisesRegex(ValueError, 'ANCHOR'):
            self.replay()

    def test_control_nonzero_is_review_even_if_strict_category_layer_empty(self):
        control = dict(targets=[], category=None)
        self.assertTrue(self.replay(rc=0, oracle=control)['acceptance'])
        failure = self.replay(rc=1, oracle=control)
        self.assertEqual(failure['strict']['status'], 'NORMAL')
        self.assertFalse(failure['acceptance'])
        self.assertTrue(failure['requires_review'])

    def test_warning_and_notes_do_not_satisfy_error_contract(self):
        result = self.replay(f'{self.path}:1:1: warning: sizeof applied to a bit-field\n', rc=0)
        self.assertIn('MISSING_TARGET_DIAGNOSTIC', result['strict']['anomaly_types'])
        result = self.replay(f'{self.path}:1:1: error: sizeof applied to a bit-field\n'
                             f'{self.path}:1:3: note: secondary information\n')
        self.assertEqual(result['strict']['observed_error_count'], 1)

    def test_same_lexical_category_does_not_verify_content(self):
        result = self.replay(f'{self.path}:1:1: error: sizeof on a bit-field is permitted\n')
        self.assertEqual(result['strict']['status'], 'NORMAL')
        self.assertFalse(result['positive_production_eligible'])

    def test_one_diagnostic_for_shared_root_is_partial_site_coverage(self):
        second = dict(self.target, target_id='test:1',
                      anchors=[dict(self.target['anchors'][0], offset=7, column=8)])
        result = self.replay(f'{self.path}:1:1: error: sizeof applied to a bit-field\n',
                             oracle=dict(self.oracle, targets=[self.target,second]))
        self.assertIn('TARGET_COVERAGE_INCOMPLETE', result['strict']['anomaly_types'])
        self.assertEqual(result['strict']['missing_targets'], ['test:1'])

    def test_unknown_unlocated_and_extra_errors(self):
        result = self.replay('error: unfamiliar diagnostic text\n')
        self.assertIn('UNPARSED_DIAGNOSTIC', result['strict']['anomaly_types'])
        self.assertEqual(result['strict']['unknown_categories'], 1)
        result = self.replay(f'{self.path}:1:1: error: sizeof applied to a bit-field\n'
                             f'{self.path}:1:3: error: recovery cascade\n')
        self.assertIn('UNEXPECTED_ERROR', result['strict']['anomaly_types'])
        self.assertEqual(compare(None, result['parsed'])['status'], 'ORACLE_INVALID')

    def test_capability_does_not_imply_action_eligibility(self):
        ids = [f'MR{x:02}' for x in range(1,61)]
        registry = dict(entries=[dict(number=x, internal_id=x, enabled=x=='MR05', reason='fixture')
                                 for x in ids])
        rows = {x:{'名称':x,'复用接口':'fixture'} for x in ids}
        caps = capabilities(registry, {'MR05':200}, rows, {'MR05':'6.5.2.1','MR37':'6.5.3.4'},
                            {'MR37'}, 24)
        self.assertEqual(caps['MR05']['native_edit_verified_actions'], 24)
        self.assertFalse(qualify_for_execution(caps['MR37'], 'local_rule_v1')['executable'])
        self.assertFalse(qualify_for_execution(caps['MR05'], 'formal_new_action')['executable'])
        self.assertFalse(qualify_for_execution(caps['MR05'], 'historical_v1',
                         verified_action={'mr':'MR05'})['executable'])
        verified = VerifiedHistoricalAction('test','MR05','S','O','P')
        self.assertTrue(qualify_for_execution(caps['MR05'], 'historical_v1',
                        verified_action=verified)['executable'])

    def test_legacy_oracle_bytes_must_match_supplied_witness(self):
        with self.assertRaisesRegex(ValueError, 'ORACLE_BYTES_WITNESS_MISMATCH'):
            verify_historical_action({}, {'edited': True}, b'{}', {}, {}, {}, None)
