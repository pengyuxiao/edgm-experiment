"""Prepare a source-bound holdout and import independent reviews without inventing labels."""
import csv
import json
import runpy
import sys
from collections import Counter
from pathlib import Path

from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.environment import PROJECT
from edgm_second.execution_readiness import replay_observation
from edgm_second.source_edit import digest
from edgm_second.stage7b_registry import Stage7BRegistry

E = PROJECT / 'evidence'
OUT = E / 'stage13_independent_evaluation'
HISTORICAL = E / 'stage8b'
LABELS = {'CORRECT','INCORRECT','UNKNOWN','NOT_EXPRESSED'}
QUESTIONS = {
    'MR06':('argument_count','消息是否正确陈述调用实参数量不足？'),
    'MR08':('return_type_incompatible','消息是否正确陈述返回表达式类型与函数返回类型不兼容？'),
    'MR09':('missing_member','消息是否正确陈述该记录缺少所访问的成员？'),
    'MR10':('conditional_incompatible','消息是否正确陈述条件分支类型不满足约束？'),
    'MR11':('assignment_incompatible','消息是否正确陈述赋值操作数类型不兼容？'),
    'MR12':('binary_add_operands_invalid','消息是否正确陈述二元加法操作数不符合类型约束？'),
    'MR15':('duplicate_case_value','消息是否正确陈述同一 switch 中的 case 值重复？'),
    'MR16':('sizeof_incomplete_type','消息是否正确陈述 sizeof 的类型不完整？'),
    'MR17':('field_incomplete_type','消息是否正确陈述记录字段类型不完整？'),
    'MR18':('initializer_not_constant','消息是否正确陈述初始化器不满足常量要求？'),
    'MR20':('designator_out_of_bounds','消息是否正确陈述初始化指定下标越界？'),
    'MR21':('generic_compatible_associations','消息是否正确陈述两个泛型关联指定兼容类型？'),
    'MR24':('generic_variably_modified','消息是否正确陈述泛型关联指定变长修改类型？'),
    'MR25':('callee_not_callable','消息是否正确陈述调用操作数无法作为函数调用？'),
    'MR27':('member_base_not_record','消息是否正确陈述成员访问基底类型不为结构体或联合体？'),
    'MR29':('assertion_false_from_size','消息是否正确陈述该断言的数组大小条件不成立？'),
    'MR32':('case_not_ice','消息是否正确陈述 case 标签表达式不属于 ICE？'),
    'MR33':('negative_array_bound','消息是否正确陈述数组长度为负？'),
    'MR36':('bitfield_width_not_ice','消息是否正确陈述位域宽度不是 ICE？'),
    'MR38':('alignment_unsupported','消息是否正确陈述这个显式对齐值不受支持？'),
    'MR40':('alignment_on_register','消息是否正确陈述对齐说明符用于 register 对象？'),
    'MR42':('vm_linkage','消息是否正确陈述变长修改类型声明的链接不受许可？'),
    'MR43':('vm_file_scope','消息是否正确陈述文件作用域的变长修改类型不受许可？'),
    'MR48':('array_incomplete_element','消息是否正确陈述数组元素类型不完整？'),
    'MR49':('array_function_element','消息是否正确陈述数组元素是函数类型？'),
    'MR58':('thread_storage_redeclaration','消息是否正确陈述同一对象的线程存储类别重声明不一致？'),
}


def load(path):
    return json.loads(path.read_bytes())


def dump(name, obj):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')


def checked(path, sha):
    data=Path(path).read_bytes()
    if digest(data)!=sha:
        raise ValueError(f'Hash mismatch: {path}')
    return data


def file_ref(path):
    return dict(path=str(path),sha256=digest(path.read_bytes()))


