"""Freeze an existing C11 evaluation set, then replay recorded observations."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from edgm_second.diagnostic_content import review_content
from edgm_second.environment import PROJECT
from edgm_second.execution_readiness import FLAGS, replay_observation
from edgm_second.source_edit import digest
from edgm_second.stage7b_registry import Stage7BRegistry

E = PROJECT / 'evidence'
OUT = E / 'stage11_method_validation'
COMPILERS = ('gcc', 'clang')


def load(p):
    return json.loads(p.read_bytes())


def save(p, obj):
    with (OUT / p).open('x', encoding='utf-8') as stream:
        json.dump(obj, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frozen_source(path, sha):
    data = Path(path).read_bytes()
    require(digest(data) == sha, f'SOURCE_CHANGED: {path}')
    return data


def reference(path):
    return dict(path=str(path), sha256=digest(path.read_bytes()))


def open_reference(ref):
    return json.loads(frozen_source(ref['path'], ref['sha256']))


def content_facts(case):
    """Independent fixture facts from frozen types and controlled source roles."""
    mr = case['mr']
    predicted = case['variant']['prediction']
    facts = predicted['facts']
    reference_id = f"stage9c/frozen_plan.json:{mr}:variant"
    kinds = {'INT':['int','signed int'], 'LONG':['long','long int','signed long','signed long int']}

    def basic(typ):
        return kinds[typ['levels'][0]['kind']]

    raw = {}
    if mr == 'MR04':
        raw = {'operand_type': basic(facts['operand'])}
    elif mr == 'MR03':
        # The fixed pair modifies only its unique scalar member; record snapshots
        # provide the const-qualified FieldDecl and its spelling.
        const_fields = {f['name'] for record in predicted['record_dependencies']
                        for f in record['fields'] if f['type']['levels'][0]['const']}
        require(len(const_fields)==1, 'CONST_FIELD_PROOF')
        raw = {'object_name': 'a', 'const_member_name': next(iter(const_fields))}
    elif mr == 'MR07':
        # These exact fixture tags and single parameter are fixed by the frozen source.
        raw = {'parameter_index': 1, 'callee_name': 'f',
               'actual_type': facts['actual']['canonical'], 'formal_type': facts['formal']['canonical']}
    elif mr == 'MR35':
        raw = {'field_name':'field','bitfield_width': facts['expression']['value'],
               'base_width': facts['max_width'], 'width_exceeds_base': True}
    elif mr == 'MR37':
        raw = {'sizeof_designates_bitfield': facts['bitfield']}
    elif mr == 'MR22':
        raw = {'control_type': basic(facts['control'])}
    return {k: dict(proven=True, expected=v, reference=reference_id,
                    exhaustive=k not in {'actual_type','formal_type'})
            for k,v in raw.items()}


def freeze():
    items = []
    c = E/'stage9c'
    original = load(c/'frozen_plan.json')
    barrier = load(c/'pre_execution.json')
    require(digest((c/'frozen_plan.json').read_bytes()) == barrier['plan_sha256'], '9C_PLAN')
    for case in original['cases']:
        for role in ('control','variant'):
            side = case[role]
            require(barrier['verified_sources'][side['path']] == side['sha256'], '9C_SOURCE')
            items.append(dict(origin='9C_STANDALONE', id=case['mr'], mr=case['mr'], role=role,
                              path=side['path'], sha256=side['sha256'], oracle=(
                                  case['expected_diagnostics'] if role=='variant' else dict(category=None,targets=[])),
                              raw_ref=reference(c/'observations.json'), control=case['control']['path'],
                              runtime=None, content=content_facts(case) if role=='variant' else {}))
    native = E/'stage9a5'
    manifest = load(native/'precompile_manifest.json')
    choice = manifest['actions'][0]
    folder = native/'actions'/choice['id']
    barrier_raw = frozen_source(folder/'barrier.json', choice['barrier_sha256'])
    b = json.loads(barrier_raw)
    oracle = json.loads(frozen_source(folder/'Oracle.json', b['oracle_sha256']))
    for filename, sha in [('P0.c', b['p0_sha256']), *((k+'.c',v['sha256']) for k,v in oracle['controls'].items())]:
        frozen_source(folder/filename, sha)
    items.append(dict(origin='9A5_NATIVE', id=choice['id'], mr='MR05', role='variant',
                      path=str(folder/'P1.c'), sha256=b['p1_sha256'], oracle=oracle,
                      raw_ref=reference(folder/'receipts.json'), control=str(folder/'P0.c'),
                      runtime=load(native/'environment.json')['runtime']['path'], content={}))
    config = load(E/'stage7b/enabled_mr_registry.json')
    registry = Stage7BRegistry(config)
    for mr in ('MR13','MR19'):
        row = next(x for x in (json.loads(l) for l in
                   (E/'stage8b/full_pool_observation_index.jsonl').read_text().splitlines())
                   if x['mr']==mr and x['source']=='stage8b')
        folder = PROJECT/row['path']
        oracle = json.loads(frozen_source(folder/'Oracle.json', row['oracle_sha256']))
        require(registry.replay(oracle), 'V1_ORACLE_REPLAY')
        gate = load(folder/'oracle_before_compilation.json')
        require(gate['oracle_sha256']==row['oracle_sha256']
                and gate['persisted_before_P1_compilation'], 'V1_BARRIER')
        caps = load(folder/'P0_validation.json')
        require(caps['status']=='valid' and caps['sha256']==oracle['p0_sha256'], 'V1_P0')
        items.append(dict(origin='8B_FIXED_RECIPE', id=row['action_id'], mr=mr, role='variant',
                          path=oracle['p1_file'], sha256=row['p1_sha256'], oracle=registry.view(oracle),
                          raw_ref=reference(folder/'compilation.json'), control=oracle['p0_file'],
                          runtime=load(E/'stage7b/environment.json')['runtime']['path'], content={},
                          prior_feedback=dict(path=str(folder/'TestFeedback.json'),sha256=row['feedback_sha256'])))
    for item in items:
        frozen_source(item['path'],item['sha256'])
        item['legal_control'] = reference(Path(item['control']))
    return dict(mode='FINITE_OFFLINE_SCOPED_EVALUATION', flags=list(FLAGS),
                dimensions=['acceptance','category','exact_location','explicit_fact_content'],
                selection='All 9C paired cases plus one frozen MR05 engineering case and one archived case for each otherwise missing MR13 and MR19 constraint.',
                public_treatment='Stage8A stored evidence assessed separately; no unsupported version binding or new trigger construction.',
                items=items)


def evaluate(expected):
    plan = json.loads(frozen_source(OUT/'frozen_evaluation.json', expected))
    results = []
    env = load(E/'stage7b/environment.json')
    for item in plan['items']:
        capture = open_reference(item['raw_ref'])
        open_capture = (item['origin']=='9C_STANDALONE')
        for compiler in COMPILERS:
            if open_capture:
                prior = next(x for x in capture if x['mr']==item['mr'] and x['role']==item['role']
                             and x['compiler']==compiler)
                process, strict = prior['process'], prior['strict']
            elif item['origin']=='9A5_NATIVE':
                process, strict = capture['processes'][compiler], capture['comparisons'][compiler]
            else:
                process = capture[compiler]
                strict = open_reference(item['prior_feedback'])['compiler_observations'][compiler]['comparison']
            oracle = item['oracle']
            replay = replay_observation(source_path=item['path'], source_sha256=item['sha256'],
                       oracle=oracle, process=process, compiler=compiler,
                       executable=env['compilers'][compiler]['path'], runtime=item['runtime'],
                       reference=item['raw_ref']['path'], identifiers=oracle.get('identifiers'),
                       rule_set=oracle.get('diagnostic_rule_set','stage7a-c11-v1'),
                       semantic_context=oracle.get('diagnostic_contexts'))
            require(replay['strict']==strict, 'HISTORICAL_COMPARISON_CHANGED')
            source = frozen_source(item['path'],item['sha256'])
            diagnostics = [d for d in replay['parsed']['diagnostics'] if d['severity'] in {'error','fatal error'}]
            contents = []
            for d in diagnostics:
                # Cases have one explicit semantic target. Do not attribute by
                # matching words only; require the exact source and target span.
                offset = d['byte_offset']
                targets = [t for t in oracle['targets'] if offset is not None
                           and t['anchors'][0]['file']==d['file']
                           and t['expression']['start_offset']<=offset<t['expression']['end_offset']]
                facts = item['content'] if len(targets)==1 else {}
                contents.append(review_content(d['raw_message'],
                                dict(source_sha256=item['sha256'],facts=facts),source))
            results.append(dict(mr=item['mr'], origin=item['origin'], id=item['id'], role=item['role'],
                                compiler=compiler, process=process, observation=replay, content=contents))
    save('observations.json', results)
    save('evaluation_summary.json', dict(artifact_count=len(plan['items']), observations=len(results),
         plan_sha256=expected, strict=Counter(r['observation']['strict']['status'] for r in results),
         by_origin=Counter(r['origin'] for r in results),
         content_messages=Counter(c['status'] for r in results for c in r['content']),
         content_claims=Counter(v['status'] for r in results for c in r['content'] for v in c['claims'].values()),
         new_compiles=0, new_confirmed_defects=0))


def audit():
    caps = load(E/'stage10/capabilities.json')
    ref = {r['mr']:r for r in load(E/'stage8r/all_mr_audit.json')}
    with (PROJECT/'docs/MR_SEMANTIC_IMPLEMENTATION_STATUS_V3.csv').open(encoding='utf-8-sig') as f:
        status = {x['MR']:x for x in csv.DictReader(f)}
    rows = []
    for mr,c in caps.items():
        a = ref[mr]
        rows.append(dict(mr=mr, name=c['name'], source=a['implementation'],
                         v1_callable=a['enabled'], installed_recipe=True,
                         fixed_core_recipe=a['generated_template_required'],
                         actual_v1_modes=a['core_semantic_modes'], rule=a['rule'],
                         constraint_depends_on_seed_structure=a['seed_changes_target_mechanism'],
                         original_declaration_scope=a['original_decl_mutated'],
                         oracle_boundary=a['oracle_scope'], history_observations=c['historical_verified_actions'],
                         local_v2_rule=c['local_rule'] or '', native_verified=c['native_engineering_observations'],
                         isolated_reason=c['historical_reason'], limitation=status[mr]['剩余限制'],
                         conclusion=c['protocols']['historical_v1']+'; '+c['protocols']['formal_new_action']))
    with (OUT/'mr_implementation_audit.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

    v1 = [json.loads(l) for l in (E/'stage8b/full_pool_observation_index.jsonl').read_text().splitlines()]
    v2 = load(E/'stage9ar/action_checks.json')
    native = load(E/'stage9a5/selection.json')['actions']
    ids = {x['mr'] for x in v1}
    core_by_mr = {mr: ref[mr]['core_semantic_modes'] for mr in ids}
    by_mode = {mode: [x for x in v2 if x['mode']==mode] for mode in ('A','B')}
    v1_hashes = {x['p1_sha256'] for x in v1}
    v2_hashes = {x['p1_sha256'] for x in v2}
    native_hashes = {x['p1_sha256'] for x in native}
    save('semantic_coverage.json', dict(
        v1=dict(actions=len(v1), sources=len(v1_hashes), mrs=len(ids),
                clause_groups=len({ref[mr]['rule'] for mr in ids}),
                core_modes_by_strategy=core_by_mr, core_modes_sum=sum(core_by_mr.values()),
                category_labels=len({ref[mr]['target_category'] for mr in ids}),
                dependency_labels=Counter(ref[mr]['dependency'] for mr in ids),
                fixed_recipe_mrs=sum(bool(ref[mr]['generated_template_required']) for mr in ids),
                scenario_signatures=len({x['semantic_signature'] for x in v1}),
                seeds=len({x['seed_id'] for x in v1})),
        legacy_v2=dict(sources=len(v2_hashes), actions=len(v2), by_mode={
            mode:dict(actions=len(items), roots= len({(x['seed'],str(x['declaration'])) for x in items}),
                      recorded_signatures=len({x['core_signature'] for x in items}),
                      target_sites=sum(x['oracle_targets'] for x in items)) for mode,items in by_mode.items()}),
        native_9a5=dict(sources=len(native_hashes), actions=len(native), rules=1,
                        target_sites=sum(x['targets'] for x in native),
                        mode='Adjacent outer constant-array dimensions merged; retained last subscript'),
        hash_union=len(v1_hashes|v2_hashes|native_hashes),
        proof_boundary='Core modes counted per strategy, not deduplicated independent C11 mechanisms across MRs. Exact cross-strategy mechanism cardinality, structured operand distributions and diagnostic content diversity of all variants are UNKNOWN.'))
    cases = load(E/'stage10/historical_cases.json')
    details = {x['record_id']: x for x in [json.loads(l) for l in
              (E/'stage8a/historical_bug_catalog.jsonl').read_text().splitlines()]}
    evidence = []
    for case in cases:
        d = details[case['record_id']]
        mode = d['language_standard']
        scope = 'C11_REVIEW_REQUIRED' if mode=='c11' else 'NON_C11_OR_MODE_UNBOUND'
        observed = [r for r in case['version_binding'] if r['result']!='NOT_EXECUTED']
        comparative = 'RECEIPT_OR_MODE_BOUNDARY_ONLY'
        if scope=='C11_REVIEW_REQUIRED' and observed:
            comparative = 'LIMITED_COMPARATOR_EVIDENCE_NOT_INDEPENDENT_POSITIVE'
        evidence.append(dict(case, source=d.get('source_url') or d['confirmation_evidence'],
            mode=mode, standard_rule=d['language_constraint'], scope=scope,
            source_report=d.get('reported_behavior') or d['expected_diagnostic'],
            independent_premises=d['independent_semantic_evidence'], eligibility_reason=d['eligibility_reason'],
            method_evidence=comparative, confirmed_local_new_defect=False))
    save('public_case_assessment.json', evidence)


def main():
    OUT.mkdir(exist_ok=True)
    save('frozen_evaluation.json', freeze())
    evaluate(digest((OUT/'frozen_evaluation.json').read_bytes()))
    audit()


if __name__=='__main__':
    main()
