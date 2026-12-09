"""Small legal-corpus and archived-fixture preflight; no mutation/search."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import runpy
import shutil

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.c11_type_queries import qualifiers
from edgm_second.diagnostic_parser import parse, VERSIONS
from edgm_second.environment import PROJECT, probe_libclang, run_process
from edgm_second.source_edit import digest

E = PROJECT/'evidence'
OUT = E/'experiment_design_reassessment'
RUNTIME = PROJECT.parent/'src/csmithedge/csmith/runtime'
SEEDS = (7011301,7011302,7011303,7011304,7011305,7011306,7011307,7011308)


def save(name, value):
    with (OUT/name).open('x',encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')


def toolchain():
    locations = {
        'gcc15': shutil.which('gcc'), 'gcc13': '/usr/bin/gcc-13',
        'clang22': shutil.which('clang'),
        'clang18': '/tmp/stage8a-debs/root/usr/bin/clang-18',
    }
    result={}
    for label, location in locations.items():
        if not location or not Path(location).is_file():
            result[label]=dict(requested=location, status='NOT_AVAILABLE')
            continue
        path=Path(location).resolve()
        version=run_process([path,'--version'],10)
        machine=run_process([path,'-dumpmachine'],10)
        if version['status']=='ok':
            build=run_process([path,'-v'],10)
        else:
            build=None
        result[label]=dict(path=str(path), sha256=digest(path.read_bytes()), version=version,
                           target=machine, build=build, status=version['status'])
    return result


def profile(path):
    q=AggregateQueries(path,RUNTIME)
    a=q.ast
    graph=q.queries.graph
    out=Counter()
    if graph['status']!='OK':
        return graph['status'],out,a.diagnostics
    for i,n in enumerate(a.nodes):
        k=n.kind
        if k==K.FUNCTION_DECL:
            out['functions:'+('definition' if n.is_definition() else 'declaration_only')]+=1
        if k in (K.STRUCT_DECL,K.UNION_DECL,K.ENUM_DECL,K.COMPOUND_STMT,K.GOTO_STMT,
                 K.SWITCH_STMT,K.CASE_STMT,K.GENERIC_SELECTION_EXPR,K.STATIC_ASSERT):
            out[k.name]+=1
        if k in (K.VAR_DECL,K.PARM_DECL,K.FIELD_DECL,K.TYPEDEF_DECL):
            out['declaration:'+k.name]+=1
            t=graph['declarations'][i]['type']
            rank=t['rank']
            for level in t['levels']:
                out['type_layer:'+level['kind']]+=1
                for qualifier in qualifiers(level):
                    out['qualifier:'+qualifier]+=1
            if rank:
                out[f'array_rank:{rank}']+=1
            if k==K.FIELD_DECL and n.is_bitfield():
                out['bitfield']+=1
        if k.is_expression():
            out['expr:'+k.name]+=1
        if k==K.CALL_EXPR and a.children[i]:
            resolution,target=a.call_target(i,a.children[i][0])
            file=target.location.file if target else None
            f=Path(file.name).resolve() if file else None
            origin=('main' if f==a.path else 'runtime' if f and f.is_relative_to(RUNTIME)
                    else 'external' if f else 'unknown')
            out[f'call:{origin}:{resolution}']+=1
        if k==K.MEMBER_REF_EXPR and n.referenced and n.referenced.kind==K.FIELD_DECL:
            out['bound_members']+=1
        if k==K.COMPOUND_STMT:
            depth=1
            p=a.parents[i]
            while p is not None:
                depth+=a.nodes[p].kind==K.COMPOUND_STMT
                p=a.parents[p]
            out['block_depth_max']=max(out['block_depth_max'],depth)
    return 'OK',out,a.diagnostics


def corpus(tools):
    manifest=json.loads((E/'stage7b/seed_generation_manifest.json').read_bytes())
    generator=Path(manifest['generator'])
    base=manifest['flags']
    flags={'baseline':base,
           'size':base.copy(),
           'types':base+['--max-array-dim','4','--max-pointer-depth','3','--max-union-fields','8']}
    for option,val in {'--max-block-depth':'5','--max-block-size':'4','--max-expr-complexity':'8',
                       '--max-funcs':'10'}.items():
        flags['size'][flags['size'].index(option)+1]=val
    source_dir=OUT/'corpus'
    source_dir.mkdir()
    known={s['sha256'] for group in json.loads((E/'stage7b/seed_pool_partition.json').read_bytes())['groups'].values() for s in group}
    def generate(job):
        arm, seed=job
        p=source_dir/f'{arm}-{seed}.c'
        process=run_process([generator,'--seed',str(seed),*flags[arm]],60)
        data=process.pop('stdout').encode()
        row=dict(arm=arm,seed=seed,generation=process)
        if process['status']!='ok' or not data:
            return row
        with p.open('xb') as f:
            f.write(data)
        sha=digest(data)
        row.update(path=str(p),sha256=sha,lines=len(data.splitlines()),historical_hash_overlap=sha in known)
        validation={label:run_process([tools[label]['path'],'-std=c11','-fsyntax-only','-w','-I',RUNTIME,p],25)
                    for label in ('gcc15','clang22')}
        row['validation']=validation
        status,counts,diags=profile(p)
        return dict(row,ast_status=status,counts=counts,ast_diagnostics=diags,
                    accepted=status=='OK' and all(v['returncode']==0 for v in validation.values()))
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(generate,[(arm,s) for arm in flags for s in SEEDS]))
    grouped={}
    for arm in flags:
        accepted=[r for r in rows if r['arm']==arm and r.get('accepted')]
        grouped[arm]=dict(accepted=len(accepted),
            counts=dict(Counter({k:sum(r['counts'].get(k,0) for r in accepted)
                                 for k in {k for r in accepted for k in r['counts']}})),
            seeds_with={k:sum(bool(r['counts'].get(k)) for r in accepted)
                        for k in sorted({k for r in accepted for k in r['counts']})})
    save('corpus.json',dict(identity=dict(generator=str(generator), sha256=digest(generator.read_bytes()),
                   version=run_process([generator,'--version'],10),historical_sha256=manifest['generator_sha256'],
                   help=run_process([generator,'--help'],10)), flags=flags,seeds=SEEDS,rows=rows,summary=grouped))


def configs(tools):
    known=E/'stage9c'
    inputs=[(known/'MR04/control.c','legal'),(known/'MR04/constraint.c','constraint'),
            (known/'MR37/constraint.c','constraint')]
    norm=runpy.run_path(str(PROJECT.parent/'scripts/83_compile_diff_opt_errors_norm.py'))
    default,rules=norm['load_diag_norm'](PROJECT.parent/'config/diag_norm.yaml')
    results=[]
    with TemporaryDirectory(prefix='edgm-config-') as temp:
        for label,tool in tools.items():
            if tool['status']!='ok':
                continue
            compiler='gcc' if label.startswith('gcc') else 'clang'
            ver={'gcc15':'15.1.0','clang22':'22.1.0'}.get(label,'UNSUPPORTED_HISTORICAL_VERSION')
            for path,expected in inputs:
                source=path.read_bytes()
                for mode in ('-fsyntax-only','-c'):
                    for opt in ('-O0','-O3'):
                        output=Path(temp)/'fixture.o'
                        if output.exists():
                            output.unlink()
                        cmd=[tool['path'],'-std=c11',mode,'-w',opt,'-I',RUNTIME,path]
                        if mode=='-c':
                            cmd.extend(['-o',output])
                        raw=run_process(cmd,20)
                        structured=parse(raw,compiler,ver,'configuration-probe',{str(path):source},
                                         rule_set='stage7a-c11-v1' if ver==VERSIONS[compiler] else None)
                        errors=[d for d in structured['diagnostics'] if d['severity'] in ('error','fatal error')]
                        results.append(dict(tool=label,mode=mode,opt=opt,source=str(path),sha256=digest(source),
                             expected=expected,raw=raw,diagnostics=errors,
                             object_sha256=digest(output.read_bytes()) if output.exists() else None,
                             object_size=output.stat().st_size if output.exists() else None))
            path=known/'MR37/constraint.c'
            fmt=['-fdiagnostics-format=json'] if compiler=='gcc' else ['-fdiagnostics-format=sarif']
            raw=run_process([tool['path'],'-std=c11','-fsyntax-only','-w',*fmt,path],20)
            obj=norm['extract_first_json'](raw['stderr'])
            parsed=(norm['parse_gcc_json'] if compiler=='gcc' else norm['parse_clang_sarif'])(
                obj,default,rules) if obj is not None else []
            results.append(dict(tool=label,mode='structured-compatibility',raw=raw,
                                parsed=parsed,format_supported=obj is not None))
    save('configurations.json',results)


def main():
    OUT.mkdir()
    tools=toolchain()
    save('environment.json',dict(compilers=tools,libclang=probe_libclang(),
                                runtime_header_sha256=digest((RUNTIME/'csmith.h').read_bytes())))
    corpus(tools)
    configs(tools)


if __name__=='__main__':
    main()
