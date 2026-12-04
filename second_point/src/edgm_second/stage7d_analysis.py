"""Revalidate frozen receipts, orientation, and split without reading feedback."""
from collections import Counter, defaultdict
import json

from .context_run import write
from .reward_history import canonical
from .source_edit import digest
from .stage7c import B,read
from .stage7d_pairs import BASE,PairContract
from .stage7d_prior import fit
from .llm_prior import FusionLinUCB


def candidate_preference(row, output):
    p=output['preference']
    return row[p] if p in ('A','B') else p


def pair_analysis():
    idx=read(BASE/'llm_pair_receipt_index.json')
    plan=read(BASE/'llm_pair_sampling_plan.json')
    if [{k:r[k] for k in task} for r,task in zip(idx,plan['tasks'])]!=plan['tasks']:
        raise ValueError('PAIR_EXECUTION_ORDER')
    groups=defaultdict(list)
    for row in idx:
        receipt=read(BASE/row['receipt'])
        body={k:v for k,v in receipt.items() if k!='receipt_sha256'}
        if digest(canonical(body))!=row['receipt_sha256'] or receipt['input_sha256']!=row['input_sha256']:
            raise ValueError('RECEIPT_BINDING')
        payload=read(BASE/row['input'])
        if digest(canonical(payload))!=row['input_sha256']:
            raise ValueError('PAIR_PAYLOAD_CHANGED')
        valid_attempts=[]
        for attempt in receipt['attempts']:
            if 'validation' in attempt:
                checked=PairContract().validate(attempt['content'],payload)
                if checked!=attempt['validation']:
                    raise ValueError('CACHE_VALIDATION_CHANGED')
                if checked['status']=='VALID':
                    valid_attempts.append(attempt)
        if valid_attempts:
            chosen=valid_attempts[0]
            if (receipt['selected_attempt']!=chosen['number'] or
                    receipt['output']!=chosen['validation']['value']):
                raise ValueError('FIRST_VALID_ATTEMPT_CHANGED')
        elif receipt['output'] is not None:
            raise ValueError('UNVALIDATED_OUTPUT')
        groups[row['group']].append((row,receipt))
    summary={}
    for group,rows in groups.items():
        attempts=[a for _,r in rows for a in r['attempts']]
        summary[group]=dict(logical=len(rows),actual_attempts=len(attempts),format_valid_attempts=sum('validation' in a for a in attempts),
            reference_valid_attempts=sum('validation' in a and not any('reference' in e or 'endpoint' in e for e in a['validation']['errors']) for a in attempts),
            contract_valid_attempts=sum(a.get('validation',{}).get('status')=='VALID' for a in attempts),
            valid_receipts=sum(r['status']=='VALID' for _,r in rows),first_success=sum(r['selected_attempt']==1 for _,r in rows),
            preference=Counter(r['output']['preference'] for _,r in rows if r['output']),
            raw_structured_attempt_preferences=Counter(a['validation']['value']['preference'] for a in attempts if 'validation' in a),
            rejection=Counter(e for a in attempts for e in a.get('validation',{}).get('errors',[])),
            statuses=Counter(a['status'] for a in attempts),
            returned_models=Counter(a['returned_model'] for a in attempts if 'returned_model' in a),
            reported_versions=Counter(a['reported_model_version'] for a in attempts if 'reported_model_version' in a))
    write(BASE/'llm_pair_response_summary.json',summary)
    write(BASE/'pair_cache_replay.json',dict(verified=len(idx),network_requests=0,first_valid_selection_rechecked=True))
    main={r['pair']:(r,p) for k in ('within','cross') for r,p in groups[k]}
    for group,name in [('swap','order_bias_analysis'),('repeat','repeat_stability_analysis')]:
        valid,consistent=0,0
        differences=[]
        for row,receipt in groups[group]:
            r0,p0=main[row['pair']]
            if p0['output'] is None or receipt['output'] is None:
                continue
            valid+=1
            a=candidate_preference(r0,p0['output'])
            b=candidate_preference(row,receipt['output'])
            consistent+=int(a==b)
            if a!=b:
                differences.append(dict(pair=row['pair'],base=r0['receipt'],other=row['receipt'],first=a,second=b))
        write(BASE/(name+'.json'),dict(planned=len(groups[group]),valid_pairs=valid,consistent=consistent,differences=differences,
            consistent_all_rate=consistent/len(groups[group]),consistent_valid_rate=consistent/valid if valid else None))
    write(BASE/'equivalence_control_analysis.json',{k:summary[k] for k in ('self','rename')})
    ids={r[s] for r,_ in main.values() for s in ('A','B')}
    features={r['action_id']:r['facts'] for r in map(json.loads,(B/'feature_vectors.jsonl').read_text().splitlines()) if r['action_id'] in ids}
    props={}
    for field in ('mr_number','original_ast_depth','target_count','wrapper'):
        table=defaultdict(Counter)
        for row,receipt in main.values():
            if receipt['output']:
                a,b=(features[row[k]].get(field) for k in ('A','B'))
                table[str((a,b))][receipt['output']['preference']]+=1
        props[field]=dict(table)
    write(BASE/'preference_redundancy_analysis.json',dict(tables=props,
        inference='descriptive association only; a repeated label need not establish semantic evidence',approved_production_labels=0))
    review=BASE/'human_review'
    review.mkdir(exist_ok=True)
    selected=[dict(pair=r['pair'],input='../'+r['input'],receipt='../'+r['receipt'],disposition=None,analysis=None)
              for _,(r,p) in sorted(main.items())]
    if not (review/'independent_review.template.json').exists():
        write(review/'independent_review.template.json',dict(reviewer=None,reviewed=False,samples=selected))
    (review/'README.md').write_text('# 相对偏好独立审查\n\n核对局部源码与引用边。审查命题是否区分两边，以及是否只是复述目标约束。\n\n'+
        '\n'.join(f"- 比较 {r['pair']} [输入]({r['input']}) · [真实响应]({r['receipt']})" for r in selected)+'\n')


