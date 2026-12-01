"""Prepare all precompile inputs, collect typed caches, inspect and freeze.

Real and double artifacts have different roots and evidence kinds. No request
is made without configuration; missing output is never fabricated.
"""
import json
from pathlib import Path
from collections import Counter,defaultdict
from .context_run import ROOT,POOL,write
from .bandit_run import inputs
from .llm_inputs import build_input
from .llm_semantics import PROMPT,VERSION,PROMPT_VERSION,output_schema,fused_schema,fuse,FIELDS,SCORES
from .llm_provider import config_from_env,ChatProvider,FixedTestProvider,FeatureCache,REAL,DOUBLE
from .llm_prior import fit_prior
from .reward_history import canonical,atomic
from .source_edit import digest


def prepare(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);(root/'inputs').mkdir(exist_ok=True)
    actions,_,_,hashes=inputs();rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())};manifest=[];failures=[]
    for a in actions:
        try:
            payload,trace=build_input(a,rows[a.action_id]);path=root/'inputs'/(trace['input_sha256']+'.json')
            if path.exists() and path.read_bytes()!=canonical(payload)+b'\n':raise ValueError('EXISTING_INPUT_CHANGED')
            atomic(path,canonical(payload)+b'\n');manifest.append(dict(**trace,family=a.enrichment_family,input_reference=str(path.resolve())))
        except Exception as exc:failures.append(dict(action_id=a.action_id,reason=f'{type(exc).__name__}: {exc}'))
    write(root/'llm_input_manifest.json',dict(schema_version='llm-input-manifest-v1',hashes=hashes,successful_inputs=len(manifest),failed_inputs=failures,actions=manifest,
        review_selection_rule='first3 action_ids lexicographically per family, fixed before any LLM response or new compilation',normalization='canonical complete projection; not MR/family-only merging'))
    write(root/'llm_output_schema.json',output_schema());write(root/'scoring_rubric.json',__import__('edgm_second.llm_semantics',fromlist=['RUBRIC']).RUBRIC)
    (root/'prompt_template.txt').write_text(PROMPT);write(root/'fused_feature_schema.json',fused_schema())
    config=config_from_env();write(root/'llm_config_redacted.json',config)
    return manifest


def selected(manifest):
    result=[]
    for family in sorted({a['family'] for a in manifest}):result.extend(sorted([a for a in manifest if a['family']==family],key=lambda a:a['action_id'])[:3])
    return result


def quality(rows,receipts,ast_rows):
    valid=[r for r in receipts if r['receipt']['status']=='VALID'];byid={r['action_id']:r['receipt'] for r in valid};groups={};distributions={k:dict(Counter(str(r['receipt']['output'][k]) for r in valid)) for k in SCORES}
    for field in ('mr_id','family'):
        groups[field]={}
        for key in sorted({ast_rows[r['action_id']]['facts'][field] for r in valid}):
            group=[r for r in valid if ast_rows[r['action_id']]['facts'][field]==key]
            groups[field][key]={k:dict(Counter(str(r['receipt']['output'][k]) for r in group)) for k in SCORES}
    fused=[];same_ast=defaultdict(set)
    for r in valid:
        ast=ast_rows[r['action_id']]['vector'];v=fuse(ast,r['receipt']['output']);fused.append(v);same_ast[tuple(ast)].add(tuple(v[-4:]))
    correlations=[]
    if len(valid)>1:
        import math
        for field in FIELDS:
            ys=[r['receipt']['output'][field]/4 for r in valid];my=sum(ys)/len(ys)
            for i in range(len(ast_rows[valid[0]['action_id']]['vector'])):
                xs=[ast_rows[r['action_id']]['vector'][i] for r in valid];mx=sum(xs)/len(xs);vx=sum((x-mx)**2 for x in xs);vy=sum((y-my)**2 for y in ys)
                correlations.append(dict(llm_field=field,ast_index=i,pearson=None if not vx or not vy else sum((x-mx)*(y-my) for x,y in zip(xs,ys))/math.sqrt(vx*vy),exactly_same=xs==ys))
    errors=[a['validation_error'] for r in receipts for a in r['receipt']['attempts'] if 'validation_error' in a]
    evidence_errors=[e for e in errors if e.startswith(('UNKNOWN_OR_DUPLICATE_EVIDENCE','FACT_CONTRADICTION','UNSUPPORTED_CONFIRMED_ASSERTION','UNMARKED_INTERPRETATION'))]
    return dict(input_actions=len(rows),valid_responses=len(valid),request_attempts=sum(len(r['receipt']['attempts']) for r in receipts),
        json_or_schema_failure_attempts=len(errors)-len(evidence_errors),evidence_or_fact_inconsistency_attempts=len(evidence_errors),validation_error_counts=dict(Counter(errors)),
        missing_feature_actions=sum(r['receipt']['status']=='MISSING' for r in receipts),status_counts=dict(Counter(r['receipt']['status'] for r in receipts)),scoring_distributions=distributions,within_groups=groups,
        constant_scoring_fields=[k for k,d in distributions.items() if len(d)==1],distinct_fused_vectors=len({tuple(v) for v in fused}),
        same_AST_groups_with_different_LLM_scores=sum(len(v)>1 for v in same_ast.values()),correlations_and_exact_AST_duplicates=correlations,
        interpretation='format/grounding checks only; additional vector discrimination is not defect-trigger evidence')


