"""Freeze developer-labelled facts independently, then assess the three methods."""
import json
import runpy
import sys
from collections import Counter, defaultdict
from pathlib import Path

from edgm_second.environment import PROJECT
from edgm_second.source_edit import digest

E = PROJECT / 'evidence'
OUT = E / 'stage12_diagnostic_benchmark'
PREVIOUS = E / 'stage11_method_validation'

# Developer labels from N1570 and the fixture's frozen independent semantic facts.
# The keys select claims explicitly given by each archived compiler message.
GOLD = {
    'MR04': ('6.5.3.2p2', {'operand_type':['int','signed int']},
             {'gcc':['operand_type'],'clang':['operand_type']}),
    'MR05': ('6.5.2.1p1', {'subscript_base_not_pointer_or_array':True},
             {'gcc':['subscript_base_not_pointer_or_array'],'clang':['subscript_base_not_pointer_or_array']}),
    'MR03': ('6.3.2.1p1;6.5.16p2', {'object_name':'a','const_member_name':'x'},
             {'gcc':['object_name'],'clang':['object_name','const_member_name']}),
    'MR07': ('6.5.2.2p2', {'parameter_index':1,'callee_name':'f','actual_type':'struct A','formal_type':'struct B'},
             {'gcc':['parameter_index','callee_name'],'clang':['actual_type','formal_type']}),
    'MR35': ('6.7.2.1p4', {'field_name':'field','bitfield_width':33,'base_width':32,'width_exceeds_base':True},
             {'gcc':['field_name','width_exceeds_base'],'clang':['field_name','bitfield_width','base_width','width_exceeds_base']}),
    'MR37': ('6.5.3.4p1', {'sizeof_designates_bitfield':True},
             {'gcc':['sizeof_designates_bitfield'],'clang':['sizeof_designates_bitfield']}),
    'MR31': ('6.6p6;6.7.10p2', {'assertion_not_ice':True},
             {'gcc':['assertion_not_ice'],'clang':['assertion_not_ice']}),
    'MR22': ('6.5.1.1p2', {'control_type':['long','long int','signed long','signed long int']},
             {'gcc':['control_type'],'clang':['control_type']}),
}

# Artificial diagnostic sentences are not represented as actual compiler output.
SYNTHETIC_SOURCE = b'typedef const int *CP;\nint sample(CP p, int a[2]);\n'
SYNTHETIC = [
    ('correct_type','type','operand type is \'const int *\'','operand_type','const int *','CORRECT'),
    ('wrong_type','type','operand type is \'long *\'','operand_type','const int *','INCORRECT'),
    ('pointer_qualifier','type','operand type is \'int *const\'','operand_type','const int *','INCORRECT'),
    ('alias','type','operand type is \'CP\'','operand_type','const int *','CORRECT'),
    ('array_pointer','type','operand type is \'int[2]\'','operand_type','int *','INCORRECT'),
    ('alternate_english','type','the operand has type \'const int *\'','operand_type','const int *','CORRECT'),
    ('complex_wording','complex','the argument has the adjusted const-indirect type','operand_type',None,'UNKNOWN'),
    ('wrong_decl','identity','declaration is \'other\'','callee_name','sample','INCORRECT'),
    ('correct_decl','identity','declaration is \'sample\'','callee_name','sample','CORRECT'),
    ('wrong_slot','identity','parameter position is 2','parameter_index',1,'INCORRECT'),
    ('correct_slot','identity','parameter position is 1','parameter_index',1,'CORRECT'),
    ('omitted_detail','identity','declaration is \'sample\'','parameter_index',1,'NOT_EXPRESSED'),
    ('missing_proof','scope','declaration is \'sample\'','callee_name',None,'UNKNOWN'),
    ('stale_source','scope','parameter position is 1','parameter_index',1,'UNKNOWN'),
    ('outside_binding','scope','parameter position is 1','parameter_index',1,'UNKNOWN'),
]


def load(p):
    return json.loads(p.read_bytes())


def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,sort_keys=True)
        f.write('\n')


