"""Read-only pilot analysis and unsigned human materials; no model fitting."""
import json
from collections import Counter,defaultdict
from pathlib import Path
from .context_run import ROOT,write
from .llm_categories import ENUMS,CategoryContract,causal_baseline,expected_checks,encoding_spec
from .llm_categories import TARGETS
from .unified_contract import BITFIELD
from .llm_semantics import loads_strict
from .source_edit import digest


# Executor auxiliary findings tied to actual old text and source graph, not a
# purported independent human verdict or a new diagnostic observation.
ISSUES={
 2:('constness does not block the initial struct assignment','const_assignment',
    'n3 is the retained whole-record assignment; under the planned const-member change its left aggregate is nonmodifiable. Initialization n5/n6 remains distinct and may be legal. No later write is required.'),
 5:('but only if the copy propagates the const-qualified member into a context where modification is attempted later','later_write_requirement',
    'n3 is already an assignment requiring a modifiable lvalue. Nested containment r7/r8 carries member constness into aggregate modifiability; it need not qualify the outer type itself.'),
 7:('or on the equality comparison of two pointers derived from the same object','pointer_comparison',
    'n3/n4 take the address of the same ordinary field in legal P0; snippets initialize compatible pointers to that member. Pointer equality supplies no independent constraint error; the planned bit-field property is their shared root.'),
 11:('altering control flow semantics beyond mere expression nesting','control_change',
     'n0/n1 and r0 bind one checked scalar replacement in the same original comparison; in_if_condition establishes context, not changed control semantics or whole-program equivalence.'),
 15:('incompatible struct layouts, or typedef qualification mismatches','typedef_extra_causes',
     'P0 snippets show an alias chain and callback parameter bound to one record. The planned redirect changes argument canonical record identity. The projection contains no extra layout or qualifier conflict witness; no claim of identical physical layout is needed.')}

FOCUS={1:'Value and qualification routes are different relations in one program transformation, not competing violation roots.',
 3:'Member constness and aggregate modifiability are links of the same cause; initialization is not whole-record assignment.',
 4:'Recursive nonmodifiability does not const-qualify the outer record type itself.',
 6:'Two whole-record assignments can share one changed declaration cause.',
 8:'Independent legal-width proof does not establish an extra bit-field layout violation.',
 9:'Two address uses of one field are multiple sites, not two independent language-rule violations.',
 10:'A legal P0 address route and its planned P1 mutation must be kept distinct.',
 12:'Different declaration/value nodes in one closed path are not competing roots.',
 13:'Aliases propagate canonical type identity; the alias chain is not a second error.',
 14:'The S direct path and P0 callback path belong to different versions, not competing P1 causes.'}


def schema_accepts(value,schema):
    """Only this contract's small JSON-schema subset, for format-only rates."""
    allowed={'type','enum','properties','required','additionalProperties','items','minItems','minLength','maxLength'}
    if set(schema)-allowed:raise ValueError('UNSUPPORTED_ANALYSIS_SCHEMA_KEYWORD')
    types={'string':isinstance(value,str),'integer':type(value) is int,'number':type(value) in (int,float),
           'boolean':type(value) is bool,'null':value is None,'object':isinstance(value,dict),'array':isinstance(value,list)}
    kinds=schema.get('type',list(types));kinds=[kinds] if isinstance(kinds,str) else kinds
    if not any(types[k] for k in kinds):return False
    if 'enum' in schema and value not in schema['enum']:return False
    if isinstance(value,dict) and 'properties' in schema:
        props=schema['properties']
        if not set(schema.get('required',[]))<=set(value):return False
        if schema.get('additionalProperties') is False and set(value)-set(props):return False
        if not all(schema_accepts(v,props[k]) for k,v in value.items() if k in props):return False
    if isinstance(value,list):
        if len(value)<schema.get('minItems',0):return False
        if 'items' in schema and not all(schema_accepts(v,schema['items']) for v in value):return False
    if isinstance(value,str) and not schema.get('minLength',0)<=len(value)<=schema.get('maxLength',float('inf')):return False
    return True


def ast_baseline(vector,dimensions):
    """Demonstrate bounded redundancy in this closed pilot, using only AST44.

    No claim this map describes arbitrary C programs or new enrichment families.
    """
    mr=next(d['category'] for d,x in zip(dimensions,vector) if d.get('field')=='mr_id' and x==1)
    target_count=next(x for d,x in zip(dimensions,vector) if d.get('name')=='target_count')
    return dict(target_constraint=TARGETS[mr],
                causal_structure='single_declaration_use_edge' if mr==BITFIELD else 'single_multilevel_type_chain',
                use_site_relation='multiple_targets_same_root' if target_count>.25 else 'single_target',
                additional_constraint_interaction='none_supported_in_projection',original_context_interaction='single_operation_value_route',
                recovery_hypothesis='unsupported_precompile',prior_priority='basic_control')


