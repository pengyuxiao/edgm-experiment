"""Offline model/decision/diagnostic audit and descriptive Random comparison."""
import json
import fcntl
import math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess
from .context_run import ROOT,POOL,write
from .bandit_run import inputs,replay,FEATURE_ROOT
from .reward_history import RewardHistory,canonical
from .linucb import SharedLinearModel,cholesky
from .source_edit import digest
from .unified_execution import checked_oracle,inspect_process


def setup(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    if (root/'before_hashes.json').exists():raise FileExistsError('existing protection snapshot')
    paths=[p for p in subprocess.check_output(['git','ls-files','-z'],cwd=ROOT.parent,text=True).split('\0') if p]
    def item(p):
        path=ROOT.parent/p;return p,digest(path.read_bytes()) if path.is_file() else None
    with ThreadPoolExecutor(max_workers=8) as ex:files=dict(ex.map(item,paths))
    seeds=json.loads((ROOT/'evidence/stage2g/selection.json').read_text())
    write(root/'before_hashes.json',dict(baseline_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT.parent,text=True).strip(),files=files,seeds={s['source']:s['sha256'] for s in seeds},environment=json.loads((ROOT/'evidence/stage4/protected_environment.json').read_text())))


def readonly(root):
    root=Path(root);before=json.loads((root/'before_hashes.json').read_text());repo=ROOT.parent
    expected={str(repo/k):v for k,v in before['files'].items()};expected.update(before['seeds']);expected.update(before['environment'])
    archives=json.loads((ROOT/'evidence/archive_manifest.json').read_text())['files']
    for a in archives:expected[str(ROOT/a['original'])]=a['original_sha256']
    historical=json.loads((ROOT/'evidence/stage3/historical_defect_index.json').read_text())['protected_file_hashes'];expected.update(historical)
    def check(item):
        name,sha=item;p=Path(name);current=digest(p.read_bytes()) if p.is_file() else None
        return None if sha==current else dict(path=name,before=sha,after=current)
    with ThreadPoolExecutor(max_workers=8) as ex:changes=[r for r in ex.map(check,expected.items()) if r]
    allowed={str(repo/'second_point/README.md')};unexpected=[c for c in changes if c['path'] not in allowed]
    write(root/'readonly_check.json',dict(baseline_commit=before.get('baseline_commit','9f8c22724b309c9eabadceb7e39e721c9c15bacd'),protected_files=len(expected),tracked_paths=len(before['files']),original_seeds=len(before['seeds']),
        intentional_readme_update=[c for c in changes if c['path'] in allowed],unexpected_changes=unexpected,passed=not unexpected,
        scope='all initially tracked data/code including Stage4 rules/features/Random history; original50 S, pinned executables/runtime/library; archived originals and indexed historical files'))
    if unexpected:raise ValueError('READONLY_CHECK_FAILED')


