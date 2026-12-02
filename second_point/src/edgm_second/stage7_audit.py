"""Independent source/Oracle replay and exact diagnostic reparse, not reward."""
import json
from pathlib import Path
from dataclasses import asdict
from .context_run import ROOT,write
from .unified_contract import MRRegistry,CandidateAction,BITFIELD,TYPEDEF,CONST
from .unified_execution import inspect_process
from .source_edit import digest
from .stage7_recipes import RECIPES,LEGACY_RECIPES,STANDARD
from .stage7_mr import computation_link
from .mr_library_sheet import load_sheet,updated_sheet

EXTENSION_REASONS={
 23:dict(reason='C11 incomplete generic association is accepted as a later-standard extension under the fixed error-only flags.',
         references=['https://gcc.gnu.org/pipermail/gcc-patches/2024-June/654270.html',
                     'https://lists.llvm.org/pipermail/cfe-commits/Week-of-Mon-20250303/681905.html']),
 34:dict(reason='Int-out-of-range enumerator accepted without error under -std=c11 -w; do not force an invalid oversized literal or add -pedantic-errors.',
         references=['https://releases.llvm.org/22.1.0/tools/clang/docs/DiagnosticsReference.html']),
 46:dict(reason='GCC accepts VM record members as a documented GNU extension; Clang rejects. Error-only dual validation is not available.',
         references=['https://gcc.gnu.org/onlinedocs/gcc/Variable-Length.html'])}


