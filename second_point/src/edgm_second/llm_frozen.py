"""Common complete-case pool, reviewed semantics and immutable LLM/prior bundle."""
import json
from pathlib import Path
from .context_run import ROOT,POOL,write
from .llm_semantics import FIELDS,VERSION,PROMPT_VERSION,fused_schema,fuse,validate_output
from .llm_prior import fit_prior
from .llm_provider import REAL
from .llm_preparation import selected
from .source_edit import digest
from .reward_history import canonical,atomic


def checked_receipt(path,payload):
    r=json.loads(Path(path).read_text());body={k:v for k,v in r.items() if k!='receipt_sha256'}
    if r.get('receipt_sha256')!=digest(canonical(body)) or r['input_sha256']!=digest(canonical(payload)) or r['prompt_version']!=PROMPT_VERSION or r['output_schema_version']!=VERSION:raise ValueError('RECEIPT_OR_PROMPT_BINDING')
    if r['provider']['evidence_kind']!=REAL:raise ValueError('REAL_LLM_RECEIPTS_REQUIRED')
    if r['status']=='VALID':validate_output(json.dumps(r['output']),payload)
    return r


def validate_bundle(path):
    path=Path(path).resolve();b=json.loads(path.read_text())
    if b.get('status')!='FROZEN_REAL_LLM' or b.get('evidence_kind')!=REAL:raise ValueError('NO_REAL_FROZEN_BUNDLE')
    for ref,sha in b['artifacts'].items():
        if digest(Path(ref).read_bytes())!=sha:raise ValueError('FROZEN_LLM_BUNDLE_CHANGED:'+ref)
    return b


def freeze(root,review_path):
    root=Path(root).resolve();out=root/'frozen';bundle_path=out/'bundle.json'
    if bundle_path.exists():return validate_bundle(bundle_path)
    if any((root/k/'manifest.json').exists() for k in ('feature_only','feature_and_prior')):raise ValueError('FEATURES_ALREADY_IN_USE')
    manifest_path=root/'llm_input_manifest.json';manifest=json.loads(manifest_path.read_text());index_path=root/'real_llm/response_index.json';index=json.loads(index_path.read_text())
    if index['evidence_kind']!=REAL:raise ValueError('REAL_LLM_OUTPUT_REQUIRED')
    review=json.loads(Path(review_path).read_text());required=selected(manifest['actions']);sample_ids={a['action_id'] for a in required}
    if review.get('evidence_kind')!='REAL_LLM_SEMANTIC_REVIEW' or review.get('reviewed') is not True or not review.get('reviewer') or review.get('input_manifest_sha256')!=digest(manifest_path.read_bytes()) or review.get('response_index_sha256')!=digest(index_path.read_bytes()):raise ValueError('SEMANTIC_REVIEW_REQUIRED')
    samples=review.get('samples',[])
    if len(samples)!=len(sample_ids) or {s['action_id'] for s in samples}!=sample_ids or any(s.get('verdict')!='SUPPORTED_HEURISTIC' or not s.get('analysis') for s in samples):raise ValueError('FIXED_SEMANTIC_REVIEW_SAMPLE_INCOMPLETE')
    fields=review.get('included_fields')
    if not isinstance(fields,list):raise ValueError('EXPLICIT_FUSION_FIELDS_REQUIRED')
    schema=fused_schema(fields)
    if not fields:raise ValueError('NO_INDEPENDENT_LLM_FEATURES_APPROVED')
    quality=json.loads((root/'llm_feature_analysis.json').read_text())
    duplicate={c['llm_field'] for c in quality['correlations_and_exact_AST_duplicates'] if c['exactly_same']}
    constants=set(quality['constant_scoring_fields'])
    if any(k in duplicate or k in constants for k in fields):raise ValueError('REMOVE_CONSTANT_OR_EXACT_DUPLICATE_FEATURES_BEFORE_FREEZE')
    ast={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
    traces={a['action_id']:a for a in manifest['actions']};indexed={r['action_id']:r for r in index['actions']};rows=[];refs=[manifest_path,index_path,root/'prompt_template.txt',root/'llm_output_schema.json',root/'scoring_rubric.json',root/'llm_feature_analysis.json',root/'llm_stability_analysis.json']
    for aid,t in traces.items():
        if aid not in indexed:continue
        payload=json.loads(Path(t['input_reference']).read_text());ref=Path(indexed[aid]['cache_reference']);r=checked_receipt(ref,payload);refs.extend((ref,Path(t['input_reference'])))
        if aid in sample_ids and r['status']!='VALID':raise ValueError('REVIEWED_SAMPLE_UNAVAILABLE')
        if r['status']!='VALID':continue
        if any(s['action_id']==aid and s.get('cache_receipt_sha256')!=r['receipt_sha256'] for s in samples):raise ValueError('REVIEW_CACHE_MISMATCH')
        a=ast[aid];rows.append(dict(action_id=aid,seed_id=a['seed_id'],p0_id=a['p0_id'],semantic_context_signature=a['semantic_context_signature'],schema_version=schema['schema_version'],evidence_kind=REAL,facts=a['facts'],
            vector=fuse(a['vector'],r['output'],fields),prior_priority=r['output']['prior_priority'],input_sha256=t['input_sha256'],cache_reference=str(ref),cache_receipt_sha256=r['receipt_sha256']))
    if len(rows)<100:raise ValueError('INSUFFICIENT_COMMON_COMPLETE_CASE_POOL')
    out.mkdir();write(out/'semantic_review.json',review);refs.append(out/'semantic_review.json')
    records=json.loads(POOL.read_text())['valid_candidates'];byid={r['action_id']:r for r in rows};ordered=[byid[a['candidate_id']] for a in records if a['candidate_id'] in byid]
    write(out/'candidate_pool.json',dict(valid_candidates=[a for a in records if a['candidate_id'] in byid],rule='same complete-case precompile pool for C and D'))
    write(out/'feature_schema.json',schema);atomic(out/'feature_vectors.jsonl',b''.join(canonical(r)+b'\n' for r in ordered))
    write(out/'prior_model.json',fit_prior(ordered,schema['dimension'],evidence_kind=REAL))
    write(out/'feature_predecision_boundary.json',dict(pool_sha256=digest((out/'candidate_pool.json').read_bytes()),schema_sha256=digest((out/'feature_schema.json').read_bytes()),vectors_sha256=digest((out/'feature_vectors.jsonl').read_bytes())))
    refs += list((root/'real_llm/cache').glob('*.json'))+list(out.glob('*.json'))+[out/'feature_vectors.jsonl']
    bundle=dict(status='FROZEN_REAL_LLM',evidence_kind=REAL,prompt_version=PROMPT_VERSION,output_schema_version=VERSION,common_candidate_count=len(ordered),probe_action_ids=[r['action_id'] for r in ordered[:5]],feature_dimension=schema['dimension'],
        artifacts={str(p.resolve()):digest(p.read_bytes()) for p in sorted(set(refs))},pool_reference=str(out/'candidate_pool.json'),features_reference=str(out),prior_reference=str(out/'prior_model.json'))
    write(bundle_path,bundle)
    (root/'fused_feature_schema.json').write_bytes((out/'feature_schema.json').read_bytes());(root/'fused_feature_vectors.jsonl').write_bytes((out/'feature_vectors.jsonl').read_bytes());(root/'prior_model.json').write_bytes((out/'prior_model.json').read_bytes())
    return bundle
