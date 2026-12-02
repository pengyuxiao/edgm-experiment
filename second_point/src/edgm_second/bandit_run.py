"""Real sequential Bandit execution, reusing frozen Stage3/4 contracts.

RewardHistory COMPLETE is the authoritative commit point. All models and update
exports are checked, replayable caches of its immutable event prefixes.
"""
import fcntl
import json
from pathlib import Path
import time
import uuid
from .context_run import ROOT,POOL,write
from .context_features import FeatureEncoder
from .environment import inspect_environment,load_config
from .source_edit import digest
from .unified_contract import CandidateAction
from .unified_execution import online
from .reward_history import RewardHistory,atomic,canonical
from .random_baseline import export,failed_feedback
from .linucb import LinUCB,parameters

FEATURE_ROOT=ROOT/'evidence/stage4'


def save_checked(path,value):
    """Absent caches can be reconstructed; inconsistent existing caches fail."""
    path=Path(path);data=canonical(value)+b'\n'
    if path.exists():
        if path.read_bytes()!=data:raise ValueError('MODEL_OR_DECISION_CACHE_CORRUPT:'+str(path))
    else:atomic(path,data)
    return digest(data)


def inputs(pool_path=POOL,feature_root=FEATURE_ROOT):
    pool_path=Path(pool_path);feature_root=Path(feature_root)
    actions=[CandidateAction.from_record(a) for a in json.loads(pool_path.read_text())['valid_candidates']]
    schema_path=feature_root/'feature_schema.json';vectors_path=feature_root/'feature_vectors.jsonl'
    schema=json.loads(schema_path.read_text());rows=[json.loads(line) for line in vectors_path.read_text().splitlines()]
    byid={r['action_id']:r for r in rows}
    if len(byid)!=len(rows) or len({a.action_id for a in actions})!=len(actions) or set(byid)!={a.action_id for a in actions}:raise ValueError('FEATURE_POOL_IDENTITY')
    for a in actions:
        r=byid[a.action_id]
        if (r['seed_id'],r['p0_id'],r['semantic_context_signature'])!=(a.seed_id,a.p0_id,a.semantic_context_signature):raise ValueError('FEATURE_ACTION_BINDING')
        if r['schema_version']!=schema['schema_version'] or len(r['vector'])!=schema['dimension']:raise ValueError('FEATURE_SCHEMA_BINDING')
        if schema['schema_version']=='ast-context-v1' and FeatureEncoder().encode(r['facts'])!=r['vector']:raise ValueError('FROZEN_ENCODER_MISMATCH')
        if schema['schema_version']=='ast-context-stage7b-v2':
            from .stage7b_features import encode
            if encode(r['facts'],schema)!=r['vector']:raise ValueError('FROZEN_STAGE7B_ENCODER_MISMATCH')
    boundary=json.loads((feature_root/'feature_predecision_boundary.json').read_text())
    hashes=dict(pool_sha256=digest(pool_path.read_bytes()),feature_schema_sha256=digest(schema_path.read_bytes()),feature_vectors_sha256=digest(vectors_path.read_bytes()))
    if (boundary['pool_sha256'],boundary['schema_sha256'],boundary['vectors_sha256'])!=(hashes['pool_sha256'],hashes['feature_schema_sha256'],hashes['feature_vectors_sha256']):raise ValueError('FEATURE_BOUNDARY_MISMATCH')
    return actions,schema,{a:r['vector'] for a,r in byid.items()},hashes


def model_state(root,strategy,completed,tip):
    ref=root/'models'/f'state_{completed:03}.json'
    state=dict(strategy.snapshot(),completed_action_count=completed,journal_completion_tip=tip)
    return ref,save_checked(ref,state)


def decision(root,strategy,remaining,round_id,completed,tip,hashes,feature_root):
    model_ref,model_sha=model_state(root,strategy,completed,tip)
    action=strategy.choose(remaining)
    value=dict(round_id=round_id,action_id=action.action_id,**strategy.last_decision,
        **{'lambda':strategy.config['lambda']},kappa=strategy.config['kappa'],feature_vector_reference=str(Path(feature_root)/'feature_vectors.jsonl'),
        feature_vector_sha256=digest(canonical(strategy.features[action.action_id])),pool_sha256=hashes['pool_sha256'],
        model_before_reference=str(model_ref),model_before_sha256=model_sha,feature_schema_sha256=hashes['feature_schema_sha256'])
    return action,value