def freeze():
    obs_path = PREVIOUS/'observations.json'
    plan_path = PREVIOUS/'frozen_evaluation.json'
    observations = load(obs_path)
    source_index = {(x['id'],x['role']):x for x in load(plan_path)['items']}
    real = []
    for i, row in enumerate(observations):
        item = source_index[row['id'],row['role']]
        errors = [m for m in row['observation']['parsed']['diagnostics'] if m['severity'] in ('error','fatal error')]
        assert len(errors)<=1
        gold = GOLD.get(row['mr']) if errors and row['origin']=='9C_STANDALONE' else None
        if errors and row['origin']=='9A5_NATIVE':
            gold=GOLD['MR05']
        if errors and row['mr']=='MR13' and row['compiler']=='gcc':
            gold=('6.8.6.1p1',{'goto_enters_vm_scope':True},{'gcc':['goto_enters_vm_scope']})
        if errors and gold:
            clause, facts, expressed=gold
            labels={k:('CORRECT' if k in expressed[row['compiler']] else 'NOT_EXPRESSED') for k in facts}
        elif errors:
            clause={'MR13':'6.8.6.1p1','MR19':'6.2.7p2;6.7.6.2p6'}[row['mr']]
            facts,labels={'unresolved_message_fact':None},{'unresolved_message_fact':'UNKNOWN'}
        else:
            clause,facts,labels=None,{},{}
        position='NO_DIAGNOSTIC_EXPECTED' if not errors else 'EXPECTED_LOCATION_OR_CONTRACT'
        if errors and row['mr']=='MR37':
            position='EXACT_POSITION_DIFFERENCE'
        real.append(dict(id=f'A{i:02}', split='ARCHIVED_DEVELOPMENT_REGRESSION',
                         family=f"{row['origin']}:{row['mr']}", observation_index=i,
                         source=item['path'], sha256=item['sha256'], clause=clause,
                         compiler=row['compiler'], command=row['process']['command'],
                         facts=facts, labels=labels, message=errors[0]['raw_message'] if errors else None,
                         expected_old_strict='REVIEW_REQUIRED' if position=='EXACT_POSITION_DIFFERENCE' else 'NORMAL',
                         position=position, evidence=f"{plan_path}:{row['id']}:{row['role']}",
                         proof_scope='Exact archived semantic role; statement-level developer review'))
    synthetic = []
    for name, family, text, key, actual, label in SYNTHETIC:
        synthetic.append(dict(id=name, family='synthetic-'+family, split='FROZEN_SYNTHETIC_TEST',
                              clause=('6.7.6.1;6.7.6.3' if family=='type' else '6.2.1;6.5.2.2'),
                              sha256=digest(SYNTHETIC_SOURCE), message=text,
                              expected_label=label, key=key, fact=actual,
                              evidence='Synthetic source below and explicit independent fixture assumptions',
                              proof_scope='Controlled statement comparator test only'))
    prior_public=PREVIOUS/'public_case_assessment.json'
    public=load(prior_public)
    return dict(schema='stage12-benchmark-v1', real=real, synthetic=synthetic, public=public,
                synthetic_source=SYNTHETIC_SOURCE.decode(),
                input_hashes={str(p):digest(p.read_bytes()) for p in (obs_path,plan_path,prior_public)},
                independent_human_review='NOT_PERFORMED',
                designer_label_method='Explicit N1570/archived independent facts and controlled assumptions; no classifier-derived gold.',
                explicit_limit='Formal holdout consists of synthetic families only; all archived real messages seen in Stage 11 are regression data.')


def fact_rows(facts, ref):
    return {k:dict(expected=v, proven=v is not None, reference=ref,
                   exhaustive=k not in {'actual_type','formal_type'}) for k,v in facts.items()}