def prior_fixture():
    a,b=[1.]+[0.]*84,[0.]*85
    kind='SYNTHETIC_PRIOR_VALIDATION'
    p=fit([(a,b,'A')],evidence_kind=kind)
    swap=fit([(b,a,'B')],evidence_kind=kind)
    empty=fit([(a,a,'UNKNOWN')],evidence_kind=kind)
    same=fit([(a,a,'TIE')],evidence_kind=kind)
    vectors={'a':a,'b':b}
    schema=dict(schema_version='stage7d-fixture',dimension=85)
    strategy=FusionLinUCB(20261204,vectors,schema,'stage7d-fixture',.8,1.,
        evidence_kind='SYNTHETIC_BANDIT_ENVIRONMENT',theta_prior=p['theta'])
    before=strategy.contributions(vectors)
    strategy.model.update(a,0.)
    after=strategy.contributions(vectors)
    recovered=FusionLinUCB(20261204,vectors,schema,'stage7d-fixture',.8,1.,
        evidence_kind='SYNTHETIC_BANDIT_ENVIRONMENT',theta_prior=p['theta'])
    recovered.model.update(a,0.)
    assert p['theta']==swap['theta'] and same['theta']==empty['theta']==b
    assert recovered.snapshot()==strategy.snapshot() and p['residual']<1e-12
    write(BASE/'preference_prior_interface_validation.json',dict(fixture=p,swap_invariant=True,empty_zero=True,
        same_zero=True,initial=before,after_fixture_D_zero=after,model_replay_equal=True,
        production_prior_fitted=False,production_labels=0))



def search_audit():
    """Reconcile persisted executions with the frozen action and byte identities."""
    plan=read(BASE/'defect_exploration_plan.json')
    summary=read(BASE/'defect_exploration_summary.json')
    counted=Counter()
    classes=defaultdict(Counter)
    compiled_hashes=set()
    for index,row in enumerate(plan['actions'],1):
        folder=BASE/'defect_exploration'/f'{index:04}'
        if not (folder/'compilation.json').exists():
            counted['no_complete_compilation']+=1
            continue
        oracle=read(folder/'Oracle.json')
        sha=digest((folder/'P1.c').read_bytes())
        if sha!=row['p1_sha256'] or sha!=oracle['p1_sha256']:
            raise ValueError('P1_EXECUTION_HASH')
        barrier=read(folder/'oracle_before_compilation.json')
        if not barrier['persisted_before_P1_compilation'] or barrier['oracle_sha256']!=digest((folder/'Oracle.json').read_bytes()):
            raise ValueError('PRECOMPILE_BARRIER')
        compiled_hashes.add(sha)
        counted['dual_P1_compiled']+=1
        for name,process in read(folder/'compilation.json').items():
            classes[name][process['status']]+=1
            if process['command'][1:4]!=['-std=c11','-fsyntax-only','-w']:
                raise ValueError('CHANGED_COMPILER_CONTRACT')
        counted['reproduction_invocations']+=len(list(folder.glob('*.repeat[23].json')))
    anomalies=read(BASE/'anomaly_index.json')
    summary.update(census=counted,compiler_process_statuses=classes,unique_actually_compiled_P1=len(compiled_hashes),
        strict_location_only=sum(set(a['anomaly_types'])<= {'TARGET_LOCATION_MISMATCH'} for a in anomalies),
        stable_eligible_candidates=sum(a['review_status']=='REPRODUCIBLE_CANDIDATE' for a in anomalies),
        LLMinfluenced_selection=False)
    write(BASE/'defect_exploration_summary.json',summary)

if __name__=='__main__':
    prior_fixture()
    pair_analysis()