def update_record(root,strategy,reward,completed,tip,before_reference,before_sha):
    strategy.observe(reward);after_ref,after_sha=model_state(root,strategy,completed,tip)
    return dict(round_id=reward['round_id'],action_id=reward['action_id'],feedback_reference=reward['feedback_reference'],evidence_kind=strategy.kind,
        model_updated=reward['reward_eligible'],reason=None if reward['reward_eligible'] else reward['reward_ineligible_reason'],
        defect_reward=reward['defect_reward'],exploration_reward=reward['exploration_reward'],joint_reward=reward['joint_reward'],target_used_for_b='defect_reward only',
        model_before_reference=before_reference,model_before_sha256=before_sha,model_after_reference=str(after_ref),model_after_sha256=after_sha,
        model_update_count=strategy.model.update_count,b_all_zero=all(v==0 for v in strategy.model.b),theta_all_zero=all(v==0 for v in strategy.model.coefficients()))


def replay(root,history,actions,schema,features,settings,hashes,feature_root,strategy_factory=LinUCB):
    root=Path(root);(root/'models').mkdir(exist_ok=True)
    strategy=strategy_factory(settings['seed'],features,schema,history.run_id,settings['lambda'],settings['kappa'],schema_sha256=hashes['feature_schema_sha256'],vectors_sha256=hashes['feature_vectors_sha256'])
    remaining=list(actions);completed=0;tip=None;updates=[]
    model_state(root,strategy,0,None)
    for event in history.events:
        p=event['payload']
        if event['kind']=='BEGIN':
            expected_action,expected=decision(root,strategy,remaining,len(strategy.attempted)+1,completed,tip,hashes,feature_root)
            if p['decision']!=expected or p['action']!=expected_action.to_dict():raise ValueError('BANDIT_DECISION_REPLAY_MISMATCH')
            folder=root/f"round_{expected['round_id']:03}";folder.mkdir(exist_ok=True);save_checked(folder/'decision.json',expected)
            remaining.remove(expected_action)
        else:
            completed+=1;tip=event['event_hash'];prior=history.attempted[p['action_id']]['decision']
            updates.append(update_record(root,strategy,p['reward'],completed,tip,prior['model_before_reference'],prior['model_before_sha256']))
    final=root/'final_model.json'
    if final.exists():
        expected=[]
        for i in range(completed+1):
            value=json.loads((root/'models'/f'state_{i:03}.json').read_text());value.pop('completed_action_count');value.pop('journal_completion_tip');expected.append(canonical(value)+b'\n')
        if final.read_bytes() not in expected:raise ValueError('FINAL_MODEL_CACHE_CORRUPT')
    update_path=root/'model_updates.jsonl'
    if update_path.exists():
        saved=update_path.read_bytes();lines=saved.splitlines()
        if len(lines)>len(updates) or saved!=b''.join(canonical(r)+b'\n' for r in updates[:len(lines)]):raise ValueError('MODEL_UPDATE_CACHE_CORRUPT')
    allowed={f'state_{i:03}.json' for i in range(completed+1)}
    if any(p.name not in allowed for p in (root/'models').glob('state_*.json')):raise ValueError('MODEL_SNAPSHOT_AHEAD_OF_JOURNAL')
    return strategy,remaining,updates,completed,tip


def checkpoint_exports(root,history,strategy,actions,updates):
    summary=export(root,history,actions)
    summary.update(strategy=strategy.name,model_update_count=strategy.model.update_count,b_all_zero=all(v==0 for v in strategy.model.b),
        theta_all_zero=all(v==0 for v in strategy.model.coefficients()),score_interpretation='defect estimate plus uncertainty plus exact semantic exploration; not defect probability')
    atomic(root/'model_updates.jsonl',b''.join(canonical(r)+b'\n' for r in updates))
    atomic(root/'final_model.json',canonical(strategy.snapshot())+b'\n');write(root/'summary.json',summary)
    return summary