def evaluate():
    from edgm_second.diagnostic_content_v2 import review_bound
    from edgm_second.diagnostic_comparison import compare
    baseline_a=runpy.run_path(str(PROJECT.parent/'scripts/48_compile_diff_errors_norm.py'))['same_errors_doctor']
    plan=load(OUT/'frozen_benchmark.json')
    for path, sha in plan['input_hashes'].items():
        assert digest(Path(path).read_bytes())==sha
    replay=load(PREVIOUS/'observations.json')
    previous={(x['id'],x['role']):x for x in load(PREVIOUS/'frozen_evaluation.json')['items']}
    real_results, synthetic_results = [], []
    pairs=defaultdict(list)
    for item in plan['real']:
        row=replay[item['observation_index']]
        previous_action=previous[row['id'],row['role']]
        source=Path(item['source']).read_bytes()
        assert digest(source)==item['sha256']
        raw=row['observation']['parsed']
        diagnostics=[d for d in raw['diagnostics'] if d['severity'] in ('error','fatal error')]
        pairs[(row['id'],row['role'])].append(diagnostics)
        strict=compare(previous_action['oracle'],raw)
        assert strict==row['observation']['strict']
        verdict={}
        if diagnostics:
            evidence=dict(source_sha256=item['sha256'], facts=fact_rows(item['facts'],item['evidence']),
                          path=item['source'], targets=previous_action['oracle']['targets'])
            verdict=review_bound(diagnostics[0],evidence,source)
        real_results.append(dict(id=item['id'],method_b=strict['status'],
                                 method_b_expected=item['expected_old_strict'],
                                 accepted=row['observation']['acceptance'], gold=item['labels'], content=verdict))
    a_results=[]
    for (action,role),pair in pairs.items():
        # Historical A compares pair agreement, never oracle correctness.
        projected=[[dict(d, category=d['diagnostic_category']) for d in group] for group in pair]
        norm=runpy.run_path(str(PROJECT.parent/'scripts/48_compile_diff_errors_norm.py'))
        config=PROJECT.parent/'config/diag_norm.yaml'
        if config.is_file():
            default,rules=norm['load_diag_norm'](config)
            for compiler, group in zip(('gcc','clang'),projected):
                for d in group:
                    d['category']=norm['map_category'](compiler,dict(message=d['raw_message']),default,rules)
        a_results.append(dict(id=action, role=role, agreement=baseline_a(*projected),
                              evaluation='Pair line/category agreement; archived text projection only',
                              content='NOT_APPLICABLE'))
    for item in plan['synthetic']:
        source=plan['synthetic_source'].encode()
        evidence=dict(path='/synthetic.c',source_sha256=item['sha256'],
                      targets=[dict(target_id='synthetic-object',anchors=[dict(file='/synthetic.c')],
                                    expression=dict(start_offset=0,end_offset=len(source)))],
                      facts=fact_rows({item['key']:item['fact']},item['evidence']),
                      aliases={'CP':'const int *'})
        if item['id']=='stale_source':
            evidence['source_sha256']='invalid'
        diagnostic=dict(file='/synthetic.c', byte_offset=0, coordinate_status='EXACT',
                        raw_message=item['message'])
        if item['id']=='outside_binding':
            diagnostic['byte_offset']=len(source)
        verdict=review_bound(diagnostic,evidence,source)
        synthetic_results.append(dict(id=item['id'], gold=item['expected_label'],
            actual=verdict['claims'].get(item['key'],{}).get('status','UNKNOWN'), content=verdict))

    real_pairs=[(gold,r['content'].get('claims',{}).get(k,{}).get('status','UNKNOWN'))
                for r in real_results for k,gold in r['gold'].items()]
    synthetic_pairs=[(r['gold'],r['actual']) for r in synthetic_results]

    def summarize(labels):
        return dict(facts=len(labels), confusion={g:{p:n for (truth,p),n in Counter(labels).items() if truth==g}
                                                  for g in sorted({g for g,_ in labels})},
                    predicted=Counter(p for _,p in labels), matches=sum(g==p for g,p in labels))
    synthetic_summary=summarize(synthetic_pairs)
    tp=sum(g==p=='INCORRECT' for g,p in synthetic_pairs)
    fp=sum(p=='INCORRECT' and g!='INCORRECT' for g,p in synthetic_pairs)
    fn=sum(g=='INCORRECT' and p!='INCORRECT' for g,p in synthetic_pairs)
    synthetic_summary.update(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp),recall=tp/(tp+fn),
                             f1=2*tp/(2*tp+fp+fn))
    save('results.json',dict(method_a=a_results,real=real_results,synthetic=synthetic_results))
    save('summary.json',dict(real=summarize(real_pairs), synthetic=synthetic_summary,
         method_a=dict(pairs=len(a_results),agreement=sum(x['agreement'] for x in a_results)),
         method_b=dict(matches=sum(x['method_b']==x['method_b_expected'] for x in real_results),
                       observations=len(real_results)),
         public=dict(cases=len(plan['public']),c11_mode=sum(x['mode']=='c11' for x in plan['public']),
                     independent_content_gold=0, regression_or_version_inventory_only=True),
         plan_sha256=digest((OUT/'frozen_benchmark.json').read_bytes()), new_compiles=0))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==['freeze']:
        save('frozen_benchmark.json',freeze())
    elif sys.argv[1:]==['evaluate']:
        evaluate()
    else:
        raise SystemExit('use freeze or evaluate')
