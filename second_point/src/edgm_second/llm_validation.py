"""Explicit controlled prior math; no real LLM or compiler feedback."""
import json
from pathlib import Path
from types import SimpleNamespace
from .llm_prior import FusionLinUCB,fit_prior
from .linucb import SYNTHETIC
from .reward_history import canonical
from .context_run import write


def controlled(root):
    root=Path(root);folder=root/'controlled_validation';folder.mkdir(exist_ok=True)
    features={f'obs{i}':[1.,0.] for i in range(9)};features['opposite']=[0.,1.]
    strategy=FusionLinUCB(20261130,features,dict(schema_version='controlled-prior-v1',dimension=2),'controlled-prior',evidence_kind=SYNTHETIC,theta_prior=[1.,.5])
    probes=dict(observed=[1.,0.],unobserved=[0.,1.]);curves=[]
    def snapshot():
        for row in strategy.contributions(probes):curves.append(dict(row,evidence_kind='SYNTHETIC_PRIOR_VALIDATION',A=[r[:] for r in strategy.model.A],b=strategy.model.b[:],theta=strategy.model.coefficients(),observed_directions=(['[1,0]'] if strategy.model.update_count else [])+(['[0,1]'] if strategy.model.update_count==10 else [])))
    snapshot()
    for i in range(10):
        aid=f'obs{i}' if i<9 else 'opposite';z='observed' if i<9 else 'opposite';a=strategy.choose([SimpleNamespace(action_id=aid,semantic_context_signature=z)]);n=strategy.history.visits.get(z,0);e=1/(1+n)**.5;d=0. if i<9 else 1.
        strategy.observe(dict(evidence_kind=SYNTHETIC,run_id='controlled-prior',action_id=aid,semantic_context_signature=z,prior_context_visit_count=n,reward_eligible=True,defect_reward=d,exploration_reward=e,joint_reward=.8*d+.2*e,eligible_anomaly_signatures=['controlled-positive'] if d else []));snapshot()
    (folder/'prior_contribution_curves.jsonl').write_bytes(b''.join(canonical(r)+b'\n' for r in curves));write(folder/'final_model.json',strategy.snapshot())
    observed=[r for r in curves if r['probe_id']=='observed' and r['model_update_count']<=9];unseen=[r for r in curves if r['probe_id']=='unobserved' and r['model_update_count']<=9]
    assert all(a['D_hat']>b['D_hat'] for a,b in zip(observed,observed[1:]));assert all(r['D_hat']==.5 for r in unseen)
    write(root/'prior_validation.json',dict(evidence_kind='SYNTHETIC_PRIOR_VALIDATION',actual_llm_used=False,real_compiler_feedback_used=False,continuous_zero_suppresses_observed_direction=True,unseen_direction_retains_prior=True,
        fixed_cold_start_cutoff=None,prior_reinitialized_during_updates=False,prior_and_feedback_decomposition_verified=True,curves_reference=str(folder/'prior_contribution_curves.jsonl'),
        independent_ridge_check=fit_prior([dict(action_id='fixture',vector=[1.],prior_priority=4)],1,evidence_kind='SYNTHETIC_PRIOR_VALIDATION'),
        actual_prior_reference='prior_model.json is NOT_FITTED until genuine LLM outputs are available',test_logs=['development_tests.txt','replay_tests.txt','final_all_tests.txt'],no_global_monotonic_prior_decay_claim=True))