def audit_case(summary,env,certified=None):
    folder=Path(summary).parent;initial=json.loads(Path(summary).read_text())
    result=dict(mr_id=initial['mr_id'],directory=str(folder.resolve()),kind=folder.parents[1].name,initial_status=initial['status'])
    oracle=folder/'execution/Oracle.json'
    if not oracle.exists():return dict(result,status='NO_ORACLE',reason=initial.get('reason','GENERATION_FAILED'))
    w=json.loads(oracle.read_text());barrier=json.loads((folder/'execution/oracle_before_compilation.json').read_text())
    sha=digest(oracle.read_bytes());registry=MRRegistry(include_stage7a=True)
    if sha!=barrier['oracle_sha256'] or not barrier['persisted_before_P1_compilation']:raise ValueError('ORACLE_BARRIER_CHANGED')
    if certified is None:
        if not registry.replay(w):raise ValueError('ORACLE_REPLAY_FAILED')
        write(folder/'original_computation_link.json',computation_link(w['p0_file'],w['runtime'],w['provenance']))
    else:
        if not certified.get('oracle_replay') or certified['oracle_sha256']!=sha:raise ValueError('SOURCE_REPLAY_CERTIFICATE_MISMATCH')
        for name in ('s','p0','p1'):
            if digest(Path(w[name+'_file']).read_bytes())!=certified['source_hashes'][name]:raise ValueError('CERTIFIED_SOURCE_CHANGED')
        result['source_replay_reused_for_classifier_only']=True
    admission=json.loads((folder/'P0_validation.json').read_text());control=json.loads((folder/'control_validation.json').read_text())
    if admission['status']!='valid' or control['status']!='valid':raise ValueError('POSITIVE_CONTROL_CHANGED')
    if admission['sha256']!=w['p0_sha256'] or not admission['source_unchanged']:raise ValueError('P0_ADMISSION_CHANGED')
    action=CandidateAction(**json.loads((folder/'CandidateAction.json').read_text()))
    processes=json.loads((folder/'execution/compilation.json').read_text());refs={}
    for c,p in processes.items():
        if p['command'][1:5]!=['-std=c11','-fsyntax-only','-w','-I']:raise ValueError('COMPILER_CONTRACT_CHANGED')
        raw=folder/'execution'/f'{c}.stderr.txt'
        if p['stderr']!=raw.read_text():raise ValueError('RAW_STDERR_CHANGED')
        refs[c]=str(raw.resolve())
    view,observations,comparisons=inspect_process(action,w,processes,env,refs,registry)
    result.update(status='REPLAYED',oracle_replay=True,oracle_before_compilation=True,oracle_sha256=sha,
        action_id=action.action_id,source_hashes={k:w[k+'_sha256'] for k in ('s','p0','p1')},
        source=w['s_file'],flow=w['flow_model'],depth=w['depth'],
        source_position=w['provenance']['position'],target_count=len(view['targets']),
        P0_dual_valid=True,legal_control_dual_valid=True,observations=observations,comparisons=comparisons,
        returncodes={c:p['returncode'] for c,p in processes.items()},
        target_categories={t['category'] for t in view['targets']},independent_defect_confirmation=False)
    # JSON requires a deterministic list, not a set.
    result['target_categories']=sorted(result['target_categories'])
    write(folder/'replay_final_rules.json',result)
    return result


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--reuse-source-replay',action='store_true');args=parser.parse_args()
    root=ROOT/'evidence/stage7a';env=json.loads((root/'environment.json').read_text())
    files=sorted((root/'minimal').glob('*/r*/case_summary.json'))+sorted((root/'enriched').glob('*/r*/case_summary.json'))
    audited=[]
    certified={}
    if args.reuse_source_replay:
        archive=root/'source_replay_certificate.json'
        if not archive.exists():archive.write_bytes((root/'all_attempts_replay.json').read_bytes())
        previous=json.loads(archive.read_text())
        certified={c['directory']:c for c in previous['cases'] if c['status']=='REPLAYED'}
    # libclang's many short ctypes calls contend under Python threads. A
    # deterministic sequential replay also avoids duplicate cold AST work.
    for file in files:
        audited.append(audit_case(file,env,certified.get(str(file.parent.resolve()))))
        print(json.dumps(dict(replayed=len(audited),mr_id=audited[-1]['mr_id'],kind=audited[-1]['kind'])),flush=True)
    write(root/'all_attempts_replay.json',dict(cases=audited,source_replay_certificate=str(root/'source_replay_certificate.json') if args.reuse_source_replay else None,
        policy='original Oracles/raw diagnostics are not rewritten; current classifier replay is a separate derived artifact'))
    rows=load_sheet(root/'source_workbook.xlsx');by_mr={}
    reuse={1:(BITFIELD,'STAGE2E_BITFIELD_MR_VALIDATION.md','mr_member_bitfield_addressability.py','stage2e'),
           2:(TYPEDEF,'STAGE2A_MR_VALIDATION.md','mr_typedef_indirect_struct_arg.py','stage2a'),
           3:(CONST,'STAGE2H_CONST_AGGREGATE_MR.md','mr_member_const_aggregate_write.py','stage2h')}
    for item in rows:
        n=item['number'];mr=item['mr_id'];row=dict(item,processed=True)
        if n in reuse:
            runtime,doc,module,evidence=reuse[n];path=ROOT/'src/edgm_second'/module;report=ROOT/'docs'/doc
            row.update(status='REUSED_EXISTING_IMPLEMENTATION',completed=True,implementation_complete=True,strict_validation_passed=True,
                runtime_mr_id=runtime,reused_module=str(path),module_sha256=digest(path.read_bytes()),existing_report=str(report),report_sha256=digest(report.read_bytes()),
                evidence_reference=str(ROOT/'evidence'/evidence),validation_summary='Existing independently witnessed and dual-compiler validated MR; no redevelopment or historical rewrite.',reason='',
                standard_basis=dict(url=STANDARD,constraint_ids={1:['6.5.3.2p1','6.7.2.1p4'],2:['6.5.2.2p2'],3:['6.3.2.1p1','6.5.16p2']}[n],bounded_proof='reuse the existing formal MR proof and pinned historical validation report'))
        else:
            cases=[c for c in audited if c['mr_id']==mr];latest={}
            for kind in ('minimal','enriched'):
                options=[c for c in cases if c['kind']==kind]
                if not options:raise ValueError('UNPROCESSED_MR:'+mr+':'+kind)
                latest[kind]=max(options,key=lambda c:Path(c['directory']).name)
            ready=all(c.get('status')=='REPLAYED' for c in latest.values())
            normal=ready and all(x['status']=='NORMAL' for c in latest.values() for x in c['comparisons'].values())
            rejected_both=ready and all(all(v!=0 and v is not None for v in c['returncodes'].values()) for c in latest.values())
            if not ready:status='BLOCKED_IMPLEMENTATION_OR_PROOF';reason='; '.join(c.get('reason','') for c in latest.values())
            elif n in EXTENSION_REASONS and not rejected_both:status='IMPLEMENTED_ERROR_ONLY_LIMITED';reason=EXTENSION_REASONS[n]['reason']
            elif normal:status='IMPLEMENTED_STRICT_VALIDATED';reason=''
            elif rejected_both:
                status='IMPLEMENTED_TARGET_REJECTION_REVIEW_REQUIRED'
                details=['%s/%s:%s'%(kind,c,','.join(x['anomaly_types'])) for kind,item in latest.items() for c,x in item['comparisons'].items() if x['status']!='NORMAL']
                reason='Target error reported; '+ '; '.join(details)+'. Exact raw positions retained; no compiler defect confirmed.'
            else:status='IMPLEMENTED_DIAGNOSTIC_ANOMALY_REVIEW';reason='A target error is absent under fixed flags; retain as unconfirmed candidate.'
            recipe=RECIPES[n]
            row.update(runtime_mr_id=mr,status=status,completed=normal,implementation_complete=ready,
                strict_validation_passed=normal,dual_target_rejection_observed=rejected_both,
                validation_summary='; '.join(k+': '+','.join(c+':rc='+str(code)+','+v['comparisons'][c]['status'] for c,code in v.get('returncodes',{}).items()) for k,v in latest.items() if v.get('returncodes')),
                reason=reason,standard_basis=dict(url=STANDARD,constraint_ids=recipe.clause.split(';'),bounded_proof=recipe.reason),
                recipe=asdict(recipe),minimal_case=latest['minimal']['directory'],enriched_case=latest['enriched']['directory'],
                all_attempts=[c['directory'] for c in cases],scope='closed builtin/fresh-type capsules; not arbitrary native-C applicability',
                extension_policy=EXTENSION_REASONS.get(n),forwarding=recipe.flow,
                comparisons={k:v.get('comparisons',{}) for k,v in latest.items()})
        by_mr[mr]=row
    if len(by_mr)!=60 or any(not x['processed'] for x in by_mr.values()):raise ValueError('SIXTY_FINAL_STATES_REQUIRED')
    write(root/'mr_registry.json',dict(schema_version='stage7a-mr-library-v1',inventory_sha256=digest((root/'source_workbook.xlsx').read_bytes()),
        runtime_registry_opt_in='MRRegistry(include_stage7a=True); default historical registry remains the original three',mrs=list(by_mr.values())))
    # The original completion column says yes only after strict validation; all
    # other rows still explicitly identify implemented code vs pending review.
    updated_sheet(root/'source_workbook.xlsx',root/'蜕变策略_阶段7A更新.xlsx',by_mr)
    versions=root/'recipe_versions';versions.mkdir(exist_ok=True)
    write(versions/'v1.json',{f'MR{n:02d}':asdict(r) for n,r in LEGACY_RECIPES.items()})
    write(versions/'current.json',{f'MR{n:02d}':asdict(r) for n,r in RECIPES.items()})
    anomalies=[]
    for row in by_mr.values():
        if row['number']<4:continue
        for kind in ('minimal','enriched'):
            case=next(c for c in audited if c['directory']==row[kind+'_case'])
            for compiler,result in case.get('comparisons',{}).items():
                if result['status']!='NORMAL':anomalies.append(dict(mr_id=row['mr_id'],kind=kind,compiler=compiler,
                    directory=case['directory'],anomaly_types=result['anomaly_types'],known_error_only_extension=row['number'] in EXTENSION_REASONS,
                    review_status='NOT_A_CONFIRMED_DEFECT',defect_reward_eligible=False))
    write(root/'diagnostic_anomaly_candidates.json',dict(records=anomalies,confirmed_defects=0,policy='Exact local contract differences; no confirmation or reward inferred.'))
    summary=dict(total_workbook_entries=60,reused=3,new_entries_processed=57,
        bounded_implementations=sum(r.get('implementation_complete',False) for r in by_mr.values() if r['number']>=4),
        new_strictly_validated=sum(r['strict_validation_passed'] for r in by_mr.values() if r['number']>=4),
        new_dual_target_rejections=sum(r.get('dual_target_rejection_observed',False) for r in by_mr.values() if r['number']>=4),
        error_only_limited=[r['mr_id'] for r in by_mr.values() if r['status']=='IMPLEMENTED_ERROR_ONLY_LIMITED'],
        review_required=[r['mr_id'] for r in by_mr.values() if 'REVIEW' in r['status']],
        selected_minimal_cases=57,selected_real_enhanced_cases=57,all_attempt_cases=len(audited),
        candidate_actions=len([r for r in audited if r.get('action_id')]),
        selected_precondition_admitted_actions=sum(r.get('implementation_complete',False)*2 for r in by_mr.values() if r['number']>=4),
        strict_usable_new_MRs=sum(r['strict_validation_passed'] for r in by_mr.values() if r['number']>=4),
        single_TU_original_seeds_used=2,closed_source_proof_scope=True,general_native_candidate_extraction=False,
        confirmed_defects=0,llm_calls=0,bandit_rounds=0,reward_changes=False)
    write(root/'summary.json',summary)
    lines=['# MR01—MR60最终状态','', '| 编号 | 原策略 | 状态 | 完整验收 | 说明 |','|---|---|---|---|---|']
    for r in by_mr.values():lines.append(f'| {r["mr_id"]} | {r["name"]} | {r["status"]} | {"是" if r["completed"] else "否"} | {r["reason"]} |')
    (root/'registry_table.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
