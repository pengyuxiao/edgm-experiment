import copy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace
from edgm_second.environment import PROJECT
from edgm_second.context_features import FeatureEncoder,extract,group_operator
from edgm_second.context_run import analyze
from edgm_second.joint_reward import RewardLogicHarness,components,policy,qualify
from edgm_second.reward_history import RewardHistory,preview_exploration_reward
from edgm_second.random_baseline import UniformRandom,state_hash
from edgm_second.unified_contract import CandidateAction
from edgm_second.unified_execution import online
from edgm_second.active_enrichment import enumerate_positions
from edgm_second.aggregate_enrichment import plan
from edgm_second.mr_member_const_aggregate_write import scan
from edgm_second.source_edit import digest


class ContextRewardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(dir=PROJECT);cls.root=Path(cls.tmp.name)
        cls.env=json.loads((PROJECT/'evidence/stage3/environment.json').read_text());cls.actions=[];cls.feedback=[]
        for name in ('A','B','Invalid'):
            folder=cls.root/name;folder.mkdir();s=folder/(name+'.c');s.write_text('int f(int x){if(x>0)return x+1;return 0;}')
            ctx,positions,_=enumerate_positions(s,cls.env['runtime']['path']);r,data=plan(ctx,positions[0],'aggregate_direct')
            p0=folder/'P0.c';p0.write_bytes(data);(folder/'enrichment.json').write_text(json.dumps(r))
            (folder/'formal_scan.json').write_text(json.dumps(scan(p0,cls.env['runtime']['path'])))
            action=CandidateAction.from_record(dict(seed_id=name,candidate_id=name,P0_id=digest(data),mr_id=r['mr_id'],position_id=r['position']['position_id'],enrichment_family='aggregate_direct',semantic_context_signature=r['semantic_context_signature'],directory=str(folder),p0_file=str(p0)))
            cls.actions.append(action)
            if name=='Invalid':p0.unlink()
            f=online(action,folder/'execution',cls.env,{},'stage4-unit-real')
            cls.feedback.append(folder/'execution'/'TestFeedback.json')
        cls.a,cls.b,cls.invalid=cls.actions

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def history(self,name='history',run='stage4-unit-real',weight=.8):return RewardHistory(self.root/(self.id().split('.')[-1]+name+'.jsonl'),run,weight)

    def test_encoder_fixed_finite_unknown_missing(self):
        e=FeatureEncoder();v=e.encode({'mr_id':'FUTURE'})
        self.assertEqual(len(v),44);self.assertEqual(v,e.encode({'mr_id':'FUTURE'}))
        for i,d in enumerate(e.dimensions):
            if d['name']=='mr_id=UNKNOWN':self.assertEqual(v[i],1)
            if d['name']=='original_ast_depth:missing':self.assertEqual(v[i],1)
        self.assertTrue(all(math.isfinite(x) for x in v));json.dumps(e.schema())

    def test_numeric_caps_and_bad_inputs(self):
        e=FeatureEncoder();v=e.encode({'original_ast_depth':1000});i=next(i for i,d in enumerate(e.dimensions) if d['name']=='original_ast_depth');self.assertEqual(v[i],1)
        for value in (float('nan'),float('inf'),-1,True,'1'):
            with self.assertRaises(ValueError):e.encode({'original_ast_depth':value})
        with self.assertRaises(ValueError):e.encode({'in_if_condition':1})

    def test_extension_explicit_schema_no_unused_dimensions(self):
        e=FeatureEncoder();v=e.encode({});self.assertEqual(len(e.append_block(v,[.3],declared_dimension=1,block_schema='llm-future-v1')['vector']),45)
        with self.assertRaises(ValueError):e.append_block(v,[],declared_dimension=1,block_schema='x')
        with self.assertRaises(ValueError):e.append_block(v,[float('nan')],declared_dimension=1,block_schema='x')

    def test_real_ast_predecision_no_compiler_p1_or_feedback_reads(self):
        original=Path.read_bytes;original_text=Path.read_text;reads=[]
        def guard_bytes(path,*args,**kwargs):
            self.assertNotIn(path.name,('P1.c','Oracle.json','TestFeedback.json','compilation.json'));reads.append(str(path));return original(path,*args,**kwargs)
        def guard_text(path,*args,**kwargs):
            self.assertNotIn(path.name,('P1.c','Oracle.json','TestFeedback.json','compilation.json'));return original_text(path,*args,**kwargs)
        with patch('subprocess.run',side_effect=AssertionError('compiler forbidden')),patch.object(Path,'read_bytes',guard_bytes),patch.object(Path,'read_text',guard_text):
            a=extract(self.a,self.env['runtime']['path']);b=extract(self.a,self.env['runtime']['path'])
        self.assertEqual(a,b);self.assertEqual(a['facts']['target_count'],1);self.assertEqual(a['raw_facts']['runtime_semantic_path_length'],None)
        self.assertNotIn(self.a.action_id,FeatureEncoder().schema()['excluded'])
        self.assertTrue(reads)

    def test_ast_id_not_encoded_and_mapping_tamper_rejected(self):
        a=extract(self.a,self.env['runtime']['path']);b=extract(self.b,self.env['runtime']['path']);self.assertEqual(a['vector'],b['vector'])
        with self.assertRaises(ValueError):extract(replace(self.a,semantic_context_signature='wrong'),self.env['runtime']['path'])
        result=analyze([a,b]);self.assertEqual(result['unique_vectors_without_mr_family'],1)

    def test_frozen_pool_five_family_real_ast_smoke(self):
        rows=json.loads((PROJECT/'evidence/stage2h/combined_candidate_pool.json').read_text())['valid_candidates']
        self.assertEqual(len(rows),398);families=list(dict.fromkeys(r['enrichment_family'] for r in rows));self.assertEqual(len(families),5)
        saved=PROJECT/'evidence/stage4/feature_vectors.jsonl'
        cached={r['action_id']:r for r in map(json.loads,saved.read_text().splitlines())} if saved.exists() else {}
        for family in families:
            action=CandidateAction.from_record(next(r for r in rows if r['enrichment_family']==family))
            with patch('subprocess.run',side_effect=AssertionError('feature compiler forbidden')):r=extract(action,self.env['runtime']['path'])
            self.assertEqual(len(r['vector']),44);self.assertTrue(r['evidence']['decision_time_only'])
            if action.action_id in cached:self.assertEqual(r,cached[action.action_id])
        if cached:
            self.assertEqual(len(cached),398)
            for r in cached.values():self.assertEqual(r['vector'],FeatureEncoder().encode(r['facts']))

    def test_operator_groups(self):
        self.assertEqual(group_operator('<<'),'bitwise');self.assertEqual(group_operator('=='),'comparison');self.assertEqual(group_operator('future'),'OTHER')

    def test_logic_normal_new_repeated_multi_cap(self):
        h=RewardLogicHarness();self.assertEqual(h.consume('z')['defect_reward'],0)
        self.assertEqual(h.consume('z',['a'])['defect_reward'],1)
        self.assertEqual(h.consume('z',['a'])['defect_reward'],.2)
        self.assertEqual(h.consume('z',['a','b','c'])['defect_reward'],1)
        self.assertEqual(h.evidence_kind,'REWARD_LOGIC_FIXTURE')

    def test_exploration_numeric_examples_and_monotonic(self):
        expected={0:1,1:1/math.sqrt(2),3:.5,15:.25,99:.1}
        for count,value in expected.items():self.assertAlmostEqual(components(count,[],set())['exploration_reward'],value)
        es=[components(i,[],set())['exploration_reward'] for i in range(100)]
        self.assertTrue(all(a>b for a,b in zip(es,es[1:])))

    def test_invalid_logic_no_counts_or_rewards(self):
        h=RewardLogicHarness();r=h.consume('z',['new'],valid=False)
        self.assertIsNone(r['joint_reward']);self.assertEqual(h.visits,{});self.assertEqual(h.seen,set())

    def test_lambda_endpoints_and_invalid_parameters(self):
        self.assertEqual(components(3,['new'],set(),0)['joint_reward'],.5)
        self.assertEqual(components(3,['new'],set(),1)['joint_reward'],1)
        for w in (-1,1.1,True,None,'0.8',float('nan'),float('inf')):
            with self.assertRaises(ValueError):policy(w)
        for n in (-1,True,1.5):
            with self.assertRaises(ValueError):components(n,[],set())

    def test_new_before_history_append_run_isolation(self):
        h=RewardLogicHarness();h2=RewardLogicHarness()
        self.assertEqual(h.consume('z',['a'])['new_anomaly_signatures'],['a'])
        self.assertEqual(h.consume('z',['a'])['repeated_anomaly_signatures'],['a'])
        self.assertEqual(h2.consume('z',['a'])['defect_reward'],1)

    def test_real_normal_preview_shared_signature_and_once_only(self):
        h=self.history();self.assertEqual(self.a.semantic_context_signature,self.b.semantic_context_signature)
        for index,action in enumerate((self.a,self.b)):
            preview=preview_exploration_reward(action,h);h.begin(action,dict(round_id=index+1));r=h.consume(action,self.feedback[index]);self.assertTrue(r['reward_eligible']);self.assertEqual(r['exploration_reward'],preview);self.assertEqual(r['defect_reward'],0);self.assertEqual(r['prior_context_visit_count'],index)
        self.assertEqual(len(h.seen),0);self.assertEqual(h.visits[self.a.semantic_context_signature],2)
        with self.assertRaises(ValueError):h.consume(self.b,self.feedback[1])
        with self.assertRaises(ValueError):h.begin(self.a,dict(round_id=3))

    def test_actual_generation_failure_attempt_retained_null_reward(self):
        h=self.history();h.begin(self.invalid,dict(round_id=1));r=h.consume(self.invalid,self.feedback[2])
        self.assertFalse(r['reward_eligible']);self.assertIsNone(r['defect_reward']);self.assertIsNone(r['exploration_reward']);self.assertIsNone(r['joint_reward']);self.assertFalse(h.visits);self.assertIn(self.invalid.action_id,h.failures)
        self.assertIn(self.invalid.action_id,h.consumed);self.assertNotIn(self.invalid.action_id,h.succeeded)

    def test_historical_and_stage3_synthetic_never_contaminate_history(self):
        rows=[json.loads(line) for line in (PROJECT/'evidence/stage3/test_feedback.jsonl').read_text().splitlines()]
        for kind in ('HISTORICAL_REPLAY','SYNTHETIC_FIXTURE'):
            row=next(r for r in rows if r['evidence_kind']==kind)
            with self.assertRaisesRegex(ValueError,'ONLINE_REAL'):qualify(row,self.a,'stage4-unit-real')
        h=self.history();h.begin(self.a,dict(round_id=1));original=h.snapshot();f=self.root/'historical-rejection.json';f.write_text(json.dumps(next(r for r in rows if r['evidence_kind']=='HISTORICAL_REPLAY')))
        with self.assertRaises(ValueError):h.consume(self.a,f)
        self.assertEqual(h.snapshot(),original)

    def test_run_identity_and_weight_resume_rejected(self):
        h=self.history();h.begin(self.a,dict(round_id=1))
        with self.assertRaises(ValueError):RewardHistory(h.path,'another-run')
        with self.assertRaises(ValueError):RewardHistory(h.path,h.run_id,.5)
        other=self.history('other',run='other');other.begin(self.a,dict(round_id=1))
        with self.assertRaises(ValueError):other.consume(self.a,self.feedback[0])

    def test_pending_and_completed_recovery_no_duplicate_rewards(self):
        h=self.history();h.begin(self.a,dict(round_id=1));restored=RewardHistory(h.path,h.run_id)
        self.assertEqual(restored.snapshot(),h.snapshot());self.assertIn(self.a.action_id,restored.snapshot()['pending_actions'])
        r=restored.consume(self.a,self.feedback[0]);again=RewardHistory(h.path,h.run_id)
        self.assertEqual(restored.snapshot(),again.snapshot());self.assertEqual(again.records,[r])
        with self.assertRaises(ValueError):again.consume(self.a,self.feedback[0])

    def test_journal_tamper_and_feedback_change_detected(self):
        h=self.history();h.begin(self.a,dict(round_id=1));h.consume(self.a,self.feedback[0]);original=h.path.read_bytes()
        data=h.path.read_text().replace('"round_id":1','"round_id":9');h.path.write_text(data)
        with self.assertRaises(ValueError):RewardHistory(h.path,h.run_id)
        h.path.write_bytes(original);feedback=self.feedback[0];saved=feedback.read_bytes()
        try:
            feedback.write_bytes(saved+b' ')
            with self.assertRaises(ValueError):RewardHistory(h.path,h.run_id)
        finally:feedback.write_bytes(saved)

    def test_unreviewed_real_or_contract_only_never_gets_D(self):
        # Test only the conservative gate using separately typed logic fixtures;
        # existing synthetic TestFeedback remains synthetic and is rejected above.
        from edgm_second.joint_reward import VERSION
        self.assertEqual(VERSION,'joint-reward-v1')
        f=json.loads(self.feedback[0].read_text());self.assertTrue(qualify(f,self.a,'stage4-unit-real')[0]);self.assertFalse(qualify(f,self.a,'stage4-unit-real')[1])
        p=policy();self.assertIn('contract-only location/partial coverage differences',p['excluded'])

    def test_explicit_policy_fixture_gate_requires_substantive_review(self):
        from edgm_second.joint_reward import assess_anomaly
        anomaly=dict(evidence_status='REWARD_LOGIC_FIXTURE',reproduction_status='STABLE_THREE_OBSERVATIONS',review_status='REPRODUCIBLE_CANDIDATE',signature=dict(signature='fixture-pattern'),anomaly_types=['TARGET_LOCATION_MISMATCH'])
        basis_path=self.root/'fixture-semantic-review.txt';basis_path.write_text('Artificial qualification-policy branch; NOT real compiler evidence.')
        basis=dict(reviewed=True,substantive_semantic_anomaly=True,strict_contract_only=False,analyst='fixture',analysis='fictional policy input only',evidence_reference=str(basis_path),evidence_sha256=digest(basis_path.read_bytes()),anomaly_signature='fixture-pattern')
        self.assertIsNotNone(assess_anomaly(anomaly,basis))
        self.assertIsNone(assess_anomaly(anomaly,basis,expected_kind='REWARD_LOGIC_FIXTURE'))
        for changed in ({},{**basis,'strict_contract_only':True},{**basis,'substantive_semantic_anomaly':False},{**basis,'evidence_sha256':'bad'},{**basis,'anomaly_signature':'other'}):
            self.assertIsNotNone(assess_anomaly(anomaly,changed,expected_kind='REWARD_LOGIC_FIXTURE'))
        for changed in ({**anomaly,'reproduction_status':'UNSTABLE'},{**anomaly,'review_status':'TOOL_OR_ORACLE_ISSUE'},{**anomaly,'anomaly_types':['COMPILER_CRASH']}):
            self.assertIsNotNone(assess_anomaly(changed,basis,expected_kind='REWARD_LOGIC_FIXTURE'))

    def test_random_uniform_without_replacement_repeatable(self):
        pool=list(range(398));a=UniformRandom(20261130);b=UniformRandom(20261130);selected=[]
        for _ in range(100):
            self.assertEqual(state_hash(a),state_hash(b));x=a.choose(pool);self.assertEqual(x,b.choose(pool));selected.append(x);pool.remove(x)
        self.assertEqual(len(set(selected)),100)
        with self.assertRaises(ValueError):a.choose([])

    def test_actual_driver_resume_completed_and_pending_without_recompile(self):
        from edgm_second import random_baseline as driver
        root=self.root/(self.id().split('.')[-1]);root.mkdir();pool_path=root/'pool.json';rows=[]
        for a in (self.a,self.b):rows.append(dict(a.candidate_identity,directory=str(Path(a.provenance_reference).parent),p0_file=a.p0_file))
        pool_path.write_text(json.dumps(dict(valid_candidates=rows)))
        features=[extract(a,self.env['runtime']['path']) for a in (self.a,self.b)]
        (root/'feature_vectors.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in features));(root/'feature_schema.json').write_text(json.dumps(FeatureEncoder().schema()))
        import time
        (root/'feature_predecision_boundary.json').write_text(json.dumps(dict(completed_ns=time.time_ns(),pool_sha256=digest(pool_path.read_bytes()),vectors_sha256=digest((root/'feature_vectors.jsonl').read_bytes()),schema_sha256=digest((root/'feature_schema.json').read_bytes()))))
        out=root/'random_baseline'
        with patch.object(driver,'POOL',pool_path):
            initial=driver.run(out,budget=1,pool_path=pool_path)
            with patch.object(driver,'online',side_effect=AssertionError('completed must not compile twice')):self.assertEqual(driver.run(out,budget=1),initial)
            journal=out/'journal.jsonl';lines=journal.read_text().splitlines(True);journal.write_text(lines[0])
            with patch.object(driver,'online',side_effect=AssertionError('persisted feedback must be consumed without compile')):recovered=driver.run(out,budget=1)
            self.assertEqual(recovered,initial)
            self.assertEqual(len((out/'rewards.jsonl').read_text().splitlines()),1)
            with self.assertRaises(ValueError):driver.run(out,budget=2)
            # Simulate interruption after compilation but before TestFeedback commit.
            journal.write_text(lines[0]);feedback=out/'round_001/execution/TestFeedback.json';feedback.unlink()
            with patch.object(driver,'online',side_effect=AssertionError('partial execution must not be retried')):interrupted=driver.run(out,budget=1)
            self.assertEqual(interrupted['reward_eligible_actions'],0);self.assertEqual(interrupted['attempted_actions'],1)
            reward=json.loads((out/'rewards.jsonl').read_text());self.assertIsNone(reward['joint_reward']);self.assertFalse(json.loads((out/'final_history.json').read_text())['valid_context_visits'])

    def test_real_online_no_stability_rewards_as_extra_rounds(self):
        f=json.loads(self.feedback[0].read_text());self.assertEqual(f['reproduction_status'],'NOT_REQUIRED')
        h=self.history();h.begin(self.a,dict(round_id=1));h.consume(self.a,self.feedback[0]);self.assertEqual(len(h.records),1);self.assertEqual(sum(h.visits.values()),1)

if __name__=='__main__':unittest.main()
