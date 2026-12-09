"""Frozen, bounded checks over legal corpus and existing C11 fixtures."""
import csv
import json
import runpy
import shlex
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_parser import VERSIONS, parse
from edgm_second.environment import PROJECT, probe_libclang, run_process
from edgm_second.source_edit import digest
from reassess_experiment_design import RUNTIME, profile, toolchain

E = PROJECT / 'evidence'
BASE = E / 'experiment_design_reassessment'
OUT = E / 'experiment_factor_comparison'
KEYS = ('MR04','MR07','MR31','MR37')
KNOWN_VERSIONS = {'gcc15':'15.1.0','clang22':'22.1.0'}


def load(path):
    return json.loads(path.read_bytes())


def save(name, value):
    path = OUT / name
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')
    return digest(path.read_bytes())


def verify(path, expected):
    data=Path(path).read_bytes()
    if digest(data)!=expected:
        raise ValueError(f'Identity mismatch: {path}')
    return data


def freeze():
    env=toolchain()
    prior=load(BASE/'corpus.json')
    files=[]
    plan_path=E/'stage9c/frozen_plan.json'
    witness=load(plan_path)
    for x in witness['cases']:
        if x['mr'] not in KEYS:
            continue
        for side in ('control','variant'):
            r=x[side]
            verify(r['path'],r['sha256'])
            oracle=x['expected_diagnostics'] if side=='variant' else {'targets':[],'category':None}
            files.append(dict(id=x['mr']+'-'+side, source=r['path'], sha256=r['sha256'],
                              role=side, oracle=oracle))
    original=next(r for r in prior['rows'] if r['arm']=='baseline' and r['accepted'])
    verify(original['path'],original['sha256'])
    files.append(dict(id='GENERATED-LEGAL',source=original['path'],sha256=original['sha256'],
                      role='control',oracle={'targets':[],'category':None}))
    evidence=load(E/'stage12_diagnostic_benchmark/frozen_benchmark.json')
    content={}
    for item in evidence['real']:
        if item['source'] not in {x['source'] for x in files} or not item['facts']:
            continue
        content[item['source']] = dict(clause=item['clause'], reference=item['evidence'],
                                       facts=item['facts'])
    frozen=dict(tools=env,libclang=probe_libclang(),
                runtime_path=str(RUNTIME), header_sha256=digest((RUNTIME/'csmith.h').read_bytes()),
                modes=['-fsyntax-only','-c'],opts=['-O0','-O3'], flags=['-std=c11','-w'],
                fixtures=files, archived_plan_sha256=digest(plan_path.read_bytes()),
                content_evidence=content,
                format_probe=dict(fixture='MR37-variant',mode='-fsyntax-only',
                                  gcc='json',clang='sarif'),
                old_version_policy='Exact coordinate transport only; no strict pass/fail or content truth label',
                corpus=dict(prior_sha256=digest((BASE/'corpus.json').read_bytes()),
                            binary=prior['identity']['generator'], binary_sha256=prior['identity']['sha256'],
                            seed_inputs=prior['seeds'], default_flags=[], previous_flags=prior['flags']))
    return save('frozen_plan.json',frozen)


