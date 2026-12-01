import copy
import json
import math
from pathlib import Path
import random
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from edgm_second.linucb import SharedLinearModel,LinUCB,SYNTHETIC,cholesky,solve,parameters
from edgm_second.joint_reward import RewardLogicHarness
from edgm_second.reward_history import canonical
from edgm_second.source_edit import digest
from edgm_second.random_baseline import UniformRandom


def action(aid,z=None):return SimpleNamespace(action_id=aid,semantic_context_signature=z or aid)


def synthetic_strategy(features,seed=1,weight=.8,kappa=1.,**kw):return LinUCB(seed,features,dict(schema_version='synthetic-schema-v1',dimension=len(next(iter(features.values())))),'synthetic-run',weight,kappa,evidence_kind=SYNTHETIC,**kw)


def outcome(s,a,d=0,*,valid=True,e=None,r=None):
    n=s.history.visits.get(a.semantic_context_signature,0);exploration=1/math.sqrt(1+n)
    return dict(schema_version='synthetic-bandit-reward-v1',evidence_kind=SYNTHETIC,run_id='synthetic-run',action_id=a.action_id,semantic_context_signature=a.semantic_context_signature,prior_context_visit_count=n,
        reward_eligible=valid,defect_reward=d if valid else None,exploration_reward=(exploration if e is None else e) if valid else None,
        joint_reward=(.8*d+.2*exploration if r is None else r) if valid else None,eligible_anomaly_signatures=['fixture'] if d else [])


