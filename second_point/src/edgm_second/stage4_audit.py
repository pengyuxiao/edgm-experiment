"""Read-only artifact/identity audit and post-extraction decision boundary."""
import json
from pathlib import Path
import time
from concurrent.futures import ThreadPoolExecutor
from .context_run import ROOT,POOL,write
from .context_features import FeatureEncoder
from .source_edit import digest
from .unified_contract import CandidateAction
from .unified_execution import checked_oracle,inspect_process
from .reward_history import RewardHistory
from .random_baseline import UniformRandom,state_hash


def seal(root):
    root=Path(root);rows=[json.loads(line) for line in (root/'feature_vectors.jsonl').read_text().splitlines()]
    pool=json.loads(POOL.read_text())['valid_candidates']
    if [r['action_id'] for r in rows]!=[a['candidate_id'] for a in pool]:raise ValueError('FEATURE_POOL_ORDER')
    for row in rows:
        if FeatureEncoder().encode(row['facts'])!=row['vector']:raise ValueError('VECTOR_REENCODING')
    write(root/'feature_predecision_boundary.json',dict(completed_ns=time.time_ns(),pool_sha256=digest(POOL.read_bytes()),vectors_sha256=digest((root/'feature_vectors.jsonl').read_bytes()),schema_sha256=digest((root/'feature_schema.json').read_bytes()),all_features_complete_before_online=True))


def audit(root):
    root=Path(root);repo=ROOT.parent;before=json.loads((root/'before_hashes.json').read_text())
    expected={str(repo/k):v for k,v in before['files'].items()};expected.update(before['seeds']);expected.update(json.loads((root/'protected_environment.json').read_text()))
    archives=json.loads((ROOT/'evidence/archive_manifest.json').read_text())['files']
    for item in archives:expected[str((ROOT/item['original']).resolve())]=item['original_sha256']
    historical=json.loads((ROOT/'evidence/stage3/historical_defect_index.json').read_text())['protected_file_hashes']
    expected.update(historical)
    def check(item):
        name,sha=item;p=Path(name);now=digest(p.read_bytes()) if p.is_file() else None
        return None if now==sha else dict(path=name,before=sha,after=now)
    with ThreadPoolExecutor(max_workers=8) as ex:changes=[c for c in ex.map(check,expected.items()) if c]
    write(root/'readonly_check.json',dict(protected_files=len(expected),original_seeds=len(before['seeds']),archived_originals=len(archives),indexed_untracked_historical_files=len(historical),changes=changes,passed=not changes,scope='all initially tracked files including preexisting deletions, original 50 sources, compiler executables/Python/binding/libclang/runtime files; existing archived JSON verified against immutable archive manifest, indexed historical files against Stage3 stored hashes; new Stage4 files excluded'))
    manifest=json.loads((root/'random_baseline/manifest.json').read_text());h=RewardHistory(root/'random_baseline/journal.jsonl',manifest['run_id'],manifest['settings']['lambda'])
    pool=[CandidateAction.from_record(r) for r in json.loads(POOL.read_text())['valid_candidates']];byid={a.action_id:a for a in pool};remaining=list(pool);strategy=UniformRandom(manifest['settings']['seed']);rounds=[]
    boundary=json.loads((root/'feature_predecision_boundary.json').read_text())
    if boundary['completed_ns']>=manifest['created_ns']:raise ValueError('FEATURES_NOT_COMPLETE_BEFORE_RUN')
    for event in h.events:
        if event['kind']!='BEGIN':continue
        d=event['payload']['decision'];before_hash=state_hash(strategy);a=strategy.choose(remaining)
        if a.action_id!=d['action_id'] or d['selection_probability']!=1/len(remaining) or before_hash!=d['rng_state_before_sha256']:raise ValueError('NONUNIFORM_SELECTION_REPLAY')
        remaining.remove(a)
    for record in h.records:
        f=json.loads(Path(record['feedback_reference']).read_text());refs=f.get('evidence_references',{});p=Path(record['feedback_reference']).parent
        if record['reward_eligible']:
            w=json.loads(Path(refs['oracle']).read_text());assert checked_oracle(byid[record['action_id']],w)
            barrier=json.loads((p/'oracle_before_compilation.json').read_text());assert barrier['persisted_before_P1_compilation'] and barrier['oracle_sha256']==digest(Path(refs['oracle']).read_bytes())
            comp=json.loads((p/'compilation.json').read_text());admission=json.loads((p/'P0_validation.json').read_text())
            env=json.loads((root/'random_baseline/environment.json').read_text())
            _,observations,comparisons=inspect_process(byid[record['action_id']],w,comp,env,refs['raw_outputs'])
            for name in comp:
                assert observations[name]==f['compiler_observations'][name]['parsed'] and comparisons[name]==f['compiler_observations'][name]['comparison']
            for name,process in comp.items():
                assert process['command'][1:5]==['-std=c11','-fsyntax-only','-w','-I']
                assert process['stderr']==(p/f'{name}.stderr.txt').read_text()
                assert admission['checks'][name]['returncode']==0
            assert record['exploration_reward']==event_preview(h,record['action_id'])
            rounds.append(dict(action_id=record['action_id'],oracle_valid=True,oracle_barrier_hash_valid=True,p0_dual_returncode_zero=True,raw_stderr_matches=True,structured_diagnostics_reparsed=True,feedback_sha256=digest(Path(record['feedback_reference']).read_bytes()),observations={c:dict(status=o['comparison']['status'],target_errors=len(o['comparison']['matches'])) for c,o in f['compiler_observations'].items()}))
        else:rounds.append(dict(action_id=record['action_id'],reward_eligible=False,reason=record['reward_ineligible_reason']))
    write(root/'online_artifact_audit.json',dict(run_id=h.run_id,rounds=rounds,uniform_sequence_replayed=True,history_replayed=True,features_before_run=True))
    if changes:raise ValueError('READONLY_PROTECTION_FAILED')
    print(json.dumps(dict(readonly=True,protected_files=len(expected),online_rounds=len(rounds))))


def event_preview(history,aid):return next(e['payload']['exploration_preview'] for e in history.events if e['kind']=='BEGIN' and e['payload']['action']['action_id']==aid)

if __name__=='__main__':
    import sys
    (seal if sys.argv[1]=='seal' else audit)(sys.argv[2])
