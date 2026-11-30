"""Explicitly artificial diagnostics; never real compiler discoveries/rewards."""
import copy
from pathlib import Path
from .environment import PROJECT
from .active_run import save
from .unified_execution import read
from .unified_contract import CandidateAction,MRRegistry
from .diagnostic_parser import parse,VERSIONS,normalize
from .diagnostic_comparison import compare
from .test_feedback import make_feedback,pattern_signature,AnomalyHistory,diagnostic_fingerprint
from .framework_run import append_feedback,run_ids


def run(root):
    out=root/'synthetic';out.mkdir();old=PROJECT/'evidence/stage2h';pool=read(old/'combined_candidate_pool.json')['valid_candidates']
    i=next(i for i,a in enumerate(pool,1) if a['enrichment_family']=='nested_two_addresses');action=CandidateAction.from_record(pool[i-1]);folder=old/'experiment'/f'action_{i:03}'
    w=read(folder/'Oracle.json');MRRegistry().replay(w);view=MRRegistry().view(w)
    process=read(folder/'P1_validation.json')['checks']['gcc'];headers=[s for s in process['stderr'].splitlines() if ': error: ' in s]
    a=view['targets'][0]['anchors'][0];prefix=headers[0].split('error:')[0];base='\n'.join(headers)+'\n'
    cases=[('normal_control',base,[],{}),('missing_all','',['MISSING_TARGET_DIAGNOSTIC'],dict(status='ok',returncode=0)),
        ('missing_one',headers[0],['TARGET_COVERAGE_INCOMPLETE'],{}),
        ('wrong_category',prefix+"error: assignment of read-only variable 'x'",['TARGET_CATEGORY_MISMATCH'],{}),
        ('wrong_line',base.replace(f':{a["line"]}:{a["column"]}:',f':{a["line"]-1}:{a["column"]}:'),['TARGET_LOCATION_MISMATCH'],{}),
        ('wrong_column',base.replace(f':{a["line"]}:{a["column"]}:',f':{a["line"]}:{a["column"]+1}:'),['TARGET_LOCATION_MISMATCH'],{}),
        ('extra_error',base+f"{w['p1_file']}:1:1: error: assignment of read-only variable 'extra'\n",['UNEXPECTED_ERROR'],{}),
        ('unknown_category',prefix+'error: unmapped diagnostic',['TARGET_CATEGORY_MISMATCH'],{}),
        ('unlocated_error','cc1: error: bad input',['UNPARSED_DIAGNOSTIC'],{}),
        ('missing_column',headers[0].replace(f':{a["column"]}: error:',': error:'),['UNPARSED_DIAGNOSTIC'],{}),
        ('unparsed_error','*** error ??? ***',['UNPARSED_DIAGNOSTIC'],{}),
        ('duplicate_errors',base+base,['AMBIGUOUS_TARGET_ASSIGNMENT','UNEXPECTED_ERROR'],{}),
        ('warning_only',base.replace(': error:',': warning:'),['MISSING_TARGET_DIAGNOSTIC'],dict(status='ok',returncode=0)),
        ('ice','internal compiler error: synthetic crash',['COMPILER_CRASH'],{}),
        ('timeout','',['COMPILER_TIMEOUT'],dict(status='timeout',returncode=None)),
        ('signal_crash','',['COMPILER_CRASH'],dict(status='crashed',returncode=-11)),
        ('execution_failed','',['EXECUTION_FAILED'],dict(status='execution_failed',returncode=None)),
        ('oracle_tamper',base,['ORACLE_INVALID'],{})]
    results=[];feedbacks=[];observed={};sources={w['p1_file']:Path(w['p1_file']).read_bytes()}
    run_id=run_ids(root)['synthetic'];history=AnomalyHistory(out/'history.json',run_id,'SYNTHETIC_FIXTURE')
    for name,text,expected,overrides in cases:
        case=out/name;case.mkdir();(case/'input.stderr.txt').write_text(text)
        p=dict(process,stderr=text,**overrides);obs=parse(p,'gcc',VERSIONS['gcc'],str(case/'input.stderr.txt'),sources,view['identifiers'])
        valid=name!='oracle_tamper'
        if not valid:
            bad=copy.deepcopy(w);bad['p1_sha256']='tampered'
            save(case/'Oracle_tampered.json',dict(bad,synthetic_fixture=True))
            try:MRRegistry().replay(bad)
            except ValueError:pass
            else:raise AssertionError('tampered Oracle accepted')
        comparison=compare(view if valid else None,obs,valid);passed=set(expected)<=set(comparison['anomaly_types'])
        if name=='normal_control':passed=comparison['status']=='NORMAL'
        reproductions={}
        if name in ('missing_one','wrong_category','unparsed_error'):
            reproductions['gcc']=[]
            for number in (2,3):
                repeated_text=base if name=='wrong_category' else text
                reference=case/f'repeat{number}.stderr.txt';reference.write_text(repeated_text)
                repeated=parse(dict(p,stderr=repeated_text),'gcc',VERSIONS['gcc'],str(reference),sources,view['identifiers'])
                result=dict(evidence_kind='SYNTHETIC_FIXTURE',parsed=repeated,comparison=compare(view,repeated),diagnostic_fingerprint=diagnostic_fingerprint(repeated))
                save(case/f'repeat{number}.json',result);reproductions['gcc'].append(result)
        fb=make_feedback(action,run_id,'SYNTHETIC_FIXTURE',view if valid else None,{'gcc':obs},{'gcc':comparison},
            dict(oracle=str(folder/'Oracle.json'),fixture_input=str(case/'input.stderr.txt')),valid,reproductions=reproductions)
        fb['fixture_name']=name;fb['history']=history.append(fb,w['p1_sha256']);assert not fb['reward_eligible']
        save(case/'TestFeedback.json',fb);append_feedback(root,fb);feedbacks.append(fb);observed[name]=(obs,comparison)
        results.append(dict(name=name,expected=expected,actual=comparison['anomaly_types'],passed=passed,evidence_kind='SYNTHETIC_FIXTURE'))
    obs,cmp=observed['wrong_category'];first=pattern_signature(view,obs,cmp)['signature']
    renamed=copy.deepcopy(obs);original_name=next(iter(view['identifiers']))
    # Deterministic role-preserving renaming, separately from Oracle validity.
    raw=f"cannot assign to variable '{original_name}' with const-qualified data member '{original_name}'"
    msg1=normalize(raw,{original_name:'<id:role>'});msg2=normalize(raw.replace(original_name,'random_renamed_777'),{'random_renamed_777':'<id:role>'})
    assert msg1==msg2
    d1=copy.deepcopy(obs);d2=copy.deepcopy(obs)
    for x in d1['diagnostics']:x['normalized_message']=msg1
    for x in d2['diagnostics']:x.update(normalized_message=msg2,file='/tmp/random/P1.c',line=987,raw_message='renamed raw source')
    same=pattern_signature(view,d1,cmp)['signature']==pattern_signature(view,d2,cmp)['signature']
    otherobs,othercmp=observed['wrong_column'];different=first!=pattern_signature(view,otherobs,othercmp)['signature']
    duplicate_seen=history.append(feedbacks[3],w['p1_sha256'])['pattern_seen_before']
    independent=AnomalyHistory(out/'other_run_history.json','other-synthetic','SYNTHETIC_FIXTURE')
    isolated=not independent.query(first)
    assert same and different and isolated and all(duplicate_seen.values())
    by_name={f['fixture_name']:f for f in feedbacks}
    assert by_name['missing_one']['review_status']['gcc']=='REPRODUCIBLE_CANDIDATE'
    assert by_name['wrong_category']['review_status']['gcc']=='NOT_REPRODUCIBLE'
    assert by_name['unparsed_error']['review_status']['gcc']=='TOOL_OR_ORACLE_ISSUE'
    signature_result=dict(evidence_kind='SYNTHETIC_FIXTURE',same_pattern_stable=True,confirmed_identifier_renaming_and_path_normalization=same,
        distinct_anomaly_modes_separate=different,repeat_signature_found=True,independent_run_history_empty=isolated,
        normalization_keeps_type_qualifier_operation=True,root_cause_inference=False,synthetic_reward_eligible=False,
        stable_three_observations=True,unstable_three_observations=True,stable_unparsed_not_a_defect_candidate=True)
    save(root/'signature_validation.json',signature_result)
    save(root/'synthetic_fixture_summary.json',dict(evidence_kind='SYNTHETIC_FIXTURE',fixtures=len(results),passed=sum(r['passed'] for r in results),results=results,
        real_compiler_defects=0,reward_eligible=0,source_oracles_unchanged=True))
    assert all(r['passed'] for r in results),results
