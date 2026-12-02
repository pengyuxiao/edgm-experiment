"""Independent deterministic CsmithEdge inputs, partitioned before P1 activity."""
import argparse
import json
import re
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from .context_run import ROOT,write
from .environment import inspect_environment,load_config,run_process
from .seeds import validate_seed
from .active_enrichment import enumerate_positions
from .seed_enrichment import K,T
from .source_edit import digest
from .reward_history import canonical
from .stage7b_registry import configuration

BASE=ROOT/'evidence/stage7b'
GENERATOR=ROOT.parent/'src/csmithedge/csmith/build/src/csmith'
KINDS=(T.INT,T.UINT,T.SHORT,T.USHORT,T.SCHAR,T.UCHAR)
FLAGS=['--concise','--no-packed-struct','--max-block-depth','3','--max-block-size','3',
       '--max-expr-complexity','5','--max-funcs','6','--max-array-len-per-dim','4','--max-struct-fields','5',
       '--no-int8','--no-uint8']


def normalized_hash(data):
    # Ignore comments and physical whitespace only; retain all C tokens, numeric
    # constants, identifier spellings and preprocessing text. Not semantic dedup.
    tokens=re.findall(rb'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_][A-Za-z_0-9]*|[0-9]+(?:[A-Za-z_0-9.]*)|\S',data,re.S)
    return digest(b'\0'.join(t for t in tokens if not t.startswith((b'/*',b'//'))))


def generate_one(job):
    root,index,seed=job;root=Path(root);out=root/'seeds'/f'seed_{index:04d}_{seed}';out.mkdir(exist_ok=True)
    if (out/'result.json').exists():
        row=json.loads((out/'result.json').read_text())
        if row.get('sha256') and digest((out/'S.c').read_bytes())!=row['sha256']:raise ValueError('EXISTING_SEED_CHANGED')
        return row
    command=[str(GENERATOR),'--seed',str(seed),*FLAGS];p=run_process(command,90)
    result=dict(index=index,seed_id=out.name,csmith_seed=seed,command=command,directory=str(out.resolve()),generation=p,
                source=str((out/'S.c').resolve()),status='GENERATION_FAILED')
    if p['status']=='ok':
        data=p['stdout'].encode();(out/'S.c').write_bytes(data);result['generation']=dict(p,stdout='stored byte-for-byte in S.c')
        result.update(sha256=digest(data),normalized_sha256=normalized_hash(data),bytes=len(data))
        env=json.loads((root/'environment.json').read_text());admission=validate_seed(out/'S.c',env);write(out/'validation.json',admission)
        result['status']='COMPILE_REJECTED'
        if admission['status']=='valid':
            result['status']='AST_PARSE_FAILED'
            try:
                ctx,positions,reasons=enumerate_positions(out/'S.c',env['runtime']['path'],allowed_kinds=KINDS)
                errors=[str(d) for d in ctx.tu.diagnostics if d.severity>=3]
                if errors:raise ValueError('AST_ERRORS: '+'; '.join(errors))
                structure=dict(nodes=len(ctx.nodes),functions=sum(n.kind==K.FUNCTION_DECL and n.is_definition() for n in ctx.nodes),
                    records=sum(n.kind in (K.STRUCT_DECL,K.UNION_DECL) and n.is_definition() for n in ctx.nodes),
                    expressions=dict(__import__('collections').Counter(n.kind.name for n in ctx.nodes if n.kind.is_expression())),
                    positions=positions,rejected_parameter_reasons=reasons)
                write(out/'structure.json',structure);result.update(status='VALID',positions=len(positions))
            except Exception as exc:result['ast_failure']=f'{type(exc).__name__}: {exc}'
    write(out/'result.json',result);return result


def setup(root=BASE,count=500,workers=4):
    root=Path(root);root.mkdir(exist_ok=True);(root/'seeds').mkdir(exist_ok=True)
    if (root/'seed_pool_partition.json').exists():raise FileExistsError('SEED_POOL_ALREADY_PARTITIONED')
    if not (root/'environment.json').exists():write(root/'environment.json',inspect_environment(load_config()))
    env=json.loads((root/'environment.json').read_text())
    if not env['ready'] or '18.1.3' not in env['libclang']['version']:raise ValueError('PINNED_ENVIRONMENT')
    write(root/'enabled_mr_registry.json',configuration(ROOT/'evidence/stage7a/mr_registry.json'))
    # A fixed bijective uint32 progression; no use of diagnostics or previous seeds.
    jobs=[(str(root),i,(20261202+i*2654435761)&0xffffffff) for i in range(1,count+1)]
    manifest=dict(version='stage7b-seed-generation-v1',generator=str(GENERATOR),generator_sha256=digest(GENERATOR.read_bytes()),
        master_seed=20261202,flags=FLAGS,workers=workers,timeout_seconds=90,planned=[dict(index=i,seed=s) for _,i,s in jobs],
        partition_rule='valid unique inputs in planned index order: first100 engineering, next100 preexperiment, next300 sealed reserve; no P1 before seal',
        no_history_seed_overwrite=True)
    mp=root/'seed_generation_manifest.json'
    if mp.exists() and json.loads(mp.read_text())!=manifest:raise ValueError('GENERATION_PLAN_CHANGED')
    write(mp,manifest)
    results=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(generate_one,jobs,chunksize=1):
            results.append(row)
            if len(results)%20==0:print(json.dumps(dict(generated=len(results),valid=sum(r['status']=='VALID' for r in results))),flush=True)
    unique=[];duplicates=[];seen=set()
    for r in results:
        if r['status']!='VALID':continue
        if r['normalized_sha256'] in seen:duplicates.append(r['seed_id']);continue
        seen.add(r['normalized_sha256']);unique.append(r)
    groups=dict(engineering=unique[:100],preexperiment=unique[100:200],formal_reserve=unique[200:500])
    partition=dict(schema_version='stage7b-partition-v1',created_ns=time.time_ns(),manifest_sha256=digest(mp.read_bytes()),
        groups={k:[dict(seed_id=r['seed_id'],source=r['source'],sha256=r['sha256'],normalized_sha256=r['normalized_sha256'],directory=r['directory']) for r in v] for k,v in groups.items()},
        p1_compilation_started=False,preexperiment_and_reserve_use='S dual validation and AST only; no enrichment, P1, LLM or learning')
    write(root/'seed_pool_partition.json',partition)
    summary=dict(attempted=len(results),status_counts=dict(__import__('collections').Counter(r['status'] for r in results)),
        valid_unique=len(unique),duplicates=duplicates,partition_counts={k:len(v) for k,v in groups.items()},results=results)
    write(root/'seed_validation_summary.json',summary);print(json.dumps({k:v for k,v in summary.items() if k!='results'}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--count',type=int,default=500);p.add_argument('--workers',type=int,default=4);a=p.parse_args();setup(count=a.count,workers=a.workers)
