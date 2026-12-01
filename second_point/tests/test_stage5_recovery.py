import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from edgm_second import bandit_run as driver
from edgm_second.environment import PROJECT
from edgm_second.context_run import write
from edgm_second.context_features import extract,FeatureEncoder
from edgm_second.active_enrichment import enumerate_positions
from edgm_second.aggregate_enrichment import plan
from edgm_second.mr_member_const_aggregate_write import scan
from edgm_second.unified_contract import CandidateAction
from edgm_second.source_edit import digest


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=PROJECT);cls.root=Path(cls.temp.name)
        cls.env=json.loads((PROJECT/'evidence/stage3/environment.json').read_text());cls.rows=[];features=[]
        for name in ('First','Second'):
            folder=cls.root/name;folder.mkdir();s=folder/(name+'.c');s.write_text('int f(int x){return x+1;}')
            ctx,positions,_=enumerate_positions(s,cls.env['runtime']['path']);r,data=plan(ctx,positions[0],'aggregate_direct');p0=folder/'P0.c';p0.write_bytes(data)
            write(folder/'enrichment.json',r);write(folder/'formal_scan.json',scan(p0,cls.env['runtime']['path']))
            row=dict(seed_id=name,candidate_id=name,P0_id=digest(data),mr_id=r['mr_id'],position_id=r['position']['position_id'],enrichment_family='aggregate_direct',semantic_context_signature=r['semantic_context_signature'],directory=str(folder),p0_file=str(p0));cls.rows.append(row)
            features.append(extract(CandidateAction.from_record(row),cls.env['runtime']['path']))
        cls.pool=cls.root/'pool.json';write(cls.pool,dict(valid_candidates=cls.rows));cls.features=cls.root/'features';cls.features.mkdir()
        write(cls.features/'feature_schema.json',FeatureEncoder().schema());(cls.features/'feature_vectors.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in features))
        write(cls.features/'feature_predecision_boundary.json',dict(pool_sha256=digest(cls.pool.read_bytes()),schema_sha256=digest((cls.features/'feature_schema.json').read_bytes()),vectors_sha256=digest((cls.features/'feature_vectors.jsonl').read_bytes())))

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def out(self):return self.root/self.id().split('.')[-1]
    def run_driver(self,out,budget=1):return driver.run(out,budget=budget,pool_path=self.pool,feature_root=self.features)

    def test_real_completed_resume_matches_without_compilation(self):
        out=self.out();s=self.run_driver(out,2);names=['journal.jsonl','final_model.json','model_updates.jsonl','final_history.json','rewards.jsonl','decisions.jsonl'];before={n:digest((out/n).read_bytes()) for n in names}
        self.assertEqual(s['model_update_count'],2);self.assertTrue(s['b_all_zero']);self.assertTrue(s['theta_all_zero'])
        with patch.object(driver,'online',side_effect=AssertionError('must not recompile')):self.assertEqual(self.run_driver(out,2),s)
        self.assertEqual(before,{n:digest((out/n).read_bytes()) for n in names})

    def test_reward_committed_before_model_update_recovered_once(self):
        out=self.out()
        with patch.object(driver,'update_record',side_effect=KeyboardInterrupt('after reward durable')):
            with self.assertRaises(KeyboardInterrupt):self.run_driver(out)
        self.assertFalse((out/'models/state_001.json').exists())
        with patch.object(driver,'online',side_effect=AssertionError('do not compile completed feedback twice')):s=self.run_driver(out)
        self.assertEqual(s['model_update_count'],1);self.assertEqual(len((out/'model_updates.jsonl').read_text().splitlines()),1)

    def test_model_updated_before_snapshot_save_recovered_once(self):
        out=self.out();original=driver.model_state
        def interrupt(root,strategy,completed,tip):
            if completed==1:raise KeyboardInterrupt('updated in memory, no cache yet')
            return original(root,strategy,completed,tip)
        with patch.object(driver,'model_state',side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):self.run_driver(out)
        with patch.object(driver,'online',side_effect=AssertionError('no duplicate compiler')):s=self.run_driver(out)
        self.assertEqual(s['model_update_count'],1)

    def test_model_saved_before_export_recovery(self):
        out=self.out()
        with patch.object(driver,'checkpoint_exports',side_effect=KeyboardInterrupt('after saved model')):
            with self.assertRaises(KeyboardInterrupt):self.run_driver(out)
        expected=(out/'models/state_001.json').read_bytes()
        with patch.object(driver,'online',side_effect=AssertionError('no duplicate compiler')):s=self.run_driver(out)
        self.assertEqual(s['model_update_count'],1);self.assertEqual((out/'models/state_001.json').read_bytes(),expected)

    def test_pending_decision_without_feedback_is_invalid_no_matrix_update(self):
        out=self.out()
        def interrupt(action,folder,*args,**kwargs):Path(folder).mkdir();raise KeyboardInterrupt('partial execution')
        with patch.object(driver,'online',side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):self.run_driver(out)
        with patch.object(driver,'online',side_effect=AssertionError('no silent retry')):s=self.run_driver(out)
        self.assertEqual(s['model_update_count'],0);self.assertEqual(s['reward_eligible_actions'],0)
        model=json.loads((out/'final_model.json').read_text());self.assertFalse(model['valid_context_visits'])
        self.assertEqual(model['A'],[[float(i==j) for j in range(44)] for i in range(44)])

    def test_offline_audit_rejects_active_writer(self):
        import fcntl
        from edgm_second.bandit_evaluation import audit
        root=self.out();out=root/'contextual_bandit';out.mkdir(parents=True)
        with (out/'.writer.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError,'AUDIT_REQUIRES_CLOSED_RUN'):audit(root)

    def test_corrupt_snapshot_final_model_journal_and_namespace_fail_closed(self):
        out=self.out();self.run_driver(out)
        for filename in ('models/state_001.json','final_model.json','journal.jsonl','model_updates.jsonl'):
            path=out/filename;before=path.read_bytes();path.write_bytes(before+b' ')
            try:
                with self.assertRaises((ValueError,json.JSONDecodeError)):self.run_driver(out)
            finally:path.write_bytes(before)
        with self.assertRaises(ValueError):driver.run(out,budget=1,kappa=0,pool_path=self.pool,feature_root=self.features)
        before=json.loads((out/'final_model.json').read_text());self.assertEqual(before['evidence_kind'],'ONLINE_REAL');self.assertNotEqual(before['run_id'],'synthetic-run')

if __name__=='__main__':unittest.main()
