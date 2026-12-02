"""Uniform-without-replacement sequential online driver; no learned policy.

Decision is durable before online(); completed feedback is consumed once.
Resume replays RNG decisions, validates manifests and resumes pending evidence.
"""
import fcntl
import json
import random
from pathlib import Path
import time
import uuid
from collections import Counter
from typing import Protocol
from .context_run import ROOT,POOL,write
from .source_edit import digest
from .unified_contract import CandidateAction
from .unified_execution import online
from .reward_history import RewardHistory,atomic,canonical
from .joint_reward import policy
from .environment import inspect_environment,load_config


class SelectionStrategy(Protocol):
    name: str
    def choose(self,available): ...
    def snapshot(self): ...
    def observe(self,reward): ...


class UniformRandom:
    name='uniform-without-replacement-v1'
    def __init__(self,seed):self.rng=random.Random(seed)
    def choose(self,available):
        if not available:raise ValueError('NO_AVAILABLE_ACTION')
        return available[self.rng.randrange(len(available))]
    def snapshot(self):return self.rng.getstate()
    def observe(self,reward):pass  # No model or reward-based ordering in Random.


def state_hash(strategy):return digest(canonical(strategy.snapshot()))


def stats(values):
    return dict(count=len(values),min=min(values) if values else None,max=max(values) if values else None,
        mean=sum(values)/len(values) if values else None,sum=sum(values),distribution=dict(Counter(str(x) for x in values)))


def export(root,history,actions):
    records=history.records;decisions=[e['payload']['decision'] for e in history.events if e['kind']=='BEGIN']
    feedback=[json.loads(Path(r['feedback_reference']).read_text()) for r in records]
    for name,rows in [('decisions',decisions),('test_feedback',feedback),('rewards',records)]:
        atomic(root/(name+'.jsonl'),b''.join(canonical(x)+b'\n' for x in rows))
    write(root/'final_history.json',history.snapshot());valid=[r for r in records if r['reward_eligible']]
    lookup={a.action_id:a for a in actions};chosen=[lookup[r['action_id']] for r in records];totals=dict(defect_reward=0.,exploration_reward=0.,joint_reward=0.);curve=[]
    for r in records:
        if r['reward_eligible']:
            for k in totals:totals[k]+=r[k]
        curve.append(dict(round_id=r['round_id'],action_id=r['action_id'],reward_eligible=r['reward_eligible'],**{k:r[k] for k in totals},cumulative=dict(totals)))
    atomic(root/'curves.jsonl',b''.join(canonical(r)+b'\n' for r in curve))
    result=dict(run_id=history.run_id,purpose='ONLINE_REAL Stage7B engineering interface smoke; not method-effect or formal defect-search experiment' if getattr(history,'registry',None) is not None else 'ONLINE_REAL engineering repeats of previously tested inputs; not new-input defect-discovery experiment',
        attempted_actions=len(history.attempted),completed_actions=len(records),distinct_completed_actions=len({r['action_id'] for r in records}),
        reward_eligible_actions=len(valid),ineligible_actions=history.failures,original_seeds=len({a.seed_id for a in chosen}),
        mr_distribution=dict(Counter(a.mr_id for a in chosen)),family_distribution=dict(Counter(a.enrichment_family for a in chosen)),
        distinct_semantic_contexts=len(history.visits),trusted_anomaly_patterns=len(history.seen),confirmed_defects=0,
        defect_reward=stats([r['defect_reward'] for r in valid]),exploration_reward=stats([r['exploration_reward'] for r in valid]),joint_reward=stats([r['joint_reward'] for r in valid]),
        cumulative=totals,anomaly_records=sum(len(f['anomaly_records']) for f in feedback),
        exploration_only=all(r['defect_reward']==0 for r in valid),internal_reproduction_rounds_count_as_learning_rounds=False)
    write(root/'summary.json',result);return result