def collect(root,*,test_double=False,provider=None,defer_prior=False,workers=1):
    root=Path(root);manifest=json.loads((root/'llm_input_manifest.json').read_text())['actions']
    config=config_from_env()
    if provider is not None and not test_double and provider.kind!=REAL:
        raise ValueError('REAL_COLLECTION_REQUIRES_REAL_PROVIDER')
    if provider is None and not test_double and not config['ready']:
        blocked(root,manifest);return
    folder=root/'test_double' if test_double else root/'real_llm';folder.mkdir(exist_ok=True)
    items=manifest
    if test_double:provider=FixedTestProvider();items=selected(manifest)
    elif provider is None:
        import os
        provider=ChatProvider(config,os.environ['LLM_API_KEY']);items=manifest
    cache=FeatureCache(folder/'cache',provider);receipts=[]
    def obtain(a):
        local=FeatureCache(folder/'cache',provider)
        payload=json.loads(Path(a['input_reference']).read_text());r=local.obtain(payload)
        return dict(action_id=a['action_id'],receipt=r,cache_reference=str((local.root/(r['cache_key']+'.json')).resolve())),local.requests,local.hits
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for row,requests,hits in executor.map(obtain,items):
            receipts.append(row);cache.requests+=requests;cache.hits+=hits
    ast_rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())};analysis=quality(items,receipts,ast_rows);analysis.update(primary_requests_this_invocation=cache.requests,cache_hits_this_invocation=cache.hits,actual_http_requests=cache.requests if provider.kind==REAL else 0)
    write(folder/'feature_analysis.json',dict(evidence_kind=provider.kind,**analysis))
    primary_calls=cache.requests;repeats=[]
    for a in selected(items):
        payload=json.loads(Path(a['input_reference']).read_text());primary=next(r['receipt'] for r in receipts if r['action_id']==a['action_id'])
        for n in (1,2):
            r=cache.obtain(payload,repeat_id=n);repeats.append(dict(action_id=a['action_id'],repeat_id=n,status=r['status'],same_scores=primary['status']==r['status']=='VALID' and all(primary['output'][k]==r['output'][k] for k in SCORES),cache_key=r['cache_key']))
    write(folder/'stability_analysis.json',dict(evidence_kind=provider.kind,selection_rule='first3 per family, two repeats in addition to primary',repetitions=repeats,repeat_requests_this_invocation=cache.requests-primary_calls,formal_response_rule='first valid primary, repeats never replace it'))
    fused=[]
    for r in receipts:
        if r['receipt']['status']!='VALID':continue
        a=ast_rows[r['action_id']];fused.append(dict(action_id=r['action_id'],seed_id=a['seed_id'],p0_id=a['p0_id'],semantic_context_signature=a['semantic_context_signature'],schema_version=fused_schema()['schema_version'],
            evidence_kind=provider.kind,facts=a['facts'],vector=fuse(a['vector'],r['receipt']['output']),prior_priority=r['receipt']['output']['prior_priority'],input_sha256=r['receipt']['input_sha256'],
            cache_reference=r['cache_reference'],cache_receipt_sha256=r['receipt']['receipt_sha256']))
    (folder/'fused_vectors.jsonl').write_bytes(b''.join(canonical(r)+b'\n' for r in fused));write(folder/'response_index.json',dict(evidence_kind=provider.kind,actions=receipts))
    if fused and not defer_prior:write(folder/'prior_model.json',fit_prior(fused,fused_schema()['dimension'],evidence_kind=provider.kind))
    if not test_double:
        write(root/'llm_feature_analysis.json',dict(evidence_kind=REAL,**analysis));write(root/'llm_stability_analysis.json',json.loads((folder/'stability_analysis.json').read_text()))
        write(root/'semantic_review_plan.json',dict(status='PENDING_HUMAN_REVIEW',candidate_ids=[a['action_id'] for a in selected(items)],instructions='Review rubric judgments and free-text against actual input; valid JSON/IDs is not full semantic correctness. Freeze requires signed review attestations for this fixed sample.'))


def blocked(root,manifest):
    write(root/'llm_feature_analysis.json',dict(status='NOT_EXECUTED_NO_REAL_LLM_CONFIGURATION',evidence_kind=REAL,input_actions=len(manifest),actual_requests=0,valid_responses=0,json_or_schema_failure_attempts=0,evidence_or_fact_inconsistency_attempts=0,statistics_scope='no response attempts, semantic quality not measured',scoring_distributions=None,distinct_fused_vectors=None,correlation_analysis=None,missing_feature_actions=len(manifest),designed_dimension=fused_schema()['dimension'],actual_fused_vectors=0))
    write(root/'llm_stability_analysis.json',dict(status='NOT_EXECUTED_NO_REAL_LLM_CONFIGURATION',actual_repeat_requests=0,preselected_action_ids=[a['action_id'] for a in selected(manifest)]))
    (root/'fused_feature_vectors.jsonl').write_text('');(root/'prior_contribution_curves.jsonl').write_text('')
    write(root/'prior_model.json',dict(status='NOT_FITTED_NO_REAL_LLM_OUTPUT',theta_prior=None,sample_count=0,dimension=fused_schema()['dimension']))
    for name in ('feature_only','feature_and_prior'):
        folder=root/name;folder.mkdir(exist_ok=True);write(folder/'summary.json',dict(status='NOT_EXECUTED_NO_REAL_LLM_CONFIGURATION',evidence_kind='ONLINE_REAL',attempted_actions=0,reward_eligible_actions=0,cumulative=None,model_update_count=0,group=name))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--phase',choices=('prepare','collect','test-double'),required=True);a=p.parse_args()
    if a.phase=='prepare':prepare(a.root)
    else:collect(a.root,test_double=a.phase=='test-double')
