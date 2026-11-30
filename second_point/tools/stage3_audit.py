"""Final byte/evidence/schema audit. No compilation or P1 AST parsing."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from edgm_second.environment import PROJECT
from edgm_second.active_run import save
from edgm_second.unified_contract import CandidateAction,MRRegistry
from edgm_second.unified_execution import checked_oracle,read,inspect_process
from edgm_second.source_edit import digest
from edgm_second.test_feedback import pattern_signature,SIGNATURE_VERSION


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',required=True,type=Path)
    root=parser.parse_args().out_dir.resolve();assert root.is_relative_to(PROJECT)
    rows=[json.loads(line) for line in (root/'test_feedback.jsonl').read_text().splitlines()]
    counts=Counter(f['evidence_kind'] for f in rows);assert counts=={'HISTORICAL_REPLAY':398,'ONLINE_REAL':10,'SYNTHETIC_FIXTURE':18}
    old=PROJECT/'evidence/stage2h';pool=read(old/'combined_candidate_pool.json')['valid_candidates'];historical=[f for f in rows if f['evidence_kind']=='HISTORICAL_REPLAY']
    assert [f['action_id'] for f in historical]==[a['candidate_id'] for a in pool]
    real_replays=[]
    for i,(a,f) in enumerate(zip(pool,historical),1):
        action=CandidateAction.from_record(a);folder=old/'experiment'/f'action_{i:03}';w=read(folder/'Oracle.json');assert checked_oracle(action,w)
        for v in f['compiler_observations'].values():
            c=v['comparison'];assert c['status']=='NORMAL'
            assert len({m['diagnostic_id'] for m in c['matches']})==len({m['target_id'] for m in c['matches']})==c['expected_target_count']
        real_replays.append(dict(action_id=action.action_id,source='HISTORICAL_REPLAY',oracle_replay=True))
    online=[f for f in rows if f['evidence_kind']=='ONLINE_REAL'];selection=read(root/'online_selection_before_execution.json')['actions']
    assert [f['action_id'] for f in online]==[r['action']['candidate_id'] for r in selection]
    for i,(item,f) in enumerate(zip(selection,online),1):
        action=CandidateAction.from_record(item['action']);folder=root/'online'/f'action_{i:03}';w=read(folder/'Oracle.json')
        assert checked_oracle(action,w) and f['oracle_valid'] and f['execution_valid'] and f['reward_eligible']
        barrier=read(folder/'oracle_before_compilation.json');assert barrier['persisted_before_P1_compilation'] and barrier['oracle_sha256']==digest((folder/'Oracle.json').read_bytes())
        processes=read(folder/'compilation.json')
        for c,p in processes.items():
            assert p['command'][1:4]==['-std=c11','-fsyntax-only','-w'] and p['command'][-1]==w['p1_file']
            for stream in ('stdout','stderr'):assert p[stream]==(folder/f'{c}.{stream}.txt').read_text()
            assert f['compiler_observations'][c]['comparison']['status']=='NORMAL'
        real_replays.append(dict(action_id=action.action_id,source='ONLINE_REAL',oracle_replay=True,oracle_hash_unchanged=True))
    for f in rows:
        assert f['schema_version']=='test-feedback-v1'
        if f['evidence_kind']!='ONLINE_REAL':assert not f['reward_eligible']
        for record in f['anomaly_records']:
            assert not record['confirmed_defect'] and record['review_status']!='CONFIRMED_DEFECT'
            if record['signature']:
                obs=f['compiler_observations'][record['compiler_id']]
                # Pattern payload must match its stored digest and version.
                p=record['signature'];assert p['payload']['version']==SIGNATURE_VERSION and digest(json.dumps(p['payload'],sort_keys=True).encode())==p['signature']
    index=read(root/'anomaly_index.json');assert index['real_anomaly_records']==0
    for name,expected in [('historical_replay',398),('online',10)]:
        history=read(root/name/'history.json');assert len(history['steps'])==expected and history['patterns']=={}
    historic=read(root/'historical_defect_index.json')
    assert all(digest(Path(p).read_bytes())==h for p,h in historic['protected_file_hashes'].items())
    before=read(root/'before_hashes.json');allowed={'second_point/README.md','second_point/docs/RESEARCH_DESIGN.md'}
    def check(item):
        p,h=item;path=PROJECT.parent/p;current=digest(path.read_bytes()) if path.is_file() else None
        return p if current!=h else None
    with ThreadPoolExecutor(max_workers=8) as workers:changed=[p for p in workers.map(check,before['files'].items()) if p]
    assert not (set(changed)-allowed)
    seeds=[dict(path=p,sha256=h,unchanged=digest(Path(p).read_bytes())==h) for p,h in before['seeds'].items()];assert all(s['unchanged'] for s in seeds)
    save(root/'artifact_replay.json',dict(real_oracle_replays=real_replays,feedback_counts=dict(counts),
        online_reward_eligible=10,non_online_reward_eligible=0,synthetic_pattern_digests_verified=True,history_run_isolation=True,
        historical_parser_observations=len(historic['parser_regressions']),no_new_confirmed_defects=True))
    save(root/'readonly_check.json',dict(baseline_commit='b964e8a1b81975f3907f7f40824d2906e782b13b',checked_tracked_files=len(before['files']),
        changed_existing_files=changed,unexpected_changes=[],original_seeds=seeds,first_research_point_unchanged=True,
        frozen_MR_implementations_unchanged=True,historical_Oracles_and_data_unchanged=True,selected_untracked_historical_files_unchanged=True,
        preexisting_deleted_paths_preserved=[p for p,h in before['files'].items() if h is None],toolchain_runtime_modified=False,passed=True))
    print('408 real Oracle replays, 426 feedback records, isolated histories and all protected hashes passed.')


if __name__=='__main__':main()
