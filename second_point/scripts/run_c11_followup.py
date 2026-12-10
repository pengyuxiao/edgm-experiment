"""Frozen C11 regression matrix and bounded exact-message calibration."""
import csv
import json
import runpy
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_parser import parse
from edgm_second.environment import PROJECT, run_process, probe_libclang
from edgm_second.source_edit import digest
from reassess_experiment_design import RUNTIME, profile, toolchain

E=PROJECT/'evidence'
OUT=E/'c11_followup'
VERSIONS={'gcc13':'13.3.0','gcc15':'15.1.0','clang18':'18.1.3','clang22':'22.1.0'}
OLD={'gcc13','clang18'}
SEEDS=(16051301,16051302,16051303,16051304,16051305,16051306)


def read(p):
    return json.loads(p.read_bytes())


def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True)
        f.write('\n')


def checked(path,sha):
    data=Path(path).read_bytes()
    if digest(data)!=sha:
        raise ValueError(f'Hash mismatch: {path}')
    return data


def fixture(id_,source,role,oracle=None,origin='fixed_regression'):
    return dict(id=id_,source=str(source),sha256=digest(Path(source).read_bytes()),
                role=role,oracle=oracle or dict(category=None,targets=[]),origin=origin)


def freeze(tools):
    history=E/'stage9c'
    plan=read(history/'frozen_plan.json')
    gate=read(history/'pre_execution.json')
    checked(history/'frozen_plan.json',gate['plan_sha256'])
    fixtures=[]
    for x in plan['cases']:
        for role in ('control','variant'):
            row=x[role]
            checked(row['path'],row['sha256'])
            if gate['verified_sources'][row['path']]!=row['sha256']:
                raise ValueError('Historical fixture barrier differs')
            fixtures.append(fixture(x['mr']+'-'+role,row['path'],role,
                              x['expected_diagnostics'] if role=='variant' else None))
    native=E/'stage9a5'
    index=read(native/'precompile_manifest.json')
    item=index['actions'][0]
    directory=native/'actions'/item['id']
    b=json.loads(checked(directory/'barrier.json',item['barrier_sha256']))
    w=json.loads(checked(directory/'Oracle.json',b['oracle_sha256']))
    if not b['admitted'] or not item['admitted']:
        raise ValueError('Native witness not admitted')
    for role,name,key in [('control','P0.c','p0_sha256'),('variant','P1.c','p1_sha256')]:
        checked(directory/name,b[key])
        fixtures.append(fixture('NATIVE05-'+role,directory/name,role,w if role=='variant' else None,'native_frozen'))
    for bug,rule in [('clang-28814','6.7.9 initialization of atomic object'),
                     ('clang-39272','6.2.1p4 and 6.7.2.3 prototype-scope tag identity')]:
        row=fixture(bug,E/'stage8a/bugs/clang'/bug/'trigger.c','control',origin='public_snapshot')
        row['independent_expectation']=rule+'; expected acceptance'
        fixtures.append(row)
    # Exact old-version candidate mappings come solely from labelled modern
    # calibration archives, never from an expected label at evaluation time.
    template={}
    scope={f['id'].split('-')[0]:f['oracle']['category'] for f in fixtures if f['origin']=='fixed_regression' and f['role']=='variant'}
    for r in read(history/'observations.json'):
        if r['role']!='variant':
            continue
        for d in r['observed']['diagnostics']:
            if d['severity'] not in ('error','fatal error'):
                continue
            cat=d['diagnostic_category']
            if cat!=scope[r['mr']] or cat=='unknown':
                continue
            rules=template.setdefault(r['compiler'],{})
            old=rules.setdefault(d['raw_message'], cat)
            if old!=cat:
                raise ValueError('Ambiguous message mapping')
    benchmark=read(E/'stage12_diagnostic_benchmark/frozen_benchmark.json')
    content={x['source']:dict(facts=x['facts'],reference=x['evidence']) for x in benchmark['real'] if x['facts']}
    generator=read(E/'stage7b/seed_generation_manifest.json')
    return dict(fixtures=fixtures,tools=tools,libclang=probe_libclang(),flags=['-std=c11','-w'],
                modes=['-fsyntax-only','-c'], opts=['-O0','-O1','-O2','-O3'],
                runtime_sha256=digest((RUNTIME/'csmith.h').read_bytes()),templates=template,
                content=content,corpus=dict(generator=generator['generator'],
                generator_sha256=generator['generator_sha256'],flags=generator['flags'],seeds=SEEDS),
                protocol='Exact text/physical position, error/fatal only; old calibration uses fixed fixtures, native is disjoint source transfer.')


