"""Synthetic boundary tests plus existing real-receipt identity checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgm_second import stage8b
from edgm_second.joint_reward import qualify


class FullPoolBoundaryTests(unittest.TestCase):
    def test_exploration_evidence_rejected_by_production_contract(self):
        with self.assertRaisesRegex(ValueError, 'PRODUCTION_REQUIRES_ONLINE_REAL'):
            qualify({'evidence_kind': stage8b.KIND}, None, stage8b.RUN)

    def test_registry_rejects_changed_program_before_entry_compiles_it(self):
        with patch.object(stage8b.Stage7BRegistry, 'generate', return_value=({}, b'changed')):
            registry = object.__new__(stage8b.BoundRegistry)
            registry.expected_p1 = stage8b.digest(b'planned')
            with self.assertRaisesRegex(ValueError, 'FROZEN_P1_CHANGED'):
                registry.generate(None)

    def test_plan_requires_fixed_arguments_and_hashes(self):
        with TemporaryDirectory() as directory, patch.object(stage8b, 'BASE', Path(directory)):
            root = Path(directory)
            plan = dict(run_id=stage8b.RUN, flags=[*stage8b.FLAGS, '-Werror'],
                        environment_sha256='', artifacts={})
            (root / 'full_exploration_plan.json').write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError, 'EXPLORATION_PLAN_INTEGRITY'):
                stage8b.verified_plan()

    def test_completed_receipt_is_never_recompiled(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            action = type('FixtureAction', (), {'action_id': 'fixture'})()
            artifact = root / 'execution' / action.action_id
            artifact.mkdir(parents=True)
            (artifact / 'TestFeedback.json').write_text('{}')
            with (patch.object(stage8b, 'BASE', root),
                  patch.object(stage8b, 'registry', type('FixtureRegistry', (), {})(), create=True),
                  patch.object(stage8b, 'env', {}, create=True),
                  patch.object(stage8b, 'checked_feedback', return_value={'run_id': stage8b.RUN}),
                  patch.object(stage8b, 'online') as run):
                self.assertTrue(stage8b.execute((action, {'p1_sha256': 'fixture'}))['reused'])
                run.assert_not_called()
