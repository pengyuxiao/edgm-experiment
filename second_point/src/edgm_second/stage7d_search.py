"""Fixed diagnostic conformance exploration, with no learning consumption."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
from pathlib import Path
import random
import subprocess
import sys

from .context_run import ROOT, write
from .stage7c import B, frozen, read
from .stage7d_pairs import BASE
from .stage7b_integration import inputs
from .stage7b_registry import Stage7BRegistry
from .unified_contract import CandidateAction
from .unified_execution import online
from .source_edit import digest
from .joint_reward import qualify
from .llm_bandit import SemanticReviewGate, ReviewPending

RUN_ID='stage7d-diagnostic-engineering-v1'
SEED=20261205
_WORKER=None


def hashfile(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def snapshot():
    import importlib.metadata
    repo=ROOT.parent
    env=read(B/'environment.json')
    old=read(ROOT/'evidence/stage4/protected_environment.json')
    actual={p:hashfile(p) if Path(p).is_file() else None for p in old}
    actual[str(Path(sys.executable).resolve())]=hashfile(Path(sys.executable).resolve())
    tracked={}
    for p in subprocess.check_output(['git','ls-files','-z'],cwd=repo).decode().split('\0'):
        if p:
            tracked[p]=hashfile(repo/p) if (repo/p).is_file() else None
    deps={d.metadata['Name']:d.version for d in importlib.metadata.distributions() if d.metadata['Name']}
    frozen(BASE/'environment_snapshot.json',dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),
        status=subprocess.check_output(['git','status','--short'],cwd=repo,text=True).splitlines(),
        python_executable=str(Path(sys.executable).resolve()),python_version=sys.version,environment=env,
        runtime_and_toolchain_hashes=actual,dependencies=deps))
    frozen(BASE/'before_hashes.json',tracked)


def prepare():
    actions,_,_,bindings,registry=inputs(B)
    rows=read(B/'candidate_pool.json')['valid_candidates']
    executed_ids=set()
    hashes=set()
    historical_count=0
    for path in (ROOT/'evidence').rglob('P1.c'):
        relative=path.relative_to(ROOT/'evidence')
        if 'construction' in relative.parts or relative.parts[0]=='stage7d':
            continue
        hashes.add(hashfile(path))
        historical_count+=1
        feedback=path.parent/'TestFeedback.json'
        if feedback.is_file():
            executed_ids.add(read(feedback)['action_id'])
    for folder in ('integration_smoke','random_interface','linucb_interface'):
        for path in (B/folder).rglob('TestFeedback.json'):
            executed_ids.add(read(path)['action_id'])
    stage7b_count=sum(1 for a in actions if a.action_id in executed_ids)
    if stage7b_count<124:
        raise ValueError('MISSING_EXECUTION_HISTORY')
    by_mr=defaultdict(list)
    excluded=[]
    seen=set(hashes)
    for action,row in zip(actions,rows):
        sha=read(row['oracle_reference'])['p1_sha256']
        if action.action_id in executed_ids or sha in seen:
            excluded.append(dict(action_id=action.action_id,p1_sha256=sha,reason='historical_identity_or_source' if sha in hashes or action.action_id in executed_ids else 'duplicate_constructed_source'))
            continue
        seen.add(sha)
        by_mr[row['mr_number']].append(dict(action=action.to_dict(),mr=row['mr_number'],
            p1_sha256=sha,seed=action.seed_id,signature=action.semantic_context_signature))
    if len(by_mr)!=52:
        raise ValueError('INCOMPLETE_MR_STRATA')
    population=sum(map(len,by_mr.values()))
    q={m:2000*len(v)//population for m,v in by_mr.items()}
    missing=2000-sum(q.values())
    for m in sorted(q,key=lambda m:(-(2000*len(by_mr[m])%population),m))[:missing]:
        q[m]+=1
    rng=random.Random(SEED)
    sample=[]
    features={r['action_id']:r['facts'] for r in map(__import__('json').loads,(B/'feature_vectors.jsonl').read_text().splitlines())}
    for mr,candidates in by_mr.items():
        rng.shuffle(candidates)
        sig,seed,context=Counter(),Counter(),Counter()
        def context_key(r):
            f=features[r['action']['action_id']]
            return tuple(f[k] for k in ('function_role','input_kind','wrapper'))
        for _ in range(q[mr]):
            selected=min(candidates,key=lambda r:(sig[r['signature']],seed[r['seed']],context[context_key(r)]))
            candidates.remove(selected)
            selected['static_context']=dict(zip(('function_role','input_kind','wrapper'),context_key(selected)))
            sample.append(selected)
            sig[selected['signature']]+=1
            seed[selected['seed']]+=1
            context[context_key(selected)]+=1
    rng.shuffle(sample)
    if len(sample)!=2000 or len({r['p1_sha256'] for r in sample})!=2000:
        raise ValueError('SEARCH_PLAN_SIZE')
    frozen(BASE/'defect_exploration_plan.json',dict(run_id=RUN_ID,seed=SEED,bindings=bindings,
        historical_nonconstruction_P1_files=historical_count,known_stage7b_or_pool_execution_ids=stage7b_count,
        excluded=excluded,quotas=q,actions=sample,selection='largest remainder proportional allocation; per MR greedily minimize signature, source seed and context occupancy; seeded ties',
        history_scope='conservative exact raw P1 SHA for any historical non-construction P1.c and recorded executed pool action IDs'))


def worker_init():
    global _WORKER
    _WORKER=(read(B/'environment.json'),read(B/'integer_profile.json'),Stage7BRegistry(read(B/'enabled_mr_registry.json')))


def execute(job):
    index,row=job
    action=CandidateAction(**row['action'])
    f=BASE/'defect_exploration'/f'{index:04}'
    result=f/'TestFeedback.json'
    if result.exists():
        feedback=read(result)
    else:
        if f.exists():
            return dict(index=index,error='incomplete prior execution directory')
        try:
            feedback=online(action,f,*_WORKER[:2],RUN_ID,registry=_WORKER[2])
        except Exception as exc:
            return dict(index=index,error=f'{type(exc).__name__}: {exc}')
    if feedback['action_id']!=action.action_id or feedback['run_id']!=RUN_ID:
        raise ValueError('FEEDBACK_IDENTITY')
    p1=f/'P1.c'
    sha=hashfile(p1) if p1.exists() else None
    if sha and sha!=row['p1_sha256']:
        raise ValueError('PLANNED_P1_CHANGED')
    if feedback['anomaly_records']:
        try:
            SemanticReviewGate(BASE)(action,result,RUN_ID)
        except ReviewPending:
            pass
    _, qualified, _ = qualify(feedback,action,RUN_ID)
    if qualified:
        raise ValueError('UNREVIEWED_POSITIVE_REWARD')
    return dict(index=index,action_id=action.action_id,mr=row['mr'],seed=row['seed'],signature=row['signature'],
                p1_sha256=sha,oracle_valid=feedback['oracle_valid'],execution_valid=feedback['execution_valid'],
                generation=feedback['generation_status'],feedback=str(result.relative_to(BASE)),
                observations={k:v['comparison'] for k,v in feedback['compiler_observations'].items()},
                anomalies=feedback['anomaly_records'])


def run():
    if not (BASE/'llm_pair_sampling_plan.json').is_file():
        raise ValueError('FREEZE_LLM_INPUTS_FIRST')
    plan=read(BASE/'defect_exploration_plan.json')
    if plan['run_id']!=RUN_ID:
        raise ValueError('SEARCH_RUN_ID')
    (BASE/'defect_exploration').mkdir(exist_ok=True)
    output=[]
    with ProcessPoolExecutor(max_workers=5,initializer=worker_init) as executor:
        for r in executor.map(execute,enumerate(plan['actions'],1)):
            output.append(r)
            if len(output)%25==0:
                print('completed',len(output),flush=True)
    anomalies=[dict(index=r['index'],feedback=r['feedback'],**a) for r in output for a in r.get('anomalies',[])]
    valid=[r for r in output if 'feedback' in r]
    write(BASE/'anomaly_index.json',anomalies)
    write(BASE/'defect_exploration_summary.json',dict(planned=len(plan['actions']),feedback=len(valid),
        unique_P1=len({r['p1_sha256'] for r in valid if r['p1_sha256']}),valid_oracle=sum(r['oracle_valid'] for r in valid),
        valid_execution=sum(r['execution_valid'] for r in valid),compiler_status={c:Counter(
            r['observations'][c]['status'] for r in valid if c in r['observations']) for c in ('gcc','clang')},
        anomaly_types=Counter(t for a in anomalies for t in a['anomaly_types']),
        stable_anomalies=sum(a['reproduction_status']=='STABLE_THREE_OBSERVATIONS' for a in anomalies),
        distinct_patterns=len({a['signature']['signature'] for a in anomalies if a.get('signature')}),
        review_pending=len({a['action_id'] for a in anomalies}),credible_reviewed=0,confirmed=0,positive_rewards_consumed=0,
        MR=Counter(r['mr'] for r in valid),seeds=len({r['seed'] for r in valid}),
        semantic_scenarios=len({r['signature'] for r in valid}),
        operational_failures=[r for r in output if 'error' in r],
        generation_status=Counter(r['generation'] for r in valid)))
    review=BASE/'defect_review'
    review.mkdir(exist_ok=True)
    write(review/'independent_review.template.json',dict(reviewer=None,reviewed=False,cases=[
        dict(index=a['index'],feedback='../'+a['feedback'],compiler=a['compiler_id'],finding=None,
             strict_contract_only=None,standard_analysis=None,disposition=None) for a in anomalies]))
    (review/'README.md').write_text('# 诊断异常独立审查\n\n每项从反馈连接到P1、计划diff、Oracle、原始诊断与复现记录。原S/P0由Oracle引用。请区分精确锚点合同、实现扩展与标准实质义务。\n\n'+
        '\n'.join(f"- {a['index']} {a['compiler_id']} {', '.join(a['anomaly_types'])} [真实反馈](../{a['feedback']})" for a in anomalies)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('phase',choices=['snapshot','prepare','run'])
    {'snapshot':snapshot,'prepare':prepare,'run':run}[parser.parse_args().phase]()
