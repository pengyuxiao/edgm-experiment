"""Freeze, admit, and observe a bounded MR05 engineering sample."""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import time

from edgm_second import diagnostic_comparison, diagnostic_parser
from edgm_second.active_enrichment import apply_edits
from edgm_second.c11_type_queries import structural_equality
from edgm_second.environment import PROJECT, inspect_environment, load_config, run_process
from edgm_second.mr05_edit_validation import QualifiedSource, map_offset, replay, require
from edgm_second.native_array_analysis import ArrayQueries
from edgm_second.source_edit import digest

BASE = PROJECT / 'evidence/stage9a5'
PARTITION = PROJECT / 'evidence/stage7b/seed_pool_partition.json'
FLAGS = ['-std=c11', '-fsyntax-only', '-w']
LIMIT = 24


def load(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + '\n'
    if path.exists():
        require(path.read_text() == data, 'EXISTING_EVIDENCE_DIFFERS')
    else:
        temporary = path.with_suffix('.tmp')
        temporary.write_text(data)
        temporary.replace(path)


def environment():
    env = inspect_environment(load_config())
    require(env['ready'] and '18.1.3' in env['libclang']['version'] and
            {k:x['expected_version'] for k,x in env['compilers'].items()} ==
            {'gcc':'15.1.0','clang':'22.1.0'}, 'PINNED_TOOLCHAIN_REQUIRED')
    return env


def environment_identity(env):
    binaries = [x['path'] for x in env['compilers'].values()]
    binaries += env['libclang']['loaded_library_paths']
    files = [*binaries, env['libclang']['binding_path'], env['runtime']['header']]
    return {p:digest(Path(p).read_bytes()) for p in files}


def scan(task):
    seed,runtime = task
    q = QualifiedSource(seed['source'],runtime)
    require(q.graph['sha256']==seed['sha256'], 'ORIGINAL_SOURCE_CHANGED')
    candidates, refused, observed = [], [], set()
    declaration_count = 0
    for i,d in q.graph['declarations'].items():
        if d['identity']['kind']!='VAR_DECL' or not d['type']['rank']:
            continue
        declaration_count += 1
        direct=q.static.queries.direct_uses(i)['relations'].get('SUBSCRIPT_BASE', [])
        observed.update(entry['edge']['source'] for entry in direct)
        for axis in range(max(1,d['type']['rank']-1)):
            key=dict(seed=seed['seed_id'], source=seed['source'], sha256=seed['sha256'],
                     offset=d['identity']['declaration_offset'], axis=axis)
            name=digest(json.dumps(key,sort_keys=True).encode())[:20]
            try:
                w,_=q.witness(i,axis,BASE/'actions'/name/'P1.c')
            except ValueError as exc:
                refused.append(dict(offset=key['offset'],axis=axis,reason=str(exc)))
                continue
            proof=w['proof']
            signature=[d['type']['rank'],axis,d['type']['levels'][-1]['kind'],
                       d['type']['levels'][-1]['const'],
                       min(3,len(w['targets'])),
                       sorted({p[-1]['context'] or '' for p in proof['paths']})]
            candidates.append(dict(key,id=name,p1_sha256=w['p1_sha256'],
                 declaration_range=q.graph['sites'][i]['range'],
                 signature=signature, targets=len(w['targets'])))
    return dict(seed=seed['seed_id'], declarations=declaration_count, subscript_levels=len(observed),
                qualified=candidates, refused=refused)


def historical():
    legacy=load(PROJECT/'evidence/stage9ar/action_checks.json')
    v1=PROJECT/'evidence/stage8b/full_pool_observation_index.jsonl'
    hashes={json.loads(line)['p1_sha256'] for line in v1.read_text().splitlines() if line}
    require(len(legacy)==271 and len(hashes)==10325, 'HISTORY_INDEX_INCOMPLETE')
    hashes.update(x['p1_sha256'] for x in legacy)
    old_declarations={(x['seed'],tuple(x['declaration'])) for x in legacy if x['mode']=='A'}
    return hashes,old_declarations


def plan():
    env=environment()
    require(not (BASE/'selection.json').exists(), 'PLAN_ALREADY_FROZEN')
    partition=load(PARTITION)['groups']['engineering']
    require(len(partition)==len({x['seed_id'] for x in partition})==100,'ENGINEERING_SCOPE')
    with ProcessPoolExecutor(max_workers=5) as pool:
        inventory=list(pool.map(scan,((s,env['runtime']['path']) for s in partition)))
    hashes, old_declarations=historical()
    pools=defaultdict(deque)
    historical_count=0
    for row in inventory:
        for a in row['qualified']:
            if (a['p1_sha256'] in hashes or
                (a['seed'],tuple(a['declaration_range'])) in old_declarations
                and a['axis']==a['signature'][0]-2):
                historical_count += 1
                continue
            pools[json.dumps(a['signature'])].append(a)
    selected, seen_seeds, seen_decl, seen_p1=[],set(),set(),set()
    while pools and len(selected)<LIMIT:
        for signature in sorted(pools):
            group=pools[signature]
            choice=min(group,key=lambda a:(a['seed'] in seen_seeds,a['seed'],a['offset']))
            group.remove(choice)
            if not group:
                del pools[signature]
            identity=(choice['seed'], choice['offset'])
            if identity in seen_decl or choice['p1_sha256'] in seen_p1:
                continue
            selected.append(choice)
            seen_seeds.add(choice['seed'])
            seen_decl.add(identity)
            seen_p1.add(choice['p1_sha256'])
            if len(selected)==LIMIT:
                break
    save(BASE/'inventory.json',inventory)
    save(BASE/'environment.json',env)
    save(BASE/'selection.json',dict(actions=selected, limit=LIMIT, flags=FLAGS,
         historical_exclusions=historical_count, partition_sha256=digest(PARTITION.read_bytes()),
         tools=environment_identity(env),
         rule='per structural signature round robin; prefer new seeds and unique declarations; reject historical byte identity or same legacy A declaration and axis'))
    print(f'Frozen {len(selected)} engineering actions',flush=True)


def compile_source(path,env):
    return {name:run_process([tool['path'],*FLAGS,'-I',env['runtime']['path'],str(path)],20)
            for name,tool in env['compilers'].items()}


def accepted(procs):
    return all(r['status']=='ok' and r['returncode']==0 for r in procs.values())


def prepare(action,env):
    dest=BASE/'actions'/action['id']
    require(not dest.exists(),'ACTION_ALREADY_PREPARED')
    q=QualifiedSource(action['source'],env['runtime']['path'])
    require(q.graph['sha256']==action['sha256'],'SOURCE_CHANGED')
    nodes=[i for i,d in q.graph['declarations'].items()
           if d['identity']['kind']=='VAR_DECL' and d['identity']['declaration_offset']==action['offset']]
    require(len(nodes)==1,'DECLARATION_IDENTITY_CHANGED')
    p1=dest/'P1.c'
    witness,data=q.witness(nodes[0],action['axis'],p1)
    require(witness['p1_sha256']==action['p1_sha256'],'P1_CHANGED_FROM_PLAN')
    save(dest/'Oracle.json',witness)
    p0=dest/'P0.c'
    p0.write_bytes(q.data)
    p1.write_bytes(data)
    p0_receipts=compile_source(p0,env)
    results={}
    for name, info in witness['controls'].items():
        source,mapping=apply_edits(q.data,[info['edit']])
        require(digest(source)==info['sha256'] and mapping==info['mapping'],'CONTROL_IDENTITY')
        path=dest/(name+'.c')
        path.write_bytes(source)
        observations=compile_source(path,env)
        graph=ArrayQueries(path,env['runtime']['path']).graph
        offset=map_offset(mapping,action['offset'])
        matches=[d for d in graph['declarations'].values()
                 if d['identity']['kind']=='VAR_DECL' and d['identity']['declaration_offset']==offset]
        actual=matches[0]['type'] if len(matches)==1 else None
        expected=dict(witness['proof']['before'],translation_unit=None)
        if name=='larger_outer_bound':
            levels=expected['levels']
            expected=dict(expected,levels=[dict(levels[0],bound=levels[0]['bound']+1),*levels[1:]])
        equal=structural_equality(expected,actual)._asdict()
        results[name]=dict(receipts=observations, observed_type=actual, comparison=equal)
    admitted=accepted(p0_receipts) and all(accepted(x['receipts']) and
              x['comparison']['status']=='EQUAL' for x in results.values())
    save(dest/'admission.json',dict(admitted=admitted,p0=p0_receipts,controls=results))
    require(replay(action['source'],env['runtime']['path'],load(dest/'Oracle.json'),p1,data),
            'WITNESS_REPLAY_FAILED')
    barrier=dict(oracle_sha256=digest((dest/'Oracle.json').read_bytes()),
                 admission_sha256=digest((dest/'admission.json').read_bytes()),
                 p0_sha256=digest(q.data), p1_sha256=digest(data),
                 persisted_ns=time.time_ns(),flags=FLAGS, admitted=admitted)
    save(dest/'barrier.json',barrier)
    return dict(id=action['id'], admitted=admitted, barrier_sha256=digest((dest/'barrier.json').read_bytes()))


def observe(action, env, ready):
    dest=BASE/'actions'/action['id']
    require(not (dest/'receipts.json').exists(),'P1_ALREADY_OBSERVED')
    barrier=load(dest/'barrier.json')
    witness=load(dest/'Oracle.json')
    p1=dest/'P1.c'
    data=p1.read_bytes()
    require(digest((dest/'barrier.json').read_bytes())==ready['barrier_sha256']
          and barrier['admitted'] and digest(data)==barrier['p1_sha256']==action['p1_sha256']
          and digest((dest/'P0.c').read_bytes())==barrier['p0_sha256']
          and digest((dest/'Oracle.json').read_bytes())==barrier['oracle_sha256']
          and digest((dest/'admission.json').read_bytes())==barrier['admission_sha256']
          and all(digest((dest/(name+'.c')).read_bytes())==x['sha256'] for name,x in witness['controls'].items())
          and replay(action['source'],env['runtime']['path'],witness,p1,data),'PRECOMPILE_CHAIN_CHANGED')
    processes=compile_source(p1,env)
    views={c:diagnostic_parser.parse(r,c,env['compilers'][c]['expected_version'],'receipts.json',
                 sources={str(p1):data},rule_set='stage7a-c11-v1') for c,r in processes.items()}
    comparisons={c:diagnostic_comparison.compare(witness,o) for c,o in views.items()}
    anomaly=any(o['status']!='NORMAL' for o in comparisons.values())
    stable_repeats=[compile_source(p1,env) for _ in range(2)] if anomaly else []
    stable=anomaly and all(all(all(p[c][field]==processes[c][field]
                     for field in ('status','returncode','stderr')) for c in processes) for p in stable_repeats)
    result=dict(id=action['id'], seed=action['seed'], root_count=1, target_count=len(witness['targets']),
                statuses={c:x['status'] for c,x in comparisons.items()},
                reasons={c:x['anomaly_types'] for c,x in comparisons.items()},
                exit_codes={c:x['returncode'] for c,x in processes.items()}, anomaly=anomaly, stable=stable)
    save(dest/'receipts.json',dict(result=result, processes=processes, views=views, comparisons=comparisons,
                 repeats=stable_repeats, barrier_sha256=ready['barrier_sha256']))
    return result


def run(phase):
    env=environment()
    plan_data=load(BASE/'selection.json')
    require(plan_data['tools']==environment_identity(env) and plan_data['flags']==FLAGS and
            plan_data['partition_sha256']==digest(PARTITION.read_bytes()),'FROZEN_ENVIRONMENT_CHANGED')
    actions=plan_data['actions']
    require(0<len(actions)<=LIMIT,'ACTION_BUDGET')
    manifest=BASE/'precompile_manifest.json'
    if phase=='prepare':
        with ProcessPoolExecutor(max_workers=5) as pool:
            ready=list(pool.map(prepare,actions,(env for _ in actions)))
        save(manifest,dict(actions=ready,selection_sha256=digest((BASE/'selection.json').read_bytes())))
        return
    manifest_data=load(manifest)
    require(manifest_data['selection_sha256']==digest((BASE/'selection.json').read_bytes()) and
            [a['id'] for a in actions]==[a['id'] for a in manifest_data['actions']],'SELECTION_CHANGED')
    results=[observe(a,env,r) for a,r in zip(actions,manifest_data['actions'],strict=True) if r['admitted']]
    save(BASE/'summary.json',dict(selected=len(actions), observed=len(results),
        seed_count=len({x['seed'] for x in results}),target_count=sum(x['target_count'] for x in results),
        comparison={c:Counter(x['statuses'][c] for x in results) for c in env['compilers']},
        anomaly=sum(x['anomaly'] for x in results),stable=sum(x['stable'] for x in results),results=results))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('phase',choices=['plan','prepare','verify'])
    phase=parser.parse_args().phase
    plan() if phase=='plan' else run(phase)
