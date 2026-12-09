"""Compare frozen selectors only; no compiler, network or production feedback."""
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from edgm_second.environment import PROJECT
from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.source_edit import digest

E = PROJECT/'evidence'
OUT = E/'stage13_independent_evaluation'
BUDGET=20
SEEDS=(1301,1302,1303)


def read(path):
    return json.loads(path.read_bytes())


def write(name,data):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')


def pool():
    ledger=E/'stage8b/full_pool_observation_index.jsonl'
    vector_path=E/'stage7b/feature_vectors.jsonl'
    feature={r['action_id']:r for r in map(json.loads,vector_path.open())}
    history=defaultdict(list)
    for r in map(json.loads,ledger.open()):
        f=feature.get(r['action_id'])
        if (f and r['oracle_valid'] and r['execution_valid'] and r['status']=='NORMAL'
                and set(r['comparisons'].values())=={'NORMAL'}):
            if (r['semantic_signature']!=f['semantic_context_signature'] or r['seed_id']!=f['seed_id']
                    or r['mr']!=f['facts']['mr_number']):
                raise ValueError('Feature and historical action identity mismatch')
            history[r['mr']].append(r)
    selected=[]
    for mr, rows in sorted(history.items()):
        ranked=sorted(rows,key=lambda x:digest(('stage13-fixed-pool:'+x['action_id']).encode()))
        first=ranked[0]
        # Deliberately retain a repeated signature when one exists so E can differentiate.
        match=next((x for x in ranked[1:] if x['semantic_signature']==first['semantic_signature']),ranked[1])
        selected.extend((first,match))
    if len(history)!=52 or len(selected)!=104:
        raise ValueError('Frozen candidate pool coverage incomplete')
    schema=read(E/'stage7b/feature_schema.json')
    selected.sort(key=lambda x:x['action_id'])
    content=dict(source=str(ledger),ledger_sha256=digest(ledger.read_bytes()),
        features_sha256=digest(vector_path.read_bytes()), budget=BUDGET, random_seeds=list(SEEDS),
        selection='52 strata, two each. Stable SHA ordering; use a repeated context when available.',
        historical_feedback='Only exact existing NORMAL dual-compiler records with valid Oracle/execution. D=0 in this counterfactual; no production reward is issued.',
        candidates=[dict(action_id=r['action_id'],mr=r['mr'],category=feature[r['action_id']]['facts']['constraint_category'],
                         signature=r['semantic_signature'],seed=r['seed_id'],
                         vector=feature[r['action_id']]['vector']) for r in selected])
    return content,schema


def run(content,schema,method,seed):
    rng=random.Random(seed)
    rows={r['action_id']:r for r in content['candidates']}
    remaining=list(rows)
    seen=Counter()
    trace=[]
    model=None
    if method=='LinUCB-zero-D':
        model=LinUCB(seed,{k:x['vector'] for k,x in rows.items()},schema,
                     f'stage13-offline-{seed}',evidence_kind=SYNTHETIC)
    for _ in range(content['budget']):
        if model:
            action=model.choose([SimpleNamespace(action_id=k,semantic_context_signature=rows[k]['signature'])
                                 for k in remaining])
            selected=action.action_id
            detail=model.last_decision['selected']
        elif method=='E-only':
            least=min(seen[rows[k]['signature']] for k in remaining)
            tied=[k for k in remaining if seen[rows[k]['signature']]==least]
            selected=rng.choice(tied) if len(tied)>1 else tied[0]
            detail={}
        else:
            selected=rng.choice(remaining)
            detail={}
        row=rows[selected]
        sig=row['signature']
        before=seen[sig]
        reward=1/math.sqrt(1+before)
        if model:
            model.observe(dict(evidence_kind=SYNTHETIC,run_id=model.run_id,action_id=selected,
                semantic_context_signature=sig,prior_context_visit_count=before,reward_eligible=True,
                defect_reward=0.0,exploration_reward=reward,joint_reward=.2*reward,
                eligible_anomaly_signatures=[]))
        trace.append(dict(action=selected,signature=sig,mr=row['mr'],category=row['category'],
                          prior_visits=before,E=reward,D=0, **{'score_detail':detail}))
        seen[sig]+=1
        remaining.remove(selected)
    result=dict(method=method,seed=seed,contexts=len(seen),repeat_ratio=(len(trace)-len(seen))/len(trace),
               mrs=len({r['mr'] for r in trace}), categories=len({r['category'] for r in trace}),
               mean_E=sum(r['E'] for r in trace)/len(trace),trace=trace)
    if model:
        snapshot=model.model.snapshot()
        result['model']=dict(b=snapshot['b'],theta=snapshot['theta'],
                            A_trace=sum(x[i] for i,x in enumerate(snapshot['A'])),
                            A_sha256=digest(json.dumps(snapshot['A']).encode()),
                            A_frobenius_change=math.sqrt(sum((x-float(i==j))**2 for i,row in
                                enumerate(snapshot['A']) for j,x in enumerate(row))),
                            updates=snapshot['model_update_count'])
    else:
        result['model']=None
    return result


def main():
    content,schema=pool()
    write('exploration_pool.json',content)
    results=[run(content,schema,method,seed) for method in
             ('Uniform Random','E-only','LinUCB-zero-D') for seed in SEEDS]
    write('exploration_results.json',dict(runs=results,
          scope='Offline counterfactual, archived observations, no new compilation, no production model.',
          pool_contexts=len({x['signature'] for x in content['candidates']}),
          frozen_pool_sha256=digest((OUT/'exploration_pool.json').read_bytes())))


if __name__=='__main__':
    main()