def failed_feedback(action,run_id,reason):
    return dict(schema_version='test-feedback-v1',run_id=run_id,evidence_kind='ONLINE_REAL',action_id=action.action_id,
        seed_id=action.seed_id,p0_id=action.p0_id,mr_id=action.mr_id,semantic_context_signature=action.semantic_context_signature,
        generation_status=reason,oracle_valid=False,execution_valid=False,reward_eligible=False,reward_ineligible_reason=[reason],
        compiler_observations={},anomaly_records=[],anomaly_signatures=[])


def run(root,budget=100,seed=20261130,weight=.8,strategy_factory=UniformRandom,pool_path=None,*,registry=None,review_handler=None):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    with (root/'.writer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _run(root,budget,seed,weight,strategy_factory,Path(pool_path or POOL),registry,review_handler)


def _run(root,budget,seed,weight,strategy_factory,pool_path,registry=None,review_handler=None):
    policy(weight)
    raw=json.loads(pool_path.read_text())['valid_candidates'];actions=[CandidateAction.from_record(a) for a in raw]
    if len({a.action_id for a in actions})!=len(actions):raise ValueError('DUPLICATE_POOL_IDENTITY')
    if not isinstance(budget,int) or isinstance(budget,bool) or not 0<budget<=len(actions):raise ValueError('INVALID_BUDGET')
    feature_root=root.parent;feature_path=feature_root/'feature_vectors.jsonl';schema=feature_root/'feature_schema.json'
    features={r['action_id']:r for r in map(json.loads,feature_path.read_text().splitlines())}
    if set(features)!={a.action_id for a in actions}:raise ValueError('COMPLETE_PREDECISION_FEATURES_REQUIRED')
    boundary=json.loads((feature_root/'feature_predecision_boundary.json').read_text())
    if boundary['vectors_sha256']!=digest(feature_path.read_bytes()) or boundary['schema_sha256']!=digest(schema.read_bytes()) or boundary['pool_sha256']!=digest(pool_path.read_bytes()):raise ValueError('FEATURE_BOUNDARY_HASH_CHANGED')
    for a in actions:
        f=features[a.action_id]
        if (f['p0_id'],f['seed_id'],f['semantic_context_signature'])!=(a.p0_id,a.seed_id,a.semantic_context_signature):raise ValueError('FEATURE_ACTION_BINDING')
        schema_value=json.loads(schema.read_text()) if a is actions[0] else schema_value
        if schema_value['schema_version']=='ast-context-stage7b-v2':
            from .stage7b_features import encode
            if encode(f['facts'],schema_value)!=f['vector']:raise ValueError('FROZEN_STAGE7B_ENCODER_MISMATCH')
    if schema_value['schema_version']=='ast-context-stage7b-v2' and (registry is None or getattr(registry,'config',{}).get('schema_version')!='stage7b-enabled-mrs-v1'):raise ValueError('STAGE7B_REQUIRES_ELIGIBILITY_REGISTRY')
    settings=dict(seed=seed,budget=budget,**{'lambda':weight},strategy=strategy_factory.name,pool_sha256=digest(pool_path.read_bytes()),
        pool_size=len(actions),feature_vectors_sha256=digest(feature_path.read_bytes()),feature_schema_sha256=digest(schema.read_bytes()))
    if registry is not None:settings['enabled_registry_sha256']=digest(canonical(registry.config))
    manifest_path=root/'manifest.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text())
        if manifest['settings']!=settings:raise ValueError('RESUME_CONFIG_CHANGED')
        env=json.loads((root/'environment.json').read_text())
        if boundary.get('completed_ns',boundary.get('created_ns',float('inf')))>=manifest['created_ns']:raise ValueError('FEATURES_AFTER_RUN_CREATION')
    else:
        manifest=dict(run_id=('stage7b-random-' if registry is not None else 'stage4-random-')+uuid.uuid4().hex,created_ns=time.time_ns(),settings=settings,purpose='engineering repetition only',initial_history='empty',feature_boundary_sha256=digest((feature_root/'feature_predecision_boundary.json').read_bytes()))
        if boundary.get('completed_ns',boundary.get('created_ns',float('inf')))>=manifest['created_ns']:raise ValueError('FEATURES_AFTER_RUN_CREATION')
        env=inspect_environment(load_config())
        if not env['ready']:raise ValueError('PINNED_ENVIRONMENT_NOT_READY')
        write(root/'environment.json',env);write(manifest_path,manifest)
    profile=json.loads((ROOT/'evidence/stage2g/integer_profile.json').read_text())
    history=RewardHistory(root/'journal.jsonl',manifest['run_id'],weight,registry=registry);strategy=strategy_factory(seed);remaining=list(actions)
    # Reconstruct the exact RNG sequence. Only the known pool order and seed are used.
    for event in history.events:
        if event['kind']=='COMPLETE':
            strategy.observe(event['payload']['reward']);continue
        decision=event['payload']['decision'];before=state_hash(strategy);selected=strategy.choose(remaining)
        if decision['action_id']!=selected.action_id or decision['rng_state_before_sha256']!=before or decision['available_count']!=len(remaining) or decision['selection_probability']!=1/len(remaining):raise ValueError('RNG_REPLAY_MISMATCH')
        remaining.remove(selected)
    for round_id in range(1,budget+1):
        aid=next((aid for aid,p in history.attempted.items() if p['decision']['round_id']==round_id),None)
        if aid:
            action=next(a for a in actions if a.action_id==aid)
            if aid in history.consumed:continue
            decision=history.attempted[aid]['decision']
        else:
            before=state_hash(strategy);action=strategy.choose(remaining)
            decision=dict(round_id=round_id,action_id=action.action_id,pool_sha256=settings['pool_sha256'],available_count=len(remaining),selection_probability=1/len(remaining),
                rng_state_before_sha256=before,rng_state_after_sha256=state_hash(strategy),feature_reference=str(feature_path),feature_vector_sha256=digest(canonical(features[action.action_id]['vector'])),
                prior_valid_context_visits=history.visits.get(action.semantic_context_signature,0),exploration_preview=history.preview(action),trusted_patterns_before=sorted(history.seen))
            history.begin(action,decision);remaining.remove(action)
        folder=root/f'round_{round_id:03}';folder.mkdir(exist_ok=True)
        decision_path=folder/'decision.json'
        if decision_path.exists():
            if json.loads(decision_path.read_text())!=decision:raise ValueError('DECISION_ARTIFACT_CHANGED')
        else:write(decision_path,decision)
        execution=folder/'execution';feedback_path=execution/'TestFeedback.json'
        if not execution.exists():
            try:online(action,execution,env,profile,manifest['run_id'],history=None,registry=registry)
            except Exception as exc:
                execution.mkdir(exist_ok=True)
                (execution/'execution_exception.txt').write_text(f'{type(exc).__name__}: {exc}\n')
                if not feedback_path.exists():write(feedback_path,failed_feedback(action,manifest['run_id'],'EXECUTION_EXCEPTION'))
        elif not feedback_path.exists():
            # Preserve partial evidence. Never silently retry an interrupted learning action.
            write(feedback_path,failed_feedback(action,manifest['run_id'],'INTERRUPTED_EXECUTION'))
        review=review_handler(action,feedback_path,history.run_id) if review_handler is not None else None
        reward=history.consume(action,feedback_path,review=review)
        strategy.observe(reward)
        export(root,history,actions)
        print(json.dumps(dict(round_id=round_id,action_id=action.action_id,reward_eligible=reward['reward_eligible'],D=reward['defect_reward'],E=reward['exploration_reward'],R=reward['joint_reward'])),flush=True)
    return export(root,history,actions)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--pool',default=None,help='future CandidateAction record pool; default frozen Stage2H pool');parser.add_argument('--budget',type=int,default=100);parser.add_argument('--seed',type=int,default=20261130);parser.add_argument('--weight',type=float,default=.8)
    args=parser.parse_args();run(args.root,args.budget,args.seed,args.weight,pool_path=args.pool)