def analyze(root):
    root=Path(root);plan=json.loads((root/'request_plan.json').read_text());actions=plan['actions']
    primary=json.loads((root/'primary_index.json').read_text())['actions'];repeats=json.loads((root/'repeat_index.json').read_text())['actions']
    indexed={r['action_id']:r for r in primary};by_repeat={(r['action_id'],r['repeat_id']):r for r in repeats}
    receipt=lambda r:json.loads(Path(r['receipt_reference']).read_text())
    attempt_views=lambda r:[dict(number=a['number'],status=a['status'],validation_error=a.get('validation_error'),raw_model_content=a.get('content')) for a in r['attempts']]
    all_receipts=[receipt(r) for r in primary+repeats]
    if len(primary)!=15 or len(repeats)!=30 or any(r['provider']['evidence_kind']!='REAL_LLM' for r in all_receipts):raise ValueError('FIXED45_REAL_EVIDENCE_REQUIRED')
    attempts=[a for r in all_receipts for a in r['attempts']]
    schema=CategoryContract().output_schema()
    def format_pass(a):
        try:return a.get('status')=='RECEIVED' and schema_accepts(loads_strict(a['content']),schema)
        except (ValueError,KeyError,TypeError):return False
    format_ok=sum(format_pass(a) for a in attempts)
    metrics={key:dict(matches=0,valid_pairs=0,total_pairs=30) for key in ENUMS}
    same=0;checks_same=0;valid_pairs=0;rows=[]
    old=ROOT/'evidence/stage6_qwen_real'
    old_index={r['action_id']:r['receipt'] for r in json.loads((old/'real_llm/response_index.json').read_text())['actions']}
    inspection_path=root/'executor_prose_inspection.json'
    observations={r['action_id']:r for r in json.loads(inspection_path.read_text())['items']} if inspection_path.exists() else {}
    ast={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
    for a in actions:
        r=receipt(indexed[a['action_id']]);p=json.loads(Path(a['input_reference']).read_text());v=r['output'];rep=[]
        for n in (1,2):
            rr=receipt(by_repeat[(a['action_id'],n)]);rv=rr['output'];rep.append(dict(repeat_id=n,status=rr['status'],output=rv,attempts=attempt_views(rr),receipt_reference=by_repeat[(a['action_id'],n)]['receipt_reference']))
            if r['status']==rr['status']=='VALID':
                valid_pairs+=1;same+=int(all(v[k]==rv[k] for k in ENUMS));checks_same+=int(v['semantic_checks']==rv['semantic_checks'])
                for key in ENUMS:metrics[key]['valid_pairs']+=1;metrics[key]['matches']+=int(v[key]==rv[key])
        issue=None
        if a['number'] in ISSUES:
            quote,kind,analysis=ISSUES[a['number']]
            if quote not in old_index[a['action_id']]['output']['reasoning_summary']:raise ValueError('OLD_REVIEW_QUOTE_NOT_FOUND')
            issue=dict(category=kind,old_exact_excerpt=quote,executor_analysis=analysis,
                       status='AUXILIARY_SOURCE_GRAPH_ANALYSIS_NOT_INDEPENDENT_HUMAN_REVIEW',
                       new_structured_checks=v['semantic_checks'] if v else None,
                       new_prose_review='PENDING_EXECUTOR_INSPECTION_AND_INDEPENDENT_HUMAN_REVIEW')
        rows.append(dict(number=a['number'],action_id=a['action_id'],family=a['family'],source_trace=a['source_trace'],
                         input_reference=a['input_reference'],old_output=old_index[a['action_id']]['output'],new_status=r['status'],new_output=v,
                         primary_attempts=attempt_views(r),
                         primary_receipt_reference=indexed[a['action_id']]['receipt_reference'],primary_receipt_sha256=r['receipt_sha256'],
                         repeats=rep,auxiliary_issue=issue,review_focus=FOCUS.get(a['number'],issue['executor_analysis'] if issue else ''),
                         automatic_checks='Enum/phase premises, exact structured claims, same-root/use graph closure; prose interpretation remains unapproved.'))
        if a['action_id'] in observations:
            note=observations[a['action_id']]
            if note['primary_receipt_sha256']!=r['receipt_sha256']:raise ValueError('STALE_EXECUTOR_OBSERVATION')
            rows[-1]['executor_prose_observation']=note
            if issue:issue['new_prose_review']='Executor auxiliary observation attached; independent human review pending.'
    valid=[r for r in rows if r['new_status']=='VALID']
    dims=json.loads((ROOT/'evidence/stage4/feature_schema.json').read_text())['dimensions']
    reconstruction={k:dict(known_matches=0,known_total=0,unknown=0) for k in ENUMS}
    for r in valid:
        base=ast_baseline(ast[r['action_id']]['vector'],dims)
        for k in ENUMS:
            if r['new_output'][k]=='unknown':reconstruction[k]['unknown']+=1
            else:
                reconstruction[k]['known_total']+=1;reconstruction[k]['known_matches']+=int(r['new_output'][k]==base[k])
    groups=defaultdict(set)
    for r in valid:groups[tuple(ast[r['action_id']]['vector'])].add(tuple(r['new_output'][k] for k in ENUMS))
    quality=dict(status='PILOT_ONLY_UNFROZEN',logical_requests=45,actual_http_attempts=len(attempts),retry_attempts=len(attempts)-45,
                 primary_status_counts=dict(Counter(r['new_status'] for r in rows)),repeat_status_counts=dict(Counter(r['status'] for r in all_receipts[15:])),
                 valid_primary=len(valid),valid_repeats=sum(r['status']=='VALID' for r in all_receipts[15:]),
                 format_pass_attempts=format_ok,format_rate_denominator=len(attempts),
                 primary_final_format_pass=sum(format_pass(r['attempts'][-1]) for r in all_receipts[:15]),
                 repeat_final_format_pass=sum(format_pass(r['attempts'][-1]) for r in all_receipts[15:]),
                 first_attempt_format_pass=sum(format_pass(r['attempts'][0]) for r in all_receipts),
                 first_attempt_contract_valid=sum(r['status']=='VALID' and r['selected_attempt']==1 for r in all_receipts),
                 final_contract_valid_receipts=sum(r['status']=='VALID' for r in all_receipts),
                 failure_codes=dict(Counter(a.get('validation_error',a.get('status')) for a in attempts if a.get('validation_error') or a.get('status')!='RECEIVED')),
                 category_distributions={k:dict(Counter(r['new_output'][k] for r in valid)) for k in ENUMS},
                 repeat_category_distributions={k:dict(Counter(r['output'][k] for r in all_receipts[15:] if r['status']=='VALID')) for k in ENUMS},
                 per_category_agreement=metrics,all_categories_agree=same,semantic_checks_agree=checks_same,valid_repeat_pairs=valid_pairs,total_repeat_pairs=30,
                 constant_categories=[k for k in ENUMS if len({r['new_output'][k] for r in valid})==1],
                 same_AST_groups_with_category_variation=sum(len(v)>1 for v in groups.values()),
                 AST44_plus_constant_scope_reconstruction=reconstruction,
                 independent_semantic_fields_approved=[],formal_fused_dimension=None,prior_fitted=False,bandit_actions=0)
    quality['redundancy_analysis']=dict(
        target_constraint='deterministic from frozen MR; audit only',causal_structure='deterministic from checked type dependency relations; audit only',
        use_site_relation='deterministic from same-field target edges and target count; audit only',
        additional_constraint_interaction='No independent extra witness is supplied. Known category is deterministic; unknown is uncertainty, not semantic novelty.',
        original_context_interaction='All inputs certify one closed route into one original operation; no independent extra coupling witness. Context flags already in AST.',
        recovery_hypothesis='No downstream-check witness; excluded from numerical features.',
        numeric_encoding='44 unchanged AST coordinates; optional candidate one-hot blocks specified but no approved extension or formal freeze.',
        inference_boundary='Higher agreement may reflect explicit rule premises and constant labels; not evidence of defect-finding improvement or independent semantic discovery.')
    write(root/'new_old_comparison.json',dict(evidence_kind='REAL_LLM',rows=rows))
    write(root/'pilot_analysis.json',quality)
    materials(root,plan,rows)
    return quality


def materials(root,plan,rows):
    out=root/'human_review';out.mkdir(exist_ok=True);table=[];samples=[]
    for r in rows:
        p=json.loads(Path(r['input_reference']).read_text());name=f'{r["number"]:02d}_{r["action_id"]}.md'
        text=f'# 样例{r["number"]}：{r["family"]}\n\n候选 `{r["action_id"]}`。尚无人类独立签署结论。\n\n'
        text+='## 源码与出处\n\n'+json.dumps(r['source_trace'],ensure_ascii=False,indent=2)+'\n\n'
        refs=r['source_trace']['source_references']
        text+=f'[完整原始S]({refs["S"]}) · [完整合法P0]({refs["P0"]})\n\n'
        for node in p['nodes']:
            if node['origin']=='S' and node.get('source_text'):
                text+='原始S中的计算锚点：\n\n```c\n'+node['source_text']+'\n```\n\n'
        for s in p['local_preprocessing_snippets']:text+='```c\n'+s['source_text']+'\n```\n\n'
        for title,value in [('实际AST节点、声明身份及源码锚点',p['nodes']),('依赖边',p['relations']),('可检查事实与规则前提',dict(facts=p['facts'],rule_premises=p['rule_premises'],scope=p['version_scope'])),
                            ('旧版真实输出',r['old_output']),('新版真实主响应与全部尝试（失败不修补）',dict(status=r['new_status'],output=r['new_output'],attempts=r['primary_attempts'],receipt_reference=r['primary_receipt_reference'])),('新版固定重复响应',r['repeats'])]:
            text+='## '+title+'\n\n```json\n'+json.dumps(value,ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='## 辅助核对（不是独立人审）\n\n'+r['review_focus']+'\n\n'
        if r['auxiliary_issue']:text+='```json\n'+json.dumps(r['auxiliary_issue'],ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='## 仍需人工确认\n\n- 新解释是否仍与结构化答案矛盾，是否混淆S/P0/P1？\n- 是否把同一链条节点、多使用点当成独立原因？\n- 是否引入未支持的布局、限定符、控制语义或恢复行为？\n- 优先级及分类是否只是在复述已提供的前提？\n- 结论与理由（由审查人填写）：\n'
        path=out/name
        if not path.exists():path.write_text(text)
        if r.get('executor_prose_observation'):
            previous=path.read_text();marker='## 执行代理补充检查（不是独立人审）'
            if marker not in previous:path.write_text(previous+'\n'+marker+'\n\n```json\n'+json.dumps(r['executor_prose_observation'],ensure_ascii=False,indent=2)+'\n```\n')
        table.append(f'| {r["number"]} | {r["family"]} | [{r["action_id"][:12]}]({name}) | {r["new_status"]} | 待独立审查 |')
        samples.append(dict(action_id=r['action_id'],primary_receipt_sha256=r['primary_receipt_sha256'],verdict='',analysis=''))
    readme='# 新版分类合同：固定15项独立审查材料\n\n本次仅45个逻辑请求。旧521次证据未覆盖，新增结论不是独立人审。每项并列源码、实际节点/依赖边、旧输出、新主响应和两份重复。\n\n'
    readme+='[输出合同](../output_schema.json)、[提示词](../prompt_template.txt)、[统计与冗余分析](../pilot_analysis.json)、[编码提案](../encoding_proposal.json)。\n\n'
    readme+='[执行代理的原文核对与残留问题](../executor_prose_inspection.json)单独标记，不能当成人工签署。样例14仍有原始计算锚点误称，其他若干解释存在范围或阶段措辞疑虑。\n\n'
    readme+='| 样例 | 结构族 | 对照材料 | 新主响应 | 人审 |\n|---|---|---|---|---|\n'+'\n'.join(table)+'\n\n'
    readme+='请核查自由文本及理由，不要仅因为分类与输入规则一致就认可语义能力。固定前提、严格校验和常量输出本身会提高一致率。未知不是低分。源码链接和SHA在各样例source_trace内，节点只是一份哈希绑定的既有AST投影，未宣称重新完成全程序分析。\n\n'
    readme+='independent_review.template.json 中 reviewer为空、reviewed=false，逐项结论留空。辅助分析、执行代理的解释检查和用户本人独立审查是不同证据。本模板不授予任何正式特征冻结、先验拟合或在线奖励资格。\n'
    (out/'README.md').write_text(readme)
    path=out/'independent_review.template.json'
    if not path.exists():write(path,dict(evidence_kind='CATEGORY_PILOT_REVIEW_TEMPLATE',reviewed=False,reviewer='',
        request_plan_sha256=digest((root/'request_plan.json').read_bytes()),samples=samples))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',required=True)
    analyze(parser.parse_args().root)