class LinUCBTests(unittest.TestCase):
    def test_identity_zero_prior_and_arbitrary_dimensions(self):
        for d in (1,2,7,44):
            m=SharedLinearModel(d);self.assertEqual(m.b,[0.]*d);self.assertEqual(m.coefficients(),[0.]*d)
            self.assertEqual(m.A,[[float(i==j) for j in range(d)] for i in range(d)])
            self.assertEqual(m.score_context([1.]*d),(0.,math.sqrt(d)))

    def test_manual_linear_solve_residual_and_score(self):
        a=[[4.,1.],[1.,3.]];x=solve(cholesky(a),[1.,2.]);self.assertAlmostEqual(x[0],1/11);self.assertAlmostEqual(x[1],7/11)
        m=SharedLinearModel(2);m.A=a;m.b=[1.,2.];mean,u=m.score_context([1.,0.]);self.assertAlmostEqual(mean,1/11);self.assertAlmostEqual(u,math.sqrt(3/11))
        s=synthetic_strategy({'a':[3.,4.]},weight=.8,kappa=1);s.choose([action('a')]);v=s.last_decision['selected'];self.assertEqual(v['D_hat'],0);self.assertEqual(v['uncertainty'],5);self.assertAlmostEqual(v['final_score'],4.2)

    def test_single_multiple_updates_and_positive_feedback(self):
        m=SharedLinearModel(2);m.update([1.,2.],1);self.assertEqual(m.A,[[2.,2.],[2.,5.]]);self.assertEqual(m.b,[1.,2.]);m.update([2.,0.],.2)
        self.assertEqual(m.A,[[6.,2.],[2.,5.]]);self.assertEqual(m.b,[1.4,2.]);self.assertEqual(m.update_count,2)

    def test_zero_D_still_updates_A_only(self):
        m=SharedLinearModel(2);before=m.snapshot();m.update([1.,0.],0);self.assertNotEqual(before['A'],m.A);self.assertEqual(m.b,[0.,0.]);self.assertEqual(m.coefficients(),[0.,0.])

    def test_E_R_not_used_to_update_b(self):
        a=synthetic_strategy({'a':[1.,0.]});b=synthetic_strategy({'a':[1.,0.]});aa=a.choose([action('a')]);bb=b.choose([action('a')])
        # Different E arises from actual different prefix counts; R is never the target.
        b.history.visits['a']=3
        a.observe(outcome(a,aa,1,r=0.1));b.observe(outcome(b,bb,1,r=0.9))
        self.assertEqual(a.model.snapshot(),b.model.snapshot())

    def test_uncertainty_decreases_repeated_direction(self):
        m=SharedLinearModel(2);values=[]
        for _ in range(5):values.append(m.score_context([1.,0.])[1]);m.update([1.,0.],0)
        self.assertTrue(all(a>b for a,b in zip(values,values[1:])));self.assertEqual(m.score_context([0.,1.])[1],1)

    def test_positive_reward_shared_with_other_context(self):
        m=SharedLinearModel(2);m.update([1.,0.],1);self.assertGreater(m.score_context([.9,.1])[0],0);self.assertEqual(m.score_context([0.,1.])[0],0)

    def test_lambda_kappa_endpoints(self):
        for weight,kappa,expected in [(0,7,1),(1,0,0),(.8,0,.2),(1,1,2)]:
            s=synthetic_strategy({'a':[2.]},weight=weight,kappa=kappa);s.choose([action('a')]);self.assertAlmostEqual(s.last_decision['selected']['final_score'],expected)

    def test_prior_interface_and_no_probability_clipping(self):
        s=synthetic_strategy({'a':[2.]},theta_prior=[-3.]);s.choose([action('a')]);self.assertEqual(s.last_decision['selected']['D_hat'],-6)
        m=SharedLinearModel(1,[3.]);self.assertEqual(m.score_context([2.])[0],6)

    def test_parameters_dimension_missing_nonfinite(self):
        for v in (True,-1,float('nan'),float('inf'),'1'):
            with self.assertRaises(ValueError):parameters(kappa=v)
        for v in (True,-1,1.1,float('nan'),float('inf'),'1'):
            with self.assertRaises(ValueError):parameters(weight=v)
        for d in (True,0,-1,1.5):
            with self.assertRaises(ValueError):SharedLinearModel(d)
        for x in (None,[1],[1,float('nan')],[True,0],[float('inf'),0],['a',0]):
            with self.assertRaises(ValueError):SharedLinearModel(2).score_context(x)
        s=synthetic_strategy({'a':[1.]})
        with self.assertRaises(ValueError):s.choose([action('missing')])

    def test_nonsymmetric_indefinite_and_overflow_fail_closed(self):
        for matrix in ([[1,2],[0,1]],[[1,2],[2,1]],[[0]],[[float('nan')]],[[1,0]]):
            with self.assertRaises(ValueError):cholesky(matrix)
        m=SharedLinearModel(1);before=m.snapshot()
        with self.assertRaises(ValueError):m.update([1e308],1)
        self.assertEqual(before,m.snapshot())

    def test_ties_reproducible_recorded_and_no_replacement(self):
        features={str(i):[1.,0.] for i in range(12)};a=synthetic_strategy(features);b=synthetic_strategy(features);pool=[action(k,'shared') for k in features]
        for _ in range(12):
            x=a.choose(pool);y=b.choose(pool);self.assertEqual(x.action_id,y.action_id);self.assertEqual(a.last_decision,b.last_decision)
            self.assertIn(x.action_id,a.last_decision['tie_action_ids']);a.observe(outcome(a,x));b.observe(outcome(b,y))
        with self.assertRaises(ValueError):a.choose(pool)

    def test_invalid_feedback_no_update_duplicate_and_isolation(self):
        s=synthetic_strategy({'a':[1.]});a=s.choose([action('a')]);before=s.model.snapshot();s.observe(outcome(s,a,valid=False));self.assertEqual(before,s.model.snapshot());self.assertFalse(s.history.visits)
        with self.assertRaises(ValueError):s.observe(outcome(s,a))
        t=synthetic_strategy({'a':[1.]});a=t.choose([action('a')]);r=outcome(t,a);r['evidence_kind']='ONLINE_REAL'
        with self.assertRaises(ValueError):t.observe(r)
        r['evidence_kind']=SYNTHETIC;r['run_id']='other'
        with self.assertRaises(ValueError):t.observe(r)

    def test_no_future_feedback_reads_and_actual_feedback_changes_choice(self):
        features={'a':[1.,0.],'related':[1.,0.],'other':[0.,1.]};s=synthetic_strategy(features,kappa=0)
        with patch.object(Path,'read_text',side_effect=AssertionError('strategy cannot read future files')),patch('subprocess.run',side_effect=AssertionError('no compilers')):
            a=s.choose([action('a')]);s.observe(outcome(s,a,1));chosen=s.choose([action('related'),action('other')]);self.assertEqual(chosen.action_id,'related')
        z=synthetic_strategy(features,kappa=0);a=z.choose([action('a')]);z.observe(outcome(z,a,0));z.history.visits['related']=3
        self.assertEqual(z.choose([action('related'),action('other')]).action_id,'other')

    def test_snapshot_json_finite_and_config_binding(self):
        s=synthetic_strategy({'a':[1.,0.]});a=s.choose([action('a')]);s.observe(outcome(s,a,1));value=json.loads(canonical(s.snapshot()));self.assertEqual(value['model_update_count'],1);self.assertEqual(value['feature_dimension'],2);self.assertEqual(value['evidence_kind'],SYNTHETIC)
        self.assertEqual(value['theta'],s.model.coefficients())

    def test_nonfinite_reward_rejected_before_mutation(self):
        for key in ('defect_reward','exploration_reward','joint_reward'):
            s=synthetic_strategy({'a':[1.]});a=s.choose([action('a')]);before=canonical(s.snapshot());r=outcome(s,a);r[key]=float('nan')
            with self.assertRaises(ValueError):s.observe(r)
            self.assertEqual(before,canonical(s.snapshot()))

    def test_compiler_free_synthetic_experiments_deterministic(self):
        from edgm_second.synthetic_bandit import run
        with tempfile.TemporaryDirectory() as tmp:
            one=Path(tmp)/'one';two=Path(tmp)/'two'
            with patch('subprocess.run',side_effect=AssertionError('synthetic cannot compile')):
                a=run(one);b=run(two)
            self.assertEqual(a,b);self.assertTrue(a['counterfactual']['choice_changed']);self.assertTrue(a['positive']['all_three_unknown_directions_explored']);self.assertTrue(a['zero']['b_all_zero'])
            self.assertEqual((one/'positive/decisions_and_updates.jsonl').read_bytes(),(two/'positive/decisions_and_updates.jsonl').read_bytes())

    def test_random_old_sequence_unchanged(self):
        a=UniformRandom(20261130);rng=random.Random(20261130);pool=list(range(398))
        for _ in range(100):
            x=a.choose(pool);self.assertEqual(x,pool[rng.randrange(len(pool))]);a.observe({'not':'learning'});pool.remove(x)

if __name__=='__main__':unittest.main()