def run(root,budget=100,seed=20261130,weight=.8,kappa=1.,pool_path=POOL,feature_root=FEATURE_ROOT,*,strategy_factory=LinUCB,initialization=None,review_handler=None,registry=None):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    with (root/'.writer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _run(root,budget,seed,weight,kappa,pool_path,feature_root,strategy_factory,initialization,review_handler,registry)


def _run(root,budget,seed,weight,kappa,pool_path,feature_root,strategy_factory,initialization,review_handler,registry=None):
    config=parameters(weight,kappa);actions,schema,features,hashes=inputs(pool_path,feature_root)
    if schema['schema_version']=='ast-context-stage7b-v2' and (registry is None or getattr(registry,'config',{}).get('schema_version')!='stage7b-enabled-mrs-v1'):raise ValueError('STAGE7B_REQUIRES_ELIGIBILITY_REGISTRY')
    if not isinstance(budget,int) or isinstance(budget,bool) or not 0<budget<=len(actions):raise ValueError('INVALID_BUDGET')
    settings=dict(config,seed=seed,budget=budget,feature_dimension=schema['dimension'],feature_schema_version=schema['schema_version'],**hashes)
    if initialization is not None:
        settings['strategy_initialization']=initialization
        settings['initialization']='external frozen initialization; see strategy_initialization'
        settings['strategy_version']=getattr(strategy_factory,'name',settings['strategy_version'])
    if registry is not None:settings['enabled_registry_sha256']=digest(canonical(registry.config))
    manifest_path=root/'manifest.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text())
        if manifest['settings']!=settings:raise ValueError('RESUME_CONFIG_MISMATCH')
        env=json.loads((root/'environment.json').read_text())
        if digest((root/'environment.json').read_bytes())!=manifest['environment_sha256']:raise ValueError('ENVIRONMENT_CACHE_CORRUPT')
    else:
        env=inspect_environment(load_config())
        if not env['ready']:raise ValueError('PINNED_ENVIRONMENT_NOT_READY')
        write(root/'environment.json',env)
        manifest=dict(run_id=('stage7b-bandit-' if registry is not None else 'stage6-llm-' if initialization is not None else 'stage5-bandit-')+uuid.uuid4().hex,evidence_kind='ONLINE_REAL',created_ns=time.time_ns(),settings=settings,
            environment_sha256=digest((root/'environment.json').read_bytes()),initial_history='empty',initial_model=initialization if initialization is not None else 'identity A, zero b; no historical warm start',purpose='Stage7B engineering interface smoke; no method-effect or defect-search claim' if registry is not None else '100 real online repetitions of known engineering inputs')
        write(manifest_path,manifest)
    history=RewardHistory(root/'journal.jsonl',manifest['run_id'],weight,registry=registry)
    strategy,remaining,updates,completed,tip=replay(root,history,actions,schema,features,settings,hashes,feature_root,strategy_factory)
    profile=json.loads((ROOT/'evidence/stage2g/integer_profile.json').read_text())
    for round_id in range(completed+1,budget+1):
        pending=next((aid for aid,p in history.attempted.items() if p['decision']['round_id']==round_id),None)
        if pending:action=next(a for a in actions if a.action_id==pending);d=history.attempted[pending]['decision']
        else:
            action,d=decision(root,strategy,remaining,round_id,completed,tip,hashes,feature_root)
            if d['selected']['exploration_reward_preview']!=history.preview(action):raise ValueError('BANDIT_HISTORY_DESYNC')
            history.begin(action,d);remaining.remove(action)
        folder=root/f'round_{round_id:03}';folder.mkdir(exist_ok=True);save_checked(folder/'decision.json',d)
        execution=folder/'execution';feedback_path=execution/'TestFeedback.json'
        if not execution.exists():
            try:online(action,execution,env,profile,manifest['run_id'],history=None,registry=registry)
            except Exception as exc:
                execution.mkdir(exist_ok=True);(execution/'execution_exception.txt').write_text(f'{type(exc).__name__}: {exc}\n')
                if not feedback_path.exists():write(feedback_path,failed_feedback(action,manifest['run_id'],'EXECUTION_EXCEPTION'))
        elif not feedback_path.exists():write(feedback_path,failed_feedback(action,manifest['run_id'],'INTERRUPTED_EXECUTION'))
        review=review_handler(action,feedback_path,history.run_id) if review_handler is not None else None
        reward=history.consume(action,feedback_path,review=review);completed+=1;tip=history.events[-1]['event_hash']
        updates.append(update_record(root,strategy,reward,completed,tip,d['model_before_reference'],d['model_before_sha256']))
        checkpoint_exports(root,history,strategy,actions,updates)
        print(json.dumps(dict(round_id=round_id,action_id=action.action_id,D=reward['defect_reward'],E=reward['exploration_reward'],R=reward['joint_reward'],model_updates=strategy.model.update_count)),flush=True)
    return checkpoint_exports(root,history,strategy,actions,updates)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--budget',type=int,default=100);p.add_argument('--seed',type=int,default=20261130);p.add_argument('--weight',type=float,default=.8);p.add_argument('--kappa',type=float,default=1.);p.add_argument('--pool',default=str(POOL));p.add_argument('--features',default=str(FEATURE_ROOT));a=p.parse_args()
    run(a.root,a.budget,a.seed,a.weight,a.kappa,a.pool,a.features)