def generate(plan):
    c=plan['corpus']
    checked(c['generator'],c['generator_sha256'])
    known={x['sha256'] for g in read(E/'stage7b/seed_pool_partition.json')['groups'].values() for x in g}
    directory=OUT/'corpus'
    directory.mkdir()
    def run(seed):
        p=directory/f'seed-{seed}.c'
        generation=run_process([c['generator'],'--seed',str(seed),*c['flags']],65)
        source=generation.pop('stdout').encode()
        row=dict(seed=seed,generation=generation)
        if generation['returncode'] or not source:
            return dict(row,accepted=False)
        p.write_bytes(source)
        sha=digest(source)
        status,counts,diagnostics=profile(p)
        pair={k:run_process([plan['tools'][k]['path'],*plan['flags'],'-fsyntax-only','-I',RUNTIME,p],25)
              for k in ('gcc15','clang22')}
        return dict(row,fixture=fixture(f'Csmith-{seed}',p,'control',origin='new_legal_corpus'),
                    lines=len(source.splitlines()),bytes=len(source),counts=counts,
                    accepted=sha not in known and status=='OK' and all(x['returncode']==0 for x in pair.values()),
                    ast_status=status,ast_diagnostics=diagnostics,admission=pair)
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(run,SEEDS))
    accepted=[x for x in rows if x['accepted']]
    if len({x['fixture']['sha256'] for x in accepted})!=len(accepted):
        raise ValueError('Duplicate new corpus source')
    save('corpus.json',dict(rows=rows,accepted=len(accepted),
        structure=Counter(k for r in accepted for k in r['counts'] if r['counts'][k]),
        nodes={k:sum(r['counts'].get(k,0) for r in accepted) for k in sorted({k for r in accepted for k in r['counts']})}))
    return [x['fixture'] for x in accepted]


def classify(raw,label,source,item,rules):
    family='gcc' if label.startswith('gcc') else 'clang'
    o=parse(raw,family,VERSIONS[label],f'{label}/{item["id"]}',{item['source']:source},
            rule_set='stage7a-c11-v1' if label not in OLD else None)
    if label in OLD:
        for d in o['diagnostics']:
            if d['severity'] not in ('error','fatal error'):
                continue
            category=rules.get(d['raw_message'],'unknown')
            d['diagnostic_category']=category
            d['category_rule_version']='followup-exact-message/archive-v1'
            if d['file'] and d['coordinate_status']=='EXACT':
                d['parse_status']='LOCATED'
    return o


def execute(plan,fixtures):
    def run(job):
        label,item,mode,opt=job
        data=checked(item['source'],item['sha256'])
        family='gcc' if label.startswith('gcc') else 'clang'
        args=[plan['tools'][label]['path'],*plan['flags'],mode,opt,'-I',RUNTIME,item['source']]
        with TemporaryDirectory(prefix='edgm-c11-') as tmp:
            obj=Path(tmp)/'result.o'
            if mode=='-c':
                args+=['-o',obj]
            proc=run_process(args,30)
            artifact=digest(obj.read_bytes()) if obj.is_file() else None
        o=classify(proc,label,data,item,plan['templates'].get(family,{}))
        errors=[d for d in o['diagnostics'] if d['severity'] in ('error','fatal error')]
        strict=compare(item['oracle'],o)
        if any(d['diagnostic_category']=='unknown' for d in errors) and strict['status']=='NORMAL':
            raise ValueError('Unknown promoted into strict match')
        return dict(tool=label,id=item['id'],origin=item['origin'],role=item['role'],
                    mode=mode,opt=opt,process=proc,object_sha256=artifact,errors=errors,strict=strict)
    jobs=[(k,x,m,o) for k in VERSIONS for x in fixtures for m in plan['modes'] for o in plan['opts']]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(run,jobs))
    save('text_receipts.json',rows)
    return rows


