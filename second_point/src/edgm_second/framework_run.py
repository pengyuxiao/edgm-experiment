"""Stage 3: offline real-evidence replay and ten frozen online repetitions."""
import argparse
from collections import Counter
import json
import uuid
from pathlib import Path
from .environment import PROJECT
from .active_run import save
from .source_edit import digest
from .unified_contract import CandidateAction,MRRegistry
from .unified_execution import read,checked_oracle,inspect_process,online
from .test_feedback import make_feedback,AnomalyHistory,diagnostic_fingerprint
from .diagnostic_parser import RULE_VERSION,RULES,VERSIONS,parse,byte_location
from .diagnostic_comparison import compare

FAMILIES=('split_pointer','nested_two_addresses','typedef_callback','aggregate_direct','aggregate_nested')


def new_run_ids():
    namespace='stage3-'+uuid.uuid4().hex
    return {kind:namespace+':'+kind for kind in ('offline','online','synthetic')}


def run_ids(root):
    # Existing saved evidence retains its original IDs. Every new prepared
    # experiment receives its own namespace before any result is observed.
    return read(root/'policy.json').get('run_ids',dict(offline='stage3-offline',online='stage3-online',synthetic='stage3-synthetic'))


def prepare(root):
    old=PROJECT/'evidence/stage2h';pool=read(old/'combined_candidate_pool.json')['valid_candidates']
    assert len(pool)==398 and len({a['candidate_id'] for a in pool})==398
    chosen=[]
    for family in FAMILIES:
        seen=set()
        for i,a in enumerate(pool,1):
            if a['enrichment_family']==family and a['seed_id'] not in seen:
                chosen.append(dict(historical_index=i,action=a));seen.add(a['seed_id'])
                if len(seen)==2:break
    assert len(chosen)==10
    save(root/'online_selection_before_execution.json',dict(rule='first two distinct seeds per family, in frozen stage2h order; independent of replay results',actions=chosen))
    save(root/'policy.json',dict(schema='stage3-policy-v1',run_ids=new_run_ids(),offline_actions=398,online_actions=10,observations_per_anomaly=3,
        automatic_confirmation=False,history_isolation='run_id and evidence_kind',reward_computed=False,
        coordinate_scope='GCC display columns ASCII/tab8/é/中; Clang UTF8 byte columns; unsupported conversion fails closed'))
    save(root/'category_rules.json',dict(version=RULE_VERSION,versions=VERSIONS,rules=RULES))
    calibration=read(root/'coordinate_probe.json');source=(root/'coordinate_probe.c').read_bytes();expected=source.index(b'&r.v');checks={}
    for c,p in calibration['checks'].items():
        parsed=parse(p,c,VERSIONS[c],str(root/'coordinate_probe.json'),{str((root/'coordinate_probe.c').resolve()):source})
        errors=[d for d in parsed['diagnostics'] if d['severity']=='error']
        assert len(errors)==1 and errors[0]['byte_offset']==expected
        checks[c]=dict(reported_column=errors[0]['column'],coordinate_kind=errors[0]['coordinate_kind'],byte_offset=expected,exact=True)
    save(root/'coordinate_calibration.json',dict(evidence_kind='COORDINATE_CALIBRATION',checks=checks,
        source=str(root/'coordinate_probe.c'),reference=str(root/'coordinate_probe.json'),unsupported_characters='UNPARSED_DIAGNOSTIC, not approximate match'))


def append_feedback(root,feedback):
    with (root/'test_feedback.jsonl').open('a') as f:f.write(json.dumps(feedback,ensure_ascii=False)+'\n')


