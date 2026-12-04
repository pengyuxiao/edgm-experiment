"""Summarize fixed pilot receipts without promoting hypotheses to features."""
from collections import Counter, defaultdict
import json
from .context_run import write
from .stage7c import BASE, B, PRIORITY, Contract, read


def analyze():
    groups = {k: read(BASE/(k+'_index.json')) for k in ('primary', 'repeat')}
    receipts = {r['receipt']: read(BASE/r['receipt']) for rows in groups.values() for r in rows}
    plan = read(BASE/'candidate_sampling_plan.json')
    if [r['action_id'] for r in groups['primary']] != plan['primary']:
        raise ValueError('PRIMARY_ORDER')
    if [(r['action_id'],r['repeat']) for r in groups['repeat']] != [(i,k) for i in plan['repeated'] for k in (1,2)]:
        raise ValueError('REPEAT_ORDER')
    contract = Contract()
    for rows in groups.values():
        for row in rows:
            receipt = receipts[row['receipt']]
            payload = read(BASE/row['input_reference'])
            passing = []
            for attempt in receipt['attempts']:
                if 'validation' in attempt:
                    confirmed = contract.validate(attempt['content'],payload)
                    if confirmed != attempt['validation']:
                        raise ValueError('ATTEMPT_VALIDATION_REPLAY')
                    if confirmed['status']=='VALID':
                        passing.append(attempt)
            if passing:
                first=passing[0]
                if receipt['selected_attempt']!=first['number'] or receipt['output']!=first['validation']['value']:
                    raise ValueError('PRIMARY_ATTEMPT_SELECTION')
            elif receipt['output'] is not None:
                raise ValueError('UNVALIDATED_OUTPUT')
    totals = {}
    distributions = defaultdict(Counter)
    by_mr = defaultdict(Counter)
    issues = []
    for group, rows in groups.items():
        attempts = [a for r in rows for a in receipts[r['receipt']]['attempts']]
        totals[group] = dict(logical=len(rows), valid=sum(r['status']=='VALID' for r in rows),
            HTTP_attempts=len(attempts), retries=len(attempts)-len(rows),
            first_success=sum(receipts[r['receipt']]['selected_attempt']==1 for r in rows),
            final_status=Counter(r['status'] for r in rows), wire_status=Counter(a['status'] for a in attempts),
            format_valid_attempts=sum('validation' in a for a in attempts),
            format_invalid_attempts=sum('validation_error' in a for a in attempts),
            semantic_valid_attempts=sum(a.get('validation',{}).get('status')=='VALID' for a in attempts),
            returned_models=Counter(str(a['returned_model']) for a in attempts if 'returned_model' in a),
            reported_versions=Counter(a['reported_model_version'] for a in attempts if 'reported_model_version' in a))
        for r in rows:
            receipt = receipts[r['receipt']]
            for a in receipt['attempts']:
                errors = a.get('validation',{}).get('errors') or ([a['validation_error']] if 'validation_error' in a else [])
                if errors:
                    issues.append(dict(action=r['action_id'], repeat=r['repeat'], receipt=r['receipt'], attempt=a['number'], errors=errors))
            out = receipt['output']
            if out:
                for key,value in (('priority',out['priority']), ('state',out['assessment']['state']),
                                  ('kind',out['assessment']['kind']), *out['facts'].items()):
                    distributions[group+'/'+key][value] += 1
                if group=='primary':
                    by_mr[r['mr']][out['priority']] += 1
    write(BASE/'response_validation_summary.json', totals)
    primary = {r['action_id']: receipts[r['receipt']]['output'] for r in groups['primary']}
    matches = Counter(dict.fromkeys(('priority','state','kind','facts','complete'),0))
    valid_pairs = 0
    differences = []
    for r in groups['repeat']:
        a,b=primary[r['action_id']],receipts[r['receipt']]['output']
        if a is None or b is None:
            continue
        valid_pairs += 1
        matches.update(dict(priority=int(a['priority']==b['priority']), facts=int(a['facts']==b['facts']), complete=int(a==b),
                            **{k:int(a['assessment'][k]==b['assessment'][k]) for k in ('state','kind')}))
        if a!=b:
            differences.append(dict(action_id=r['action_id'], repeat=r['repeat'], primary_priority=a['priority'],
                repeat_priority=b['priority'], primary_assessment=a['assessment'], repeat_assessment=b['assessment']))
    write(BASE/'repeat_stability_analysis.json', dict(valid_pairs=valid_pairs, planned_pairs=52, matched=matches,
        same_input_differences=differences, comparison='repeat versus primary; invalid pairs count against all-request denominator'))
    write(BASE/'semantic_quality_analysis.json', dict(distributions=distributions, primary_priority_by_MR=by_mr,
        rejected_attempts=issues, rejection_reason_counts=Counter(e for row in issues for e in row['errors']), automatic_scope='exact facts, accepted references and priority shape',
        prose_truth='pending independent review', confirmed_independent_features=0))
    vectors = {r['action_id']:r for r in map(json.loads,(B/'feature_vectors.jsonl').read_text().splitlines()) if r['action_id'] in primary}
    checks={}
    fact_checks=Counter()
    rule_by_mr=defaultdict(set)
    for row in groups['primary']:
        i=row['action_id']
        f=vectors[i]['facts']
        p=read(BASE/row['input_reference'])['objective_facts']
        rule_by_mr[row['mr']].add(p['target_rule'])
        fact_checks['input_kind_matches'] += int(f['input_kind']==p['original_read_type'])
        expected = ('two_rules_shared_declaration' if row['mr']=='MR59' else
            'multiple_sites_shared_declaration' if f['target_count']>1 else 'single_constraint_site')
        fact_checks['target_relation_from_MR_and_target_count_matches'] += int(expected==p['target_relation'])
        fact_checks['fixed_mutation_scope_matches'] += int(p['mutation_scope']=='planned_P0_to_P1')
    fact_checks['MRs_with_single_rule_value'] = sum(len(values)==1 for values in rule_by_mr.values())
    equal_vectors=defaultdict(list)
    for i,out in primary.items():
        if out:
            equal_vectors[tuple(vectors[i]['vector'])].append((i,out))
    collisions=[dict(actions=[i for i,_ in group], priorities=[o['priority'] for _,o in group],
                     states=[o['assessment']['state'] for _,o in group], kinds=[o['assessment']['kind'] for _,o in group])
                for group in equal_vectors.values() if len(group)>1]

    for field in ('mr_number','wrapper','call_type_depth','input_kind','constraint_category','full_85'):
        partitions=defaultdict(list)
        for i,out in primary.items():
            if out:
                v=vectors[i]
                partitions[str(tuple(v['vector']) if field=='full_85' else v['facts'][field])].append((i,out['priority']))
        checks[field]=dict(groups=len(partitions), replicated_groups=sum(len(g)>1 for g in partitions.values()),
            conflicting_groups=[g for g in partitions.values() if len({v for _,v in g})>1],
            apparent_in_sample_accuracy=(sum(max(Counter(v for _,v in g).values()) for g in partitions.values())/
                sum(map(len,partitions.values()))) if partitions else None)
    write(BASE/'ast_llm_redundancy_analysis.json', dict(priority_group_checks=checks, objective_reconstruction=fact_checks, equal_vector_pairs=collisions,
        reconstructible={'target_rule':'Oracle by MR','mutation_scope':'fixed plan','target_relation':'Oracle target structure',
                         'original_read_type':'AST input type'}, approved_independent_dimensions=0,
        caveat='Singleton groups give no generalization evidence. Exact-input repeat disagreement measures instability.'))
    write(BASE/'proposed_feature_schema.json', dict(status='PENDING_INDEPENDENT_REVIEW', base_dimension=85,
        approved_new_dimension=0, fused_schema=None, ridge_priority_grades=PRIORITY,
        normalized_priorities={k:v/4 for k,v in PRIORITY.items()}, unknown=None,
        encoding='fixed one-hot for any future approved nominal field with separate unknown and missing'))
    review=BASE/'human_review'
    review.mkdir(exist_ok=True)
    items=[]
    for i in read(BASE/'candidate_sampling_plan.json')['repeated']:
        main=next(r for r in groups['primary'] if r['action_id']==i)
        repeat=[r for r in groups['repeat'] if r['action_id']==i]
        items.append(dict(action_id=i,mr=main['mr'],projection='../'+main['input_reference'],
            responses=['../'+r['receipt'] for r in [main,*repeat]],
            input_sha256=main['input_sha256'], receipt_sha256=[r['receipt_sha256'] for r in [main,*repeat]],
            automatic_status=[r['status'] for r in [main,*repeat]],
            independently_correct=None, hypothesis_supported=None, extra_over_static_evidence=None,
            priority_supported=None, independent_disposition=None, analysis=None))
    template=review/'independent_review.template.json'
    if not template.exists():
        write(template,dict(status='PENDING',reviewer=None,reviewed=False,samples=items))
    material=['# 阶段7C独立审查','','逐项核对S运算、P0片段及计划编辑，检查C11条款、节点、边与模型命题。建议删除可由AST或Oracle重建的事实字段。请单独记录假设是否获得证据支持、是否与静态证据重复，以及优先级是否有依据。引用存在只证明可定位。','']
    for item in items:
        refs=' · '.join(f'[响应 {j}]({p})' for j,p in enumerate(item['responses']))
        statuses='/'.join(item['automatic_status'])
        material.append(f"- {item['mr']} {item['action_id'][:12]} 自动状态 {statuses} · [源码和依赖投影]({item['projection']}) · {refs}")
    (review/'README.md').write_text('\n'.join(material)+'\n')


if __name__ == '__main__':
    analyze()
