"""Engineering interfaces for a frozen eligible pool. No new policy mathematics."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time
from .stage7b_seeds import BASE
from .stage7b_registry import Stage7BRegistry,LEGACY
from .stage7b_pool import read
from .context_run import write
from .reward_history import RewardHistory,canonical
from .unified_contract import CandidateAction
from .unified_execution import online
from .source_edit import digest
from .llm_bandit import SemanticReviewGate,ReviewPending
from . import bandit_run,random_baseline


def inputs(root=BASE):
    root=Path(root);pool=read(root/'candidate_pool.json');config=read(root/'enabled_mr_registry.json');registry=Stage7BRegistry(config)
    if pool['schema_version']!='stage7b-candidate-pool-v1':raise ValueError('NEW_POOL_SCHEMA_REQUIRED')
    actions,schema,features,hashes=bandit_run.inputs(root/'candidate_pool.json',root)
    partition=read(root/'seed_pool_partition.json');allowed={s['seed_id']:s for s in partition['groups']['engineering']}
    for row,a in zip(pool['valid_candidates'],actions):
        if a.seed_id not in allowed or row['s_sha256']!=allowed[a.seed_id]['sha256']:raise ValueError('RESERVE_POOL_ISOLATION')
        if a.mr_id!=LEGACY.get(row['mr_number'],row['mr_number']) or a.mr_id not in registry.ids:raise ValueError('MR_MAPPING_OR_ELIGIBILITY')
        if digest(canonical({k:v for k,v in a.candidate_identity.items() if k!='candidate_id'}))!=a.action_id:raise ValueError('ACTION_IDENTITY_DIGEST')
        if row['preconditions']!=dict(P0_dual_accepted=True,independent_oracle_constructed=True,oracle_replayed=True,P1_compiled=False):raise ValueError('CANDIDATE_PROOF_ADMISSION')
    plan=read(root/'candidate_generation_plan.json')
    plan_sha=digest((root/'candidate_generation_plan.json').read_bytes())
    if pool.get('generation_plan_sha256')!=plan_sha or read(root/'feature_predecision_boundary.json').get('plan_sha256')!=plan_sha:raise ValueError('GENERATION_PLAN_BOUNDARY')
    if plan['partition_sha256']!=digest((root/'seed_pool_partition.json').read_bytes()) or plan['enabled_config_sha256']!=digest((root/'enabled_mr_registry.json').read_bytes()):raise ValueError('FROZEN_PLAN_BINDING')
    if 'sampling_amendment' in plan and plan['sampling_amendment']['sampling_policy_sha256']!=digest((root/'smoke_sampling_policy.json').read_bytes()):raise ValueError('SAMPLING_POLICY_BINDING')
    return actions,schema,features,hashes,registry


def freeze_smoke_selection(root=BASE):
    root=Path(root);actions,_,_,hashes,registry=inputs(root);selected=[]
    policy=read(root/'smoke_sampling_policy.json')
    if policy['schema_version']!='stage7b-static-coverage-sampling-v1':raise ValueError('SAMPLING_POLICY_VERSION')
    raw={r['action_id']:r['facts'] for r in map(json.loads,(root/'feature_vectors.jsonl').read_text().splitlines())}
    for mr in registry.ids:
        available=[a for a in actions if a.mr_id==mr]
        if not available:continue
        number=next(e['number'] for e in registry.config['entries'] if e['internal_id']==mr)
        preferred=('INT','UINT','SHORT','USHORT')[int(number[2:])%4]
        first=min(available,key=lambda a:(raw[a.action_id]['function_role']!='ordinary',raw[a.action_id]['input_kind']!=preferred))
        selected.append(first.action_id);f=raw[first.action_id]
        other=[a for a in available if a.seed_id!=first.seed_id]
        second=min(other,key=lambda a:tuple(raw[a.action_id][k]==f[k] for k in ('input_kind','wrapper','function_role','operator_group'))) if other else None
        if second:selected.append(second.action_id)
    value=dict(schema_version='stage7b-smoke-selection-v1',created_ns=time.time_ns(),**hashes,action_ids=selected,
        rule='static coverage policy; two per MR with different seeds, stable pool order for ties',sampling_policy_sha256=digest((root/'smoke_sampling_policy.json').read_bytes()),
        max_actions=104,random_seed=20261130,policy_rounds=10,**{'lambda':.8,'kappa':1.0})
    p=root/'smoke_selection.json'
    if p.exists():
        old=read(p)
        if old['action_ids']!=selected or any(old[k]!=hashes[k] for k in hashes) or old['sampling_policy_sha256']!=value['sampling_policy_sha256']:raise ValueError('SMOKE_SELECTION_CHANGED')
        return old
    write(p,value);return value


def smoke(root=BASE):
    root=Path(root);selection=freeze_smoke_selection(root);actions,_,_,_,registry=inputs(root);lookup={a.action_id:a for a in actions}
    env=read(root/'environment.json');profile=read(root/'integer_profile.json');out=root/'integration_smoke';out.mkdir(exist_ok=True)
    run_id='stage7b-integration-'+digest(canonical(selection))[:20];history=RewardHistory(out/'journal.jsonl',run_id,.8,registry=registry)
    gate=SemanticReviewGate(out);results=[]
    for i,aid in enumerate(selection['action_ids'],1):
        action=lookup[aid];folder=out/f'action_{i:03}';folder.mkdir(exist_ok=True);fp=folder/'execution/TestFeedback.json'
        if aid not in history.attempted:history.begin(action,dict(round_id=i,rule='fixed stratified engineering selection'))
        if not fp.exists():online(action,folder/'execution',env,profile,run_id,registry=registry)
        f=read(fp);pending=False
        if aid not in history.consumed:
            try:
                review=gate(action,fp,run_id);history.consume(action,fp,review=review)
            except ReviewPending:pending=True
        row=dict(action_id=aid,mr_id=action.mr_id,seed_id=action.seed_id,generation=f['generation_status'],oracle_valid=f['oracle_valid'],execution_valid=f['execution_valid'],
            compiler_comparison={k:o['comparison']['status'] for k,o in f['compiler_observations'].items()},review_pending=pending,
            feedback_reference=str(fp.resolve()),anomaly_signatures=f['anomaly_signatures'])
        results.append(row);write(folder/'result.json',row);print(json.dumps(dict(progress=i,**row)),flush=True)
    summary=dict(selected=len(results),by_mr=dict(Counter(r['mr_id'] for r in results)),generated=sum(r['generation']=='GENERATED' for r in results),
        dual_normal=sum(set(r['compiler_comparison'])=={'gcc','clang'} and all(x=='NORMAL' for x in r['compiler_comparison'].values()) for r in results),
        pending_independent_review=sum(r['review_pending'] for r in results),confirmed_defects=0,results=results,
        reward_records=len(history.records),positive_defect_rewards=sum(r.get('defect_reward',0)>0 for r in history.records if r['reward_eligible']))
    write(root/'integration_smoke_summary.json',summary)
    anomalies=[]
    for r in results:
        f=read(r['feedback_reference'])
        for a in f['anomaly_records']:anomalies.append(dict(action_id=r['action_id'],mr_id=r['mr_id'],feedback_reference=r['feedback_reference'],record=a,confirmed_bug=False))
    write(root/'anomaly_index.json',dict(records=anomalies,confirmed_defects=0,review_fabricated=False))
    return summary


def policies(root=BASE):
    root=Path(root);actions,schema,features,hashes,registry=inputs(root)
    if not (root/'smoke_selection.json').exists():raise ValueError('PREDECLARED_SMOKE_REQUIRED')
    results={}
    for name,driver in [('random',random_baseline),('linucb',bandit_run)]:
        out=root/(name+'_interface');gate=SemanticReviewGate(out)
        kwargs=dict(root=out,budget=10,seed=20261130,weight=.8,pool_path=root/'candidate_pool.json',registry=registry,review_handler=gate)
        if name=='linucb':kwargs.update(kappa=1.,feature_root=root)
        try:
            summary=driver.run(**kwargs)
            # Replay/resume from durable journals; no new compile permitted.
            from unittest.mock import patch
            with patch.object(driver,'online',side_effect=AssertionError('recovery cannot compile')):
                recovered=driver.run(**kwargs)
            if summary!=recovered:raise ValueError('MODEL_RECOVERY_SUMMARY_CHANGED')
            results[name]=dict(status='COMPLETE',rounds=summary['completed_actions'],new_MR_actions=sum(n for mr,n in summary['mr_distribution'].items() if mr not in LEGACY.values()),
                dimension=schema['dimension'],summary=summary,recovery_no_compilation=True,shared_model=name=='linucb')
        except ReviewPending as exc:results[name]=dict(status='PENDING_INDEPENDENT_SEMANTIC_REVIEW',reason=str(exc))
    write(root/'policy_interface_smoke.json',results);return results

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['freeze','smoke','policies']);a=p.parse_args()
    print(json.dumps({'freeze':freeze_smoke_selection,'smoke':smoke,'policies':policies}[a.phase](),ensure_ascii=False))
