"""Compiler-free controlled learning; never a production feedback producer."""
import json
from pathlib import Path
from types import SimpleNamespace
from .linucb import LinUCB,SYNTHETIC
from .joint_reward import RewardLogicHarness
from .reward_history import canonical
from .context_run import write


def learning_case(root,all_zero=False):
    features={f'axis_{j}_item_{i}':[float(k==j) for k in range(3)] for i in range(8) for j in range(3)}
    actions=[SimpleNamespace(action_id=aid,semantic_context_signature='axis_'+aid.split('_')[1]) for aid in features]
    schema=dict(schema_version='synthetic-orthogonal-v1',dimension=3)
    strategy=LinUCB(20261130,features,schema,'synthetic-controlled',evidence_kind=SYNTHETIC)
    harness=RewardLogicHarness();rows=[];remaining=list(actions)
    # Hidden rule is an outcome provider: not passed to the policy or initial b.
    def hidden(action):return [] if all_zero or action.semantic_context_signature!='axis_0' else ['synthetic-high-pattern']
    for round_id in range(1,19):
        before=strategy.snapshot();action=strategy.choose(remaining);proof=strategy.last_decision
        reward=harness.consume(action.semantic_context_signature,hidden(action))
        adapted=dict(reward,evidence_kind=SYNTHETIC,run_id='synthetic-controlled',schema_version='synthetic-bandit-reward-v1',action_id=action.action_id,
            semantic_context_signature=action.semantic_context_signature,prior_context_visit_count=strategy.history.visits.get(action.semantic_context_signature,0),reward_eligible=True)
        strategy.observe(adapted);remaining.remove(action)
        rows.append(dict(round_id=round_id,evidence_kind=SYNTHETIC,decision=proof,reward=adapted,theta_before=before['theta'],theta_after=strategy.model.coefficients(),
            A_diagonal_after=[strategy.model.A[i][i] for i in range(3)]))
    (root/'decisions_and_updates.jsonl').write_bytes(b''.join(canonical(r)+b'\n' for r in rows));write(root/'final_model.json',strategy.snapshot())
    ds=[r['reward']['defect_reward'] for r in rows]
    return dict(evidence_kind=SYNTHETIC,rounds=len(rows),all_zero_case=all_zero,covered_directions=len(strategy.history.visits),defect_rewards=ds,
        positive_prediction_changed=any(r['theta_before']!=r['theta_after'] for r in rows),b_all_zero=all(v==0 for v in strategy.model.b),
        all_three_unknown_directions_explored=len(strategy.history.visits)==3,new_pattern_reward_observed=1 in ds,repeated_pattern_reward_observed=.2 in ds,
        hidden_rule='axis0 -> one named anomaly, first occurrence D1, repeats D0.2; other axes zero' if not all_zero else 'all outcomes D0',
        real_compilers_called=False,production_initialization_used=False,meaning='controlled response only, no real compiler defect discovery claim')


def counterfactual():
    features={'observed':[1.,0.],'related':[1.,0.],'orthogonal':[0.,1.]};schema=dict(schema_version='synthetic-counterfactual-v1',dimension=2);choices={}
    for d in (0.,1.):
        s=LinUCB(1,features,schema,'counterfactual',kappa=0,evidence_kind=SYNTHETIC)
        a=SimpleNamespace(action_id='observed',semantic_context_signature='shared');s.choose([a])
        s.observe(dict(evidence_kind=SYNTHETIC,run_id='counterfactual',action_id='observed',semantic_context_signature='shared',prior_context_visit_count=0,
            reward_eligible=True,defect_reward=d,exploration_reward=1.,joint_reward=.8*d+.2,eligible_anomaly_signatures=['controlled-pattern'] if d else []))
        # Same x and history in both cases; only observed D differs. Related shares z.
        choice=s.choose([SimpleNamespace(action_id='related',semantic_context_signature='shared'),SimpleNamespace(action_id='orthogonal',semantic_context_signature='fresh')])
        choices[str(d)]=dict(action_id=choice.action_id,theta=s.model.coefficients(),selected=s.last_decision['selected'])
    return dict(evidence_kind=SYNTHETIC,controlled_kappa=0,config_purpose='isolated causal branch, not a parameter search or production setting',outcomes=choices,choice_changed=choices['0.0']['action_id']!=choices['1.0']['action_id'])


def run(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    results={}
    for key,zero in [('positive',False),('zero',True)]:
        folder=root/key;folder.mkdir(exist_ok=True);results[key]=learning_case(folder,zero)
    results['counterfactual']=counterfactual()
    assert results['positive']['positive_prediction_changed'] and results['positive']['all_three_unknown_directions_explored']
    assert results['positive']['new_pattern_reward_observed'] and results['positive']['repeated_pattern_reward_observed']
    assert results['zero']['b_all_zero'] and results['zero']['all_three_unknown_directions_explored'] and results['counterfactual']['choice_changed']
    write(root/'summary.json',dict(evidence_kind=SYNTHETIC,experiments=results,no_production_data_or_state_used=True));return results

if __name__=='__main__':
    import sys
    run(sys.argv[1])
