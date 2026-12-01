"""Synthetic-only journal replay for frozen nonzero initialization."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from dataclasses import replace
from edgm_second.bandit_run import decision,update_record,replay
from edgm_second.llm_prior import FusionLinUCB
from edgm_second.linucb import SYNTHETIC
from edgm_second.unified_contract import CandidateAction
from edgm_second.reward_history import canonical
from edgm_second.source_edit import digest
from edgm_second.llm_frozen import freeze
from edgm_second.context_run import ROOT,POOL


class ReplayTests(unittest.TestCase):
    def test_nonzero_prior_all_prefixes_replay_no_provider_or_compiler(self):
        rows=json.loads(POOL.read_text())['valid_candidates'][:2];actions=[CandidateAction.from_record(r) for r in rows];actions[1]=replace(actions[1],semantic_context_signature='second-context')
        features={actions[0].action_id:[1.,0.],actions[1].action_id:[0.,1.]};schema=dict(schema_version='synthetic-llm-prior-v1',dimension=2)
        settings={'seed':20261130,'lambda':.8,'kappa':1.};hashes=dict(pool_sha256='synthetic-pool',feature_schema_sha256='synthetic-schema',feature_vectors_sha256='synthetic-vectors')
        def factory(*args,**kwargs):return FusionLinUCB(*args,theta_prior=[1.,.2],bindings=dict(evidence_kind='SYNTHETIC_PRIOR_VALIDATION'),evidence_kind=SYNTHETIC,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'models').mkdir();h=SimpleNamespace(run_id='synthetic-prior-replay',events=[],attempted={})
            strategy=factory(settings['seed'],features,schema,h.run_id,.8,1.,schema_sha256=hashes['feature_schema_sha256'],vectors_sha256=hashes['feature_vectors_sha256']);remaining=list(actions);updates=[];tip=None
            for i in (1,2):
                a,d=decision(root,strategy,remaining,i,i-1,tip,hashes,root)
                begin=dict(kind='BEGIN',payload=dict(action=a.to_dict(),decision=d));h.events.append(begin);h.attempted[a.action_id]=begin['payload'];remaining.remove(a)
                n=strategy.history.visits.get(a.semantic_context_signature,0);e=1/(1+n)**.5
                reward=dict(round_id=i,run_id=h.run_id,evidence_kind=SYNTHETIC,action_id=a.action_id,semantic_context_signature=a.semantic_context_signature,prior_context_visit_count=n,reward_eligible=True,defect_reward=0.,exploration_reward=e,joint_reward=.2*e,eligible_anomaly_signatures=[],feedback_reference='SYNTHETIC_NO_TESTFEEDBACK',reward_ineligible_reason=None)
                tip=digest(canonical(reward));h.events.append(dict(kind='COMPLETE',event_hash=tip,payload=dict(action_id=a.action_id,reward=reward)))
                updates.append(update_record(root,strategy,reward,i,tip,d['model_before_reference'],d['model_before_sha256']))
            expected=canonical(strategy.snapshot());state=root/'models/state_002.json';saved=state.read_bytes();state.unlink()
            with patch('subprocess.run',side_effect=AssertionError('no real compiler')),patch('edgm_second.llm_provider.ChatProvider.generate',side_effect=AssertionError('no LLM during recovery')):
                restored,_,replayed,n,_=replay(root,h,actions,schema,features,settings,hashes,root,factory)
            self.assertEqual(n,2);self.assertEqual(expected,canonical(restored.snapshot()));self.assertEqual(state.read_bytes(),saved);self.assertEqual(updates,replayed)
            initial=json.loads((root/'models/state_000.json').read_text());self.assertEqual(initial['b'],[1.,.2]);self.assertEqual(initial['model_update_count'],0);self.assertFalse(initial['valid_context_visits'])
            with self.assertRaises(ValueError):restored.observe(h.events[-1]['payload']['reward'])
            state.write_bytes(saved+b' ')
            with self.assertRaises(ValueError):replay(root,h,actions,schema,features,settings,hashes,root,factory)

    def test_fake_receipts_cannot_be_promoted_to_real_freeze(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'real_llm').mkdir();(root/'llm_input_manifest.json').write_text(json.dumps(dict(actions=[])));(root/'real_llm/response_index.json').write_text(json.dumps(dict(evidence_kind='LLM_TEST_DOUBLE',actions=[])))
            with self.assertRaisesRegex(ValueError,'REAL_LLM_OUTPUT'):freeze(root,root/'missing-review.json')

if __name__=='__main__':unittest.main()