def corpus(plan):
    prior=load(BASE/'corpus.json')
    verify(BASE/'corpus.json',plan['corpus']['prior_sha256'])
    generator=plan['corpus']['binary']
    verify(generator,plan['corpus']['binary_sha256'])
    historical={r['sha256'] for g in load(E/'stage7b/seed_pool_partition.json')['groups'].values() for r in g}
    directory=OUT/'default_corpus'
    directory.mkdir()
    def generate(seed):
        process=run_process([generator,'--seed',str(seed)],90)
        data=process.pop('stdout').encode()
        r=dict(seed=seed,generation=process)
        if process['returncode']!=0 or not data:
            return r
        path=directory/f'default-{seed}.c'
        with path.open('xb') as f:
            f.write(data)
        status, counts, ast_diagnostics=profile(path)
        validation={key:run_process([plan['tools'][key]['path'],'-std=c11','-w','-fsyntax-only','-I',RUNTIME,path],25)
                    for key in KNOWN_VERSIONS}
        return dict(r,source=str(path),sha256=digest(data),lines=len(data.splitlines()),
                    historical_overlap=digest(data) in historical,
                    accepted=status=='OK' and all(x['returncode']==0 for x in validation.values()),
                    counts=counts,ast_status=status,ast_diagnostics=ast_diagnostics,validation=validation)
    with ThreadPoolExecutor(max_workers=4) as pool:
        generated=list(pool.map(generate,plan['corpus']['seed_inputs']))
    rows={'default':generated}
    for arm in prior['flags']:
        rows[arm]=[x for x in prior['rows'] if x['arm']==arm]
        for r in rows[arm]:
            verify(r['path'],r['sha256'])
    summary={}
    for arm, group in rows.items():
        ok=[r for r in group if r.get('accepted')]
        counts=Counter()
        for r in ok:
            counts.update(r['counts'])
        summary[arm]=dict(planned=len(group),accepted=len(ok), lines=sum(r['lines'] for r in ok),
                           counts=counts, observed_in_seeds=Counter(k for r in ok for k in r['counts'] if r['counts'][k]),
                           max_block_depth=max((r['counts']['block_depth_max'] for r in ok),default=None))
    save('corpus_comparison.json',dict(generator_version=prior['identity']['version'],
        default_runs=generated, summary=summary, prior_evidence=str(BASE/'corpus.json')))


def configuration(plan):
    normalizer=runpy.run_path(str(PROJECT.parent/'scripts/83_compile_diff_opt_errors_norm.py'))
    default,rules=normalizer['load_diag_norm'](PROJECT.parent/'config/diag_norm.yaml')
    receipts=[]
    headers={}
    for label, compiler in plan['tools'].items():
        if compiler['status']!='ok':
            continue
        path=compiler['path']
        verify(path,compiler['sha256'])
        generated=next(x for x in plan['fixtures'] if x['id']=='GENERATED-LEGAL')
        dep=run_process([path,'-std=c11','-I',RUNTIME,'-M',generated['source']],25)
        names=shlex.split(dep['stdout'].replace('\\\n','').partition(':')[2]) if dep['returncode']==0 else []
        headers[label]=dict(process=dep, files={s:digest(Path(s).read_bytes()) for s in names if Path(s).is_file()})
    save('header_dependencies.json',headers)

    def execute(job):
        label, item, mode, opt=job
        path=plan['tools'][label]['path']
        family='gcc' if label.startswith('gcc') else 'clang'
        version=KNOWN_VERSIONS.get(label)
        source=verify(item['source'],item['sha256'])
        with TemporaryDirectory(prefix='edgm-configuration-') as tmp:
            obj=Path(tmp)/'result.o'
            args=[path,*plan['flags'],mode,opt,'-I',RUNTIME,item['source']]
            if mode=='-c':
                args.extend(['-o',obj])
            process=run_process(args,25)
            observed=parse(process,family,version or 'UNCALIBRATED',f'{label}/{item["id"]}',
                           {item['source']:source},rule_set='stage7a-c11-v1' if version else None)
            errors=[d for d in observed['diagnostics'] if d['severity'] in ('error','fatal error')]
            strict=compare(item['oracle'],observed) if version else None
            accepted=(process['status']=='ok' and process['returncode']==0 and not errors)
            return dict(tool=label,fixture=item['id'],mode=mode,opt=opt,source_sha256=item['sha256'],
                        process=process,accepted=accepted,errors=errors,
                        strict=strict,classification_scope='PINNED' if version else 'UNCALIBRATED',
                        object_sha256=digest(obj.read_bytes()) if obj.exists() else None)
    jobs=[(label,item,mode,opt) for label,tool in plan['tools'].items() if tool['status']=='ok'
          for item in plan['fixtures'] for mode in plan['modes'] for opt in plan['opts']]
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts=list(pool.map(execute,jobs))
    structured=[]
    mr37=next(x for x in plan['fixtures'] if x['id']=='MR37-variant')
    for label in headers:
        verify(mr37['source'],mr37['sha256'])
        family='gcc' if label.startswith('gcc') else 'clang'
        fmt='json' if family=='gcc' else 'sarif'
        raw=run_process([plan['tools'][label]['path'],*plan['flags'],'-fsyntax-only',
                         '-fdiagnostics-format='+fmt,mr37['source']],20)
        obj=normalizer['extract_first_json'](raw['stderr'])
        parser=normalizer['parse_gcc_json' if family=='gcc' else 'parse_clang_sarif']
        structured.append(dict(tool=label,format=fmt,process=raw,extracted=parser(obj,default,rules)))
    save('configurations.json',dict(text=receipts,structured=structured))
    return receipts