def offline(root):
    out=root/'historical_replay';out.mkdir();old=PROJECT/'evidence/stage2h';env=read(old/'environment.json')
    pool=read(old/'combined_candidate_pool.json')['valid_candidates'];run_id=run_ids(root)['offline'];history=AnomalyHistory(out/'history.json',run_id,'HISTORICAL_REPLAY')
    counts={c:Counter() for c in ('gcc','clang')};errors={c:Counter() for c in counts};disagreements=[];invalid=[]
    for i,a in enumerate(pool,1):
        action=CandidateAction.from_record(a);folder=old/'experiment'/f'action_{i:03}';refs=dict(oracle=str(folder/'Oracle.json'),admission=str(folder/'P0_validation.json'),source_compilation=str(folder/'P1_validation.json'))
        try:
            w=read(folder/'Oracle.json');checked_oracle(action,w)
            barrier=read(folder/'oracle_before_compilation.json');assert digest((folder/'Oracle.json').read_bytes())==barrier['oracle_sha256'] and barrier['persisted_before_P1_compilation']
            receipt=read(folder/'P1_validation.json');assert receipt['sha256']==w['p1_sha256'] and receipt['source_unchanged']
            admission=read(folder/'P0_validation.json');assert admission['sha256']==action.p0_sha256 and admission['status']=='valid'
            rawrefs={}
            for c,p in receipt['checks'].items():
                for stream in ('stderr','stdout'):assert (folder/f'{c}.{stream}.txt').read_text()==p[stream]
                assert p['command'][1:4]==['-std=c11','-fsyntax-only','-w'] and p['command'][-1]==w['p1_file']
                assert p['command'][0]==env['compilers'][c]['path']
                rawrefs[c]=str(folder/f'{c}.stderr.txt')
            refs['raw_outputs']=rawrefs
            view,observations,comparisons=inspect_process(action,w,receipt['checks'],env,rawrefs)
            # Any real discrepancy remains in the index; never change rules to
            # hit the expected historical total. Recompile it through online().
            feedback=make_feedback(action,run_id,'HISTORICAL_REPLAY',view,observations,comparisons,refs)
            feedback['history']=history.append(feedback,w['p1_sha256'])
            previous=read(folder/'diagnostics.json')
            for c,v in comparisons.items():
                counts[c].update([v['status']]);errors[c].update(d['diagnostic_category'] for d in observations[c]['diagnostics'] if d['severity'] in ('error','fatal error'))
                if (v['status']=='NORMAL')!=(previous[c]['status']=='TARGET_ERRORS_OBSERVED'):disagreements.append(dict(index=i,compiler=c,old=previous[c]['status'],new=v))
            save(out/f'action_{i:03}.json',dict(action=action.to_dict(),oracle_replay=True,feedback_action_id=feedback['action_id'],comparisons=comparisons,evidence_references=refs))
        except Exception as exc:
            invalid.append(dict(index=i,action_id=action.action_id,detail=f'{type(exc).__name__}: {exc}'))
            feedback=make_feedback(action,run_id,'HISTORICAL_REPLAY',None,{}, {},refs,False,'ORACLE_INVALID',detail=invalid[-1]['detail'])
            save(out/f'action_{i:03}.json',dict(action=action.to_dict(),oracle_replay=False,detail=invalid[-1]['detail']))
        append_feedback(root,feedback)
        if i%50==0:print(f'replayed {i}/398',flush=True)
    save(root/'replay_summary.json',dict(evidence_kind='HISTORICAL_REPLAY',actions=398,oracle_valid=398-len(invalid),
        compiler_observations=sum(sum(c.values()) for c in counts.values()),compiler_status_counts={c:dict(v) for c,v in counts.items()},
        compiler_error_categories={c:dict(v) for c,v in errors.items()},old_new_disagreements=disagreements,invalid=invalid,
        new_independent_defect_experiment=False,new_distinct_inputs=0))
    if disagreements:
        review=root/'historical_discrepancy_rechecks';review.mkdir()
        for i in sorted({d['index'] for d in disagreements}):
            fb=online(CandidateAction.from_record(pool[i-1]),review/f'action_{i:03}',read(root/'environment.json'),read(PROJECT/'evidence/stage2h/integer_profile.json'),run_id+':review',evidence_kind='HISTORICAL_DISCREPANCY_RECHECK')
            append_feedback(root,fb)


def smoke(root):
    out=root/'online';out.mkdir();selection=read(root/'online_selection_before_execution.json')['actions']
    env=read(root/'environment.json');profile=read(PROJECT/'evidence/stage2h/integer_profile.json');run_id=run_ids(root)['online'];history=AnomalyHistory(out/'history.json',run_id,'ONLINE_REAL');results=[]
    for i,item in enumerate(selection,1):
        action=CandidateAction.from_record(item['action']);feedback=online(action,out/f'action_{i:03}',env,profile,run_id,history)
        append_feedback(root,feedback);results.append(dict(action_id=action.action_id,mr_id=action.mr_id,family=action.enrichment_family,
            generation_status=feedback['generation_status'],oracle_valid=feedback['oracle_valid'],execution_valid=feedback['execution_valid'],reward_eligible=feedback['reward_eligible'],
            statuses={c:v['comparison']['status'] for c,v in feedback['compiler_observations'].items()},anomalies=len(feedback['anomaly_records'])))
        print(f'online {i}/10 {action.enrichment_family}',flush=True)
    save(root/'online_smoke_summary.json',dict(evidence_kind='ONLINE_REAL',actions=10,new_distinct_test_inputs=0,fixed_repetition_rule='first observation plus two repeats for an anomaly',results=results))


def index(root):
    feedback=[json.loads(line) for line in (root/'test_feedback.jsonl').read_text().splitlines()]
    anomalies=[a for f in feedback for a in f['anomaly_records']]
    kinds=sorted({f['evidence_kind'] for f in feedback})
    save(root/'anomaly_index.json',dict(records_by_evidence_kind={k:[a for a in anomalies if a['evidence_status']==k] for k in kinds},
        by_evidence_kind=dict(Counter(a['evidence_status'] for a in anomalies)),
        real_anomaly_records=sum(a['evidence_status'] in ('ONLINE_REAL','HISTORICAL_REPLAY') for a in anomalies),
        confirmed_new_defects=0,synthetic_included_in_real_count=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',required=True,type=Path)
    parser.add_argument('--phase',required=True,choices=['prepare','offline','online','index']);args=parser.parse_args();root=args.out_dir.resolve()
    if not root.is_relative_to(PROJECT):parser.error('evidence must stay within second_point')
    {'prepare':prepare,'offline':offline,'online':smoke,'index':index}[args.phase](root)


if __name__=='__main__':main()