def formats(plan,fixtures):
    historical=runpy.run_path(str(PROJECT.parent/'scripts/83_compile_diff_opt_errors_norm.py'))
    records=[]
    for tool in VERSIONS:
        gcc=tool.startswith('gcc')
        family='gcc' if gcc else 'clang'
        for fixture_ in fixtures:
            if fixture_['origin']!='fixed_regression' or fixture_['role']!='variant':
                continue
            flag='json' if gcc else 'sarif'
            proc=run_process([plan['tools'][tool]['path'],*plan['flags'],'-fsyntax-only','-O0',
                       '-fdiagnostics-format='+flag,fixture_['source']],20)
            obj=historical['extract_first_json'](proc['stderr'])
            parsed=historical['parse_gcc_json' if gcc else 'parse_clang_sarif'](obj,'unknown',[])
            messages=[]
            if gcc and isinstance(obj,list):
                messages=[x.get('message') for x in obj if x.get('kind') in ('error','fatal error')]
            elif not gcc and isinstance(obj,dict):
                messages=[x.get('message',{}).get('text') for run in obj.get('runs',[])
                          for x in run.get('results',[]) if x.get('level')=='error']
            records.append(dict(tool=tool,id=fixture_['id'],format=flag,process=proc,positions=parsed,
                           categories=[plan['templates'].get(family,{}).get(x,'unknown') for x in messages]))
    save('format_calibration.json',records)
    return records


def reviews(rows,fixtures,plan):
    index={x['id']:x for x in fixtures}
    table,automated,seen=[],[],set()
    for row in rows:
        item=index[row['id']]
        for d in row['errors']:
            key=(row['tool'],item['id'],d['byte_offset'],d['raw_message'])
            if key in seen:
                continue
            seen.add(key)
            content=plan['content'].get(item['source'],{})
            facts={k:dict(expected=v,reference=content['reference'],proven=v is not None,
                         exhaustive=k not in {'actual_type','formal_type'}) for k,v in content.get('facts',{}).items()}
            data=checked(item['source'],item['sha256'])
            result=review_bound(d,dict(path=item['source'],source_sha256=item['sha256'],
                targets=item['oracle']['targets'],facts=facts),data)
            id_=f'F{len(table)+1:03}'
            table.append(dict(id=id_,source_path=str(Path(item['source']).relative_to(PROJECT.parent)),
                source_sha256=item['sha256'],excerpt='\\n'.join(data.decode().splitlines()[max(0,(d['line'] or 1)-3):(d['line'] or 1)+2]),
                raw_diagnostic=row['process']['stderr'].rstrip().replace('\n','\\n'),
                compiler=f"{row['tool']} {VERSIONS[row['tool']]}",arguments=json.dumps(row['process']['command']),
                clause='; '.join(sorted({t.get('clause','') for t in item['oracle']['targets']})),
                question='复核诊断明示的类型、声明和约束陈述。',evidence='WG14 N1570；核对原始源码',
                label='',rationale='',reviewer='',disagreement='',notes=''))
            automated.append(dict(id=id_,tool=row['tool'],fixture=item['id'],content=result))
    with (OUT/'blind_review.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,table[0],lineterminator='\n')
        w.writeheader()
        w.writerows(table)
    save('content_results.json',dict(rows=automated,independent_reviews=0,
          statuses=Counter(x['content']['status'] for x in automated)))
    save('review_manifest.json',dict(review_ids=[x['id'] for x in table],
        blind_sheet=dict(sha256=digest((OUT/'blind_review.csv').read_bytes()))))


def main():
    OUT.mkdir()
    tools=toolchain()
    if any(t['status']!='ok' or VERSIONS[k] not in t['version']['stdout'].splitlines()[0] for k,t in tools.items()):
        raise ValueError('Expected four distinct versioned drivers')
    plan=freeze(tools)
    save('frozen_plan.json',plan)
    frozen=digest((OUT/'frozen_plan.json').read_bytes())
    generated=generate(plan)
    checked(RUNTIME/'csmith.h',plan['runtime_sha256'])
    for tool in tools.values():
        checked(tool['path'],tool['sha256'])
    fixtures=plan['fixtures']+generated
    save('matrix_inputs.json',dict(plan_sha256=frozen,fixtures=fixtures))
    rows=execute(plan,fixtures)
    formats(plan,fixtures)
    reviews(rows,fixtures,plan)
    checked(OUT/'frozen_plan.json',frozen)


def score_blind(path):
    scorer=runpy.run_path(str(PROJECT/'scripts/stage13_holdout.py'))['score_reviews']
    scorer.__globals__['OUT']=OUT
    recorded=read(OUT/'review_manifest.json')
    rows=read(OUT/'content_results.json')['rows']
    results=dict(rows=[dict(id=r['id'],proposed_content_label=r['content']['status']) for r in rows])
    return scorer(path,results,manifest=recorded)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='score':
        print(json.dumps(score_blind(sys.argv[2]),ensure_ascii=False,indent=2))
    elif len(sys.argv)==1:
        main()
    else:
        raise SystemExit('usage: run_c11_followup.py [score REVIEW.csv]')