def audit(root):
    root=Path(root).resolve();out=root/'contextual_bandit'
    with (out/'.writer.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise ValueError('AUDIT_REQUIRES_CLOSED_RUN') from exc
        return _audit(root)


def _audit(root):
    root=Path(root).resolve();out=root/'contextual_bandit';manifest=json.loads((out/'manifest.json').read_text());settings=manifest['settings'];actions,schema,features,hashes=inputs()
    if any(settings[k]!=v for k,v in hashes.items()):raise ValueError('FROZEN_INPUT_CHANGED')
    history=RewardHistory(out/'journal.jsonl',manifest['run_id'],settings['lambda'])
    strategy,_,updates,completed,_=replay(out,history,actions,schema,features,settings,hashes,FEATURE_ROOT)
    final=json.loads((out/'final_model.json').read_text())
    if canonical(final)!=canonical(strategy.snapshot()):raise ValueError('FINAL_MODEL_REPLAY_MISMATCH')
    if len(updates)!=completed:raise ValueError('UPDATE_RECORD_COUNT')
    lookup={a.action_id:a for a in actions};env=json.loads((out/'environment.json').read_text());artifacts=[];valid=[]
    for record in history.records:
        f=json.loads(Path(record['feedback_reference']).read_text());folder=Path(record['feedback_reference']).parent
        if record['reward_eligible']:
            refs=f['evidence_references'];w=json.loads(Path(refs['oracle']).read_text());assert checked_oracle(lookup[record['action_id']],w)
            barrier=json.loads((folder/'oracle_before_compilation.json').read_text());assert barrier['persisted_before_P1_compilation'] and barrier['oracle_sha256']==digest(Path(refs['oracle']).read_bytes())
            processes=json.loads((folder/'compilation.json').read_text());_,observations,comparisons=inspect_process(lookup[record['action_id']],w,processes,env,refs['raw_outputs'])
            admission=json.loads((folder/'P0_validation.json').read_text())
            for c,p in processes.items():
                assert p['command'][1:5]==['-std=c11','-fsyntax-only','-w','-I'] and admission['checks'][c]['returncode']==0
                assert p['stderr']==(folder/f'{c}.stderr.txt').read_text()
                assert observations[c]==f['compiler_observations'][c]['parsed'] and comparisons[c]==f['compiler_observations'][c]['comparison']
            artifacts.append(dict(action_id=record['action_id'],oracle_replayed=True,barrier_hash_valid=True,structured_diagnostics_reparsed=True,observations={c:dict(status=v['status'],matched_targets=len(v['matches'])) for c,v in comparisons.items()}));valid.append(record)
        else:artifacts.append(dict(action_id=record['action_id'],reward_eligible=False,reason=record['reward_ineligible_reason']))
    # Independent batch formula, separate from the online rank-one update loop.
    d=schema['dimension'];a=[[float(i==j)+math.fsum(features[r['action_id']][i]*features[r['action_id']][j] for r in valid) for j in range(d)] for i in range(d)]
    b=[math.fsum(r['defect_reward']*features[r['action_id']][i] for r in valid) for i in range(d)]
    error=max(abs(a[i][j]-final['A'][i][j]) for i in range(d) for j in range(d))
    assert all(math.isclose(a[i][j],final['A'][i][j],rel_tol=1e-11,abs_tol=1e-11) for i in range(d) for j in range(d))
    assert all(math.isclose(b[i],final['b'][i],rel_tol=1e-11,abs_tol=1e-11) for i in range(d));cholesky(final['A'])
    residual=max(abs(math.fsum(final['A'][i][j]*final['theta'][j] for j in range(d))-final['b'][i]) for i in range(d))
    initial=SharedLinearModel(d);probes=[]
    for r in history.records[:5]:
        x=features[r['action_id']];probes.append(dict(action_id=r['action_id'],uncertainty_initial=initial.score_context(x)[1],uncertainty_final=strategy.model.score_context(x)[1]))
    write(root/'model_replay.json',dict(run_id=history.run_id,completed_actions=completed,all_decisions_scores_and_tie_draws_replayed=True,all_model_snapshots_replayed=True,model_update_count=final['model_update_count'],
        A_batch_formula_max_absolute_roundoff=error,numerical_matrix_check_tolerance=1e-11,diagnostic_coordinate_tolerance=0,linear_system_max_residual=residual,
        A_trace=math.fsum(final['A'][i][i] for i in range(d)),A_frobenius_change_from_identity=math.sqrt(math.fsum((final['A'][i][j]-float(i==j))**2 for i in range(d) for j in range(d))),
        A_diagonal=[final['A'][i][i] for i in range(d)],b_all_zero=not any(final['b']),theta_all_zero=not any(final['theta']),probe_uncertainties=probes))
    write(root/'online_artifact_audit.json',dict(run_id=history.run_id,rounds=artifacts,exact_physical_byte_contract=True))
    readonly(root);print(json.dumps(dict(online_rounds=completed,model_updates=final['model_update_count'],all_replayed=True,readonly=True)))


def compare_random(root):
    root=Path(root);out=root/'contextual_bandit';bandit=json.loads((out/'summary.json').read_text());random_root=FEATURE_ROOT/'random_baseline';random_result=json.loads((random_root/'summary.json').read_text())
    keys=['attempted_actions','reward_eligible_actions','original_seeds','distinct_semantic_contexts','mr_distribution','family_distribution','cumulative','trusted_anomaly_patterns','confirmed_defects']
    features={r['action_id']:r for r in map(json.loads,(FEATURE_ROOT/'feature_vectors.jsonl').read_text().splitlines())}
    profiles={}
    for label,folder in [('random',random_root),('bandit',out)]:
        ids=[json.loads(line)['action_id'] for line in (folder/'rewards.jsonl').read_text().splitlines()]
        profiles[label]={role:sum(features[aid]['facts']['function_role']==role for aid in ids) for role in ('main','ordinary')}
    write(root/'random_comparison.json',dict(kind='single fixed engineering pool descriptive comparison; not a statistical test',bandit={k:bandit[k] for k in keys},random={k:random_result[k] for k in keys},
        selected_original_function_roles=profiles,random_reference=str(random_root/'summary.json'),random_reference_sha256=digest((random_root/'summary.json').read_bytes()),random_reexecuted=False,
        interpretation='Coverage and E/R differences concern exploration only. No demonstrated real defect discovery improvement, learned triggers, significance, or LLM necessity.'))
    curves=[]
    for label,folder in [('random',random_root),('bandit',out)]:
        rows=[json.loads(line) for line in (folder/'rewards.jsonl').read_text().splitlines()];visits=set();seeds=set();totals=dict(D=0.,E=0.,R=0.)
        for r in rows:
            if r['reward_eligible']:
                visits.add(r['semantic_context_signature']);seeds.add(r['seed_id'])
                for key,name in [('D','defect_reward'),('E','exploration_reward'),('R','joint_reward')]:totals[key]+=r[name]
            curves.append(dict(strategy=label,round_id=r['round_id'],action_id=r['action_id'],D=r['defect_reward'],E=r['exploration_reward'],R=r['joint_reward'],cumulative=dict(totals),semantic_coverage=len(visits),seed_coverage=len(seeds)))
    (root/'comparison_curves.jsonl').write_bytes(b''.join(canonical(r)+b'\n' for r in curves))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--phase',choices=('setup','audit','compare'),required=True);a=p.parse_args()
    {'setup':setup,'audit':audit,'compare':compare_random}[a.phase](a.root)
