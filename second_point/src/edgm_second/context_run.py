"""Bounded worker extraction, reproducible fixed-schema quality analysis."""
import json
from pathlib import Path
import sys
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from .context_features import FeatureEncoder,extract
from .seed_enrichment import Context
from .unified_contract import CandidateAction
from .environment import run_process
from .source_edit import digest

ROOT=Path(__file__).resolve().parents[2]
POOL=ROOT/'evidence/stage2h/combined_candidate_pool.json'

def write(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def worker(seed,root):
    runtime=json.loads((ROOT/'evidence/stage3/environment.json').read_text())['runtime']['path']
    rows=[a for a in json.loads(POOL.read_text())['valid_candidates'] if a['seed_id']==seed]
    source=Context(rows[0]['s_file'],runtime);results=[]
    for row in rows:
        try:results.append(extract(CandidateAction.from_record(row),runtime,source))
        except Exception as exc:results.append(dict(action_id=row['candidate_id'],error=f'{type(exc).__name__}: {exc}'))
    write(Path(root)/'feature_workers'/f'{seed}.json',results)


def analyze(rows):
    encoder=FeatureEncoder();vectors=[r['vector'] for r in rows];groups=defaultdict(list)
    for r in rows:groups[tuple(r['vector'])].append(r['action_id'])
    keep=[i for i,d in enumerate(encoder.dimensions) if d['field'] not in ('mr_id','family')]
    fields={}
    for field in dict.fromkeys(d['field'] for d in encoder.dimensions):
        values=[r['facts'].get(field) for r in rows]
        fields[field]=dict(distribution=dict(Counter(json.dumps(v) for v in values)),missing_count=values.count(None),unknown_count=values.count('UNKNOWN'))
    signatures_by_vector=defaultdict(set)
    for row in rows:signatures_by_vector[tuple(row['vector'])].add(row['semantic_context_signature'])
    grouped={}
    for key in ('mr_id','family','semantic_context_signature'):
        by=defaultdict(list)
        for r in rows:by[r['facts'][key] if key in r['facts'] else r[key]].append(r['vector'])
        grouped[key]={k:dict(actions=len(v),unique_vectors=len({tuple(x) for x in v}),unique_without_labels=len({tuple(x[i] for i in keep) for x in v})) for k,v in by.items()}
    return dict(encoded_actions=len(rows),dimension=len(encoder.dimensions),fields=fields,
        identical_vector_group_count=sum(len(ids)>1 for ids in groups.values()),duplicate_action_excess=len(rows)-len(groups),
        multi_signature_identical_vector_groups=sum(len(s)>1 for s in signatures_by_vector.values()),
        raw_redundant_distributions={k:dict(Counter(json.dumps(r['raw_facts'].get(k)) for r in rows)) for k in ('cross_function_value','in_return','cross_function_type','cross_statement')},
        clipped_count_by_numeric_feature={k:sum(r['facts'][k]>cap for r in rows if r['facts'][k] is not None) for k,cap in encoder.schema()['numeric_caps'].items()},
        constant_dimensions=[d['name'] for i,d in enumerate(encoder.dimensions) if len({v[i] for v in vectors})==1],
        unique_vectors=len(groups),identical_vector_groups=[dict(action_ids=ids,count=len(ids)) for ids in groups.values() if len(ids)>1],
        unique_vectors_without_mr_family=len({tuple(v[i] for i in keep) for v in vectors}),groups=grouped,
        duplicate_nonconstant_columns=[[a['name'],b['name']] for i,a in enumerate(encoder.dimensions) for j,b in enumerate(encoder.dimensions) if i<j and len({v[i] for v in vectors})>1 and all(v[i]==v[j] for v in vectors)],
        note='Reserved UNKNOWN and missing indicators remain even when constant; categorical complements and current-pool correlations do not establish semantic equivalence.')


def batch(root):
    root=Path(root);(root/'feature_workers').mkdir(exist_ok=True)
    pool=json.loads(POOL.read_text())['valid_candidates'];seeds=list(dict.fromkeys(a['seed_id'] for a in pool))
    def call(seed):
        p=run_process([sys.executable,'-m','edgm_second.context_run','worker',seed,str(root)],900)
        if p['returncode']!=0:raise ValueError((seed,p))
    with ThreadPoolExecutor(max_workers=3) as executor:list(executor.map(call,seeds))
    byid={r['action_id']:r for seed in seeds for r in json.loads((root/'feature_workers'/f'{seed}.json').read_text())}
    rows=[byid[a['candidate_id']] for a in pool];errors=[r for r in rows if 'error' in r]
    write(root/'feature_failures.json',errors)
    if errors:raise ValueError(f'FEATURE_EXTRACTION_FAILED: {len(errors)}')
    write(root/'feature_schema.json',FeatureEncoder().schema())
    (root/'feature_vectors.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    write(root/'feature_analysis.json',analyze(rows))
    write(root/'feature_predecision_boundary.json',dict(pool_sha256=digest(POOL.read_bytes()),vectors_sha256=digest((root/'feature_vectors.jsonl').read_bytes()),schema_sha256=digest((root/'feature_schema.json').read_bytes()),all_features_complete_before_online=True))
    print(json.dumps(dict(encoded=len(rows),dimension=len(rows[0]['vector']))))

def refine(root):
    """Static-only redundancy reduction before any actual baseline decision."""
    root=Path(root)
    if (root/'random_baseline/manifest.json').exists():raise ValueError('SCHEMA_FROZEN_AFTER_RUN_START')
    for name in ('feature_schema','feature_analysis'):
        p=root/(name+'.json');(root/('initial_'+name+'.json')).write_bytes(p.read_bytes())
    rows=[json.loads(line) for line in (root/'feature_vectors.jsonl').read_text().splitlines()]
    for row in rows:
        for key in ('cross_function_value','in_return'):
            if key in row['facts']:row['raw_facts'][key]=row['facts'].pop(key)
        row['vector']=FeatureEncoder().encode(row['facts'])
    write(root/'feature_schema.json',FeatureEncoder().schema());write(root/'feature_analysis.json',analyze(rows))
    (root/'feature_vectors.jsonl').write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
    print(json.dumps(dict(encoded=len(rows),dimension=len(rows[0]['vector']),refinement='two duplicate booleans and their masks removed before decisions')))

if __name__=='__main__':
    if sys.argv[1]=='worker':worker(sys.argv[2],sys.argv[3])
    elif sys.argv[1]=='refine':refine(sys.argv[2])
    else:batch(sys.argv[2])