def content_review(plan, receipts):
    samples={x['id']:x for x in plan['fixtures']}
    blind=[]
    auxiliary=[]
    # One raw diagnostic per source/tool family+version+message. Full mode
    # repetition remains available in configurations.json.
    seen=set()
    for row in receipts:
        if row['fixture'].endswith('-control') or row['fixture']=='GENERATED-LEGAL':
            continue
        fixture=samples[row['fixture']]
        source=verify(fixture['source'],fixture['sha256'])
        for d in row['errors']:
            key=(row['tool'],row['fixture'],d['raw_message'],d['byte_offset'])
            if key in seen:
                continue
            seen.add(key)
            content=plan['content_evidence'].get(fixture['source'],{})
            source_path=Path(fixture['source'])
            bound=dict(path=str(source_path),source_sha256=fixture['sha256'],
               targets=fixture['oracle']['targets'],
               facts={k:dict(expected=v,proven=v is not None,reference=content['reference'],
                             exhaustive=k not in ('actual_type','formal_type'))
                      for k,v in content.get('facts',{}).items()})
            decision=review_bound(d,bound,source)
            ident=f'C{len(blind)+1:03}'
            blind.append(dict(id=ident,source=str(source_path.relative_to(PROJECT.parent)),
                              sha256=fixture['sha256'],source_text=source.decode(),
                              compiler=row['tool'],command=json.dumps(row['process']['command']),
                              diagnostic=row['process']['stderr'].strip(),
                              question='复核消息中明确陈述的约束、类型、参数位置或声明属性；与实际定位分开。',
                              standard_reference=content.get('clause',{'MR31-variant':'6.6p6;6.7.10p2'}.get(row['fixture'],'')),
                              label='',rationale='',reviewer='',notes=''))
            auxiliary.append(dict(id=ident,source=fixture['source'],tool=row['tool'],
                                  method_output=decision, byte_offset=d['byte_offset'],
                                  comparison_scope=row['classification_scope']))
    with (OUT/'content_blind_review.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,blind[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(blind)
    prior=load(E/'stage13_independent_evaluation/automatic_results.json')
    save('content_assessment.json',dict(rows=auxiliary, independent_reviews=0,
        selected_message_status=Counter(x['method_output']['status'] for x in auxiliary),
        stage13_unknown=Counter(x['content']['reason'] for x in prior['rows']),
        stage12_summary=load(E/'stage12_diagnostic_benchmark/summary.json'),
        accuracy=None, interpretation='Archived, already-seen fixture families crossed with local configurations; no independent content gold or production reward'))


def main():
    OUT.mkdir()
    plan_hash=freeze()
    plan=json.loads(verify(OUT/'frozen_plan.json',plan_hash))
    verify(RUNTIME/'csmith.h',plan['header_sha256'])
    corpus(plan)
    receipts=configuration(plan)
    content_review(plan,receipts)
    verify(OUT/'frozen_plan.json',plan_hash)
    save('verification.json',dict(frozen_plan_sha256=plan_hash, text_runs=len(receipts),
                                 independent_review_labels=0))


if __name__=='__main__':
    main()