def freeze():
    previous=load(E/'stage12_diagnostic_benchmark/frozen_benchmark.json')
    old_sources={r['sha256'] for r in previous['real']}
    known_ids={r['id'] for r in load(E/'stage11_method_validation/frozen_evaluation.json')['items']}
    prior_families={r['family'].rsplit(':',1)[1] for r in previous['real']}
    if prior_families & QUESTIONS.keys():
        raise ValueError('Prior benchmark strategy-family overlap')
    audited=load(E/'stage10/offline_replay.json')['legacy']
    known_ids.update(x['action'] for x in audited)
    profile=load(E/'stage7b/enabled_mr_registry.json')
    registry=Stage7BRegistry(profile)
    manifest=load(E/'stage7b/seed_pool_partition.json')
    engineers={x['seed_id']:x for x in manifest['groups']['engineering']}
    candidates={mr:[] for mr in QUESTIONS}
    for line in (HISTORICAL/'full_pool_observation_index.jsonl').open():
        row=json.loads(line)
        if (row['mr'] in candidates and row['source']=='stage8b' and row['action_id'] not in known_ids
                and row['p1_sha256'] not in old_sources and row['status']=='NORMAL'
                and row['oracle_valid'] and row['execution_valid']):
            candidates[row['mr']].append(row)
    seeds=set()
    examples, blind, developer = [], [], []
    abi=load(E/'stage7b/environment.json')
    known_shapes=set()
    review_sources=OUT/'review_sources'
    review_sources.mkdir()
    for mr, (fact,question) in QUESTIONS.items():
        row=next((x for x in candidates[mr] if x['seed_id'] not in seeds),None)
        if row is None:
            continue
        seed=engineers[row['seed_id']]
        folder=PROJECT/row['path']
        w=json.loads(checked(folder/'Oracle.json',row['oracle_sha256']))
        source=checked(w['p1_file'],row['p1_sha256'])
        checked(w['p0_file'],w['p0_sha256'])
        if w['s_sha256']!=seed['sha256'] or not registry.replay(w):
            raise ValueError('Unbound historical witness')
        pre=load(folder/'oracle_before_compilation.json')
        if pre['oracle_sha256']!=row['oracle_sha256'] or not pre['persisted_before_P1_compilation']:
            raise ValueError('Missing historical barrier')
        view=registry.view(w)
        targets=view['targets']
        if len(targets)!=1:
            continue
        clause=targets[0].get('clause') or w.get('constraint') or next(
            x['rule'] for x in load(E/'stage8r/all_mr_audit.json') if x['mr']==mr)
        shape=(clause,view['category'],fact)
        if shape in known_shapes:
            continue
        known_shapes.add(shape)
        seeds.add(row['seed_id'])
        known_ids.add(row['action_id'])
        old_sources.add(row['p1_sha256'])
        processes=load(folder/'compilation.json')
        checked(folder/'TestFeedback.json',row['feedback_sha256'])
        sample=dict(id=row['action_id'],mr=mr,seed=row['seed_id'],sha256=row['p1_sha256'],
                    source=w['p1_file'], oracle=view, witness=file_ref(folder/'Oracle.json'),
                    receipt=file_ref(folder/'compilation.json'), feedback=file_ref(folder/'TestFeedback.json'),
                    clause=clause, fact=fact, question=question)
        portable=review_sources/(row['p1_sha256']+'.c')
        with portable.open('xb') as f:
            f.write(source)
        sample['review_source']=portable.relative_to(OUT).as_posix()
        examples.append(sample)
        for compiler in ('gcc','clang'):
            ident=f'H{len(blind)+1:03}'
            raw=processes[compiler]
            line=targets[0]['anchors'][0]['line']
            lines=source.decode().splitlines()
            start=max(0,line-5)
            excerpt='\n'.join(f'{i+1}: {lines[i]}' for i in range(start,min(len(lines),line+4)))
            blind.append(dict(id=ident,source_path=sample['review_source'],
                source_sha256=row['p1_sha256'], excerpt=excerpt, raw_diagnostic=raw['stderr'],
                compiler=f"{compiler} {abi['compilers'][compiler]['expected_version']}",
                arguments=json.dumps(raw['command'],ensure_ascii=False), clause=clause, question=question,
                evidence='WG14 N1570 §'+clause+'；核对完整源码和诊断引用的声明/表达式',
                label='', rationale='',reviewer='', disagreement='',notes=''))
            # These are developer hypotheses. They are excluded from independent scoring.
            expected='CORRECT'
            if mr=='MR29' and compiler=='gcc':
                expected='NOT_EXPRESSED'
            elif mr in {'MR32','MR36'} and compiler=='clang':
                expected='UNKNOWN'
            developer.append(dict(id=ident,mr=mr,compiler=compiler,action=row['action_id'],
                                  fact=fact, expected=expected,
                                  status='DEVELOPER_PRIOR_NOT_GOLD',
                                  basis='Historical legal P0, frozen witness, and source-bound target; no reviewer label'))
    manifest=dict(examples=examples, review_ids=[x['id'] for x in blind],
                  origin='HISTORICAL_COMPILER_OBSERVATIONS',
                  status='AWAITING_INDEPENDENT_REVIEW', no_recompilation=True,
                  prior_benchmark=file_ref(E/'stage12_diagnostic_benchmark/frozen_benchmark.json'),
                  interface=file_ref(PROJECT/'src/edgm_second/diagnostic_content_v2.py'),
                  compiler_environment=file_ref(E/'stage7b/environment.json'),
                  protocol='One action per strategy and distinct original seed. Prior Stage 12 strategy families and SHA plus prior Stage 10 replay IDs excluded. Compiler pairs share source/semantic fact.')
    dump('developer_labels.json',developer)
    with (OUT/'blind_review.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,blind[0]);w.writeheader();w.writerows(blind)
    manifest['blind_sheet']=file_ref(OUT/'blind_review.csv')
    dump('frozen_holdout.json',manifest)
    dump('synthetic_scope.json',dict(observations=0, separate=True,
        note='No artificial messages were added to the Stage 13 real holdout. Stage 12 synthetic cases remain separate.'))


def evaluate():
    plan=load(OUT/'frozen_holdout.json')
    if digest(Path(plan['interface']['path']).read_bytes())!=plan['interface']['sha256']:
        raise ValueError('Frozen evaluator changed')
    env=json.loads(checked(plan['compiler_environment']['path'],plan['compiler_environment']['sha256']))
    dev=load(OUT/'developer_labels.json')
    by_id={(r['action'],r['compiler']):r for r in dev}
    norm=runpy.run_path(str(PROJECT.parent/'scripts/48_compile_diff_errors_norm.py'))
    default,rules=norm['load_diag_norm'](PROJECT.parent/'config/diag_norm.yaml')
    results,pairs=[],[]
    for sample in plan['examples']:
        capture=json.loads(checked(sample['receipt']['path'],sample['receipt']['sha256']))
        legacy=json.loads(checked(sample['feedback']['path'],sample['feedback']['sha256']))
        checked(sample['witness']['path'],sample['witness']['sha256'])
        source=checked(sample['source'],sample['sha256'])
        pair=[]
        for compiler in ('gcc','clang'):
            item=by_id[sample['id'],compiler]
            oracle=sample['oracle']
            current=replay_observation(source_path=sample['source'],source_sha256=sample['sha256'],
                oracle=oracle,process=capture[compiler],compiler=compiler,
                executable=env['compilers'][compiler]['path'],runtime=env['runtime']['path'],
                reference=sample['receipt']['path'],identifiers=oracle.get('identifiers'),
                rule_set=oracle.get('diagnostic_rule_set'),semantic_context=oracle.get('diagnostic_contexts'))
            if current['strict']!=legacy['compiler_observations'][compiler]['comparison']:
                raise ValueError('Oracle comparison changed')
            errors=[d for d in current['parsed']['diagnostics'] if d['severity'] in ('error','fatal error')]
            pair.append([dict(x,category=norm['map_category'](compiler,{'message':x['raw_message']},
                        default,rules)) for x in errors])
            d=errors[0]
            independent_facts={sample['fact']:dict(expected=True,proven=True,reference=sample['witness']['path'])}
            review=review_bound(d,dict(path=sample['source'],source_sha256=sample['sha256'],
                targets=oracle['targets'],facts=independent_facts),source)
            claim=review['claims'].get(sample['fact'],{})
            label=claim.get('status','UNKNOWN')
            if label=='NOT_EXPRESSED':
                # Templates that never modeled this fact cannot prove it absent.
                label='UNKNOWN'
            results.append(dict(id=item['id'], compiler=compiler, method_b=current['strict'],
                category=d['diagnostic_category'], exact_anchor=bool(current['strict']['matches']),
                proposed_content_label=label, content=review))
        pairs.append(dict(action=sample['id'], agreement=norm['same_errors_doctor'](*pair)))
    dump('automatic_results.json',dict(rows=results, legacy_pairs=pairs,
        scores_with_independent_labels=None, status='AWAITING_INDEPENDENT_REVIEW'))


def score_reviews(path, results, *, manifest):
    """Read only independently signed rows and score C on the reviewed denominator."""
    by_id={x['id']:x for x in results['rows']}
    if set(by_id)!=set(manifest['review_ids']):
        raise ValueError('Frozen IDs differ from results')
    locked_sheet=manifest['blind_sheet']
    checked(OUT/'blind_review.csv',locked_sheet['sha256'])
    with (OUT/'blind_review.csv').open(encoding='utf-8-sig',newline='') as frozen:
        locked={r['id']:r for r in csv.DictReader(frozen)}
    editable={'label','rationale','reviewer','disagreement','notes'}
    confusion=Counter()
    seen=set()
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            label=row['label'].strip()
            ident=row['id']
            if ident in seen or ident not in by_id:
                raise ValueError('Unknown or duplicate review ID')
            if any(row.get(k)!=v for k,v in locked[ident].items() if k not in editable):
                raise ValueError('Frozen review row was modified')
            seen.add(ident)
            if not label:
                continue
            if label not in LABELS or not row['reviewer'].strip() or not row['rationale'].strip():
                raise ValueError('Review requires label, reviewer and independent rationale')
            confusion[label,by_id[ident]['proposed_content_label']]+=1
    n=sum(confusion.values())
    tp=confusion['INCORRECT','INCORRECT']
    fp=sum(v for (g,p),v in confusion.items() if g!='INCORRECT' and p=='INCORRECT')
    fn=sum(v for (g,p),v in confusion.items() if g=='INCORRECT' and p!='INCORRECT')
    return dict(reviewed=n,pending=len(by_id)-n,
        status='AWAITING_INDEPENDENT_REVIEW' if not n else 'COMPLETE' if n==len(by_id) else 'PARTIAL_REVIEW',
        accuracy=sum(v for (g,p),v in confusion.items() if g==p)/n if n else None,
        precision_incorrect=tp/(tp+fp) if tp+fp else None,
        recall_incorrect=tp/(tp+fn) if tp+fn else None,
        f1_incorrect=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
        confusion=[dict(gold=g,prediction=p,count=v) for (g,p),v in sorted(confusion.items())],
        method_a='Pairwise category/line agreement only', method_b='Oracle category/exact-location only')


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==['freeze']:
        freeze()
    elif sys.argv[1:]==['evaluate']:
        evaluate()
    elif len(sys.argv)==3 and sys.argv[1]=='score':
        print(json.dumps(score_reviews(sys.argv[2],load(OUT/'automatic_results.json'),
                         manifest=load(OUT/'frozen_holdout.json')),ensure_ascii=False,indent=2))
    else:
        raise SystemExit('use freeze, evaluate, or score REVIEW.csv')
