"""Read-only corpus/pool audit; never compiles P1 or changes its Oracle."""
from collections import Counter
import json
from pathlib import Path
from .stage7b_seeds import BASE,normalized_hash
from .stage7b_pool import read
from .stage7b_integration import inputs
from .stage7b_transform import verify,render
from .active_enrichment import verify_enrichment as verify_legacy,apply_edits
from .reward_history import canonical
from .source_edit import digest
from .context_run import write


def audit(root=BASE):
    root=Path(root);actions,schema,features,hashes,registry=inputs(root);pool=read(root/'candidate_pool.json')
    partition=read(root/'seed_pool_partition.json');allseeds=[s for group in partition['groups'].values() for s in group]
    for s in allseeds:
        data=Path(s['source']).read_bytes()
        if digest(data)!=s['sha256'] or normalized_hash(data)!=s['normalized_sha256']:raise ValueError('NEW_ORIGINAL_SEED_CHANGED')
    checked=0;by_schema=Counter();env=read(root/'environment.json')
    for action,row in zip(actions,pool['valid_candidates']):
        p0=Path(action.p0_file).read_bytes();e=read(action.provenance_reference);source=Path(e['s_file']).read_bytes();admission=read(action.admission_reference)
        if digest(p0)!=action.p0_sha256 or admission['sha256']!=action.p0_sha256 or admission['status']!='valid' or admission['source_unchanged'] is not True:raise ValueError('P0_ADMISSION_BINDING')
        if set(admission['checks'])!={'gcc','clang'}:raise ValueError('DUAL_ADMISSION_REQUIRED')
        for c,p in admission['checks'].items():
            cmd=p['command'];expected=[env['compilers'][c]['path'],'-std=c11','-fsyntax-only','-w','-I',env['runtime']['path'],str(Path(action.p0_file).resolve())]
            if p['status']!='ok' or p['returncode']!=0 or cmd!=expected:raise ValueError('P0_COMPILER_PROCESS')
        registry.bind_provenance(action,e);oracle=Path(row['oracle_reference']);w=read(oracle);p1=Path(w['p1_file']).read_bytes()
        if digest(oracle.read_bytes())!=row['oracle_sha256'] or w['p0_sha256']!=digest(p0) or w['p1_sha256']!=digest(p1) or w['s_sha256']!=digest(source):raise ValueError('CONSTRUCTION_WITNESS_BINDING')
        if w.get('schema_version')=='stage7b-constraint-witness-v1':
            verify(e,source,p0,w['runtime']);new,_=render(e,'p1');a,b=e['capsule_range']
            if p1!=p0[:a]+new+p0[b:] or digest(canonical(w['proof']))!=w['proof_sha256']:raise ValueError('CONSTRUCTION_GRAMMAR_REPLAY')
        else:
            verify_legacy(e,source,p0)
            if not registry.replay(w):raise ValueError('LEGACY_WITNESS_REPLAY')
        # All cases had an actual AST parse/replay at construction. This final
        # pass rechecks bytes, admissions and closed source grammar; it does not
        # mislabel saved AST hashes as a second fresh 10k libclang traversal.
        by_schema[w.get('schema_version',w.get('schema'))]+=1;checked+=1
        if checked%500==0:print(json.dumps(dict(checked_actions=checked)),flush=True)
    reserve={s['seed_id'] for k,v in partition['groups'].items() if k!='engineering' for s in v}
    if reserve&{a.seed_id for a in actions}:raise ValueError('SEALED_SEED_USED')
    out=dict(passed=True,checked_original_S=len(allseeds),checked_actions=checked,construction_witness_schemas=dict(by_schema),
        final_audit='current hashes/admissions and exact source grammar; fresh AST replays occurred during construction and selected online validation',
        fresh_AST_claim_for_this_pass=False,full_pool_P1_compilation=False,all_features_reencoded=True,
        sealed_seed_actions=0,enabled_MRs=len(registry.ids),represented_MRs=len({a.mr_id for a in actions}),dimension=schema['dimension'],**hashes)
    write(root/'candidate_pool_integrity.json',out);print(json.dumps(out),flush=True);return out

if __name__=='__main__':audit()
