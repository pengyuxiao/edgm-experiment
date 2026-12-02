"""Predeclared engineering-only candidate construction, no P1 compiler calls."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import time
from .context_run import ROOT,write
from .source_edit import digest
from .reward_history import canonical
from .seed_enrichment import K,T
from .active_enrichment import enumerate_positions,plan_enrichment
from .aggregate_enrichment import plan as aggregate_plan
from .stage7b_seeds import BASE,KINDS
from .stage7b_registry import Stage7BRegistry,LEGACY
from .stage7b_transform import plan as typed_plan,scan as typed_scan,FORMS
from .stage7b_features import extract_new,extract_legacy,fit_schema,encode,analyze,dependency_flags
from .seeds import validate_seed
from .unified_contract import CandidateAction
from .active_oracle import scan_prepared


def read(path):return json.loads(Path(path).read_text())


def choose_positions(positions,number,index):
    eligible=[p for p in positions if p['kind'] in (('INT',) if number==2 else ('INT','UINT') if number<=3 else tuple(k.name for k in KINDS))]
    if not eligible:return []
    first=eligible[(number+index)%len(eligible)]
    # Prefer a different function, type and operator. This rule is fixed before
    # any P1 diagnostics. Equal fallback positions need a real structural variant.
    rest=[p for p in eligible if p['position_id']!=first['position_id']]
    rest.sort(key=lambda p:(p['function_usr']==first['function_usr'],p['kind']==first['kind'],p['operator']==first['operator'],p['read']['start_offset']))
    second=rest[0] if rest else first
    if number==2 and second==first:return [first]
    if number==1 and second==first and not first['nested_supported']:return [first]
    return [first,second]


def native_summary(ctx):
    # Single structural inventory; no repeated scans of old seeds. A structural
    # near miss is never counted as a safe candidate or run through an Oracle.
    fields={}
    addresses=[];indirect_calls=[];aggregate_writes=[]
    for i,n in enumerate(ctx.nodes):
        if n.kind==K.FIELD_DECL:fields[__import__('edgm_second.semantic_profile',fromlist=['usr']).usr(n)]=ctx.anchor(i)
        if n.kind==K.MEMBER_REF_EXPR:
            _,parent=ctx.operation_parent(i)
            if parent>=0 and ctx.nodes[parent].kind==K.UNARY_OPERATOR and ctx.op(parent)=='&':addresses.append(ctx.anchor(i))
        if n.kind==K.CALL_EXPR and (not n.referenced or n.referenced.kind!=K.FUNCTION_DECL):indirect_calls.append(ctx.anchor(i))
        if n.kind==K.BINARY_OPERATOR and ctx.op(i)=='=' and ctx.children[i]:
            if ctx.nodes[ctx.children[i][0]].type.get_canonical().kind==T.RECORD:aggregate_writes.append(ctx.anchor(i))
    return dict(member_address_sites=addresses,indirect_call_sites=indirect_calls,aggregate_assignment_sites=aggregate_writes,
        safe_native_candidates=0,scope='AST prerequisite inventory only; new49 have no general native closure recognizer; near misses are not admitted',
        disposition='use proved active enrichment; native whole-program influence closure not asserted')


def prepare_action(root,seed,ctx,p,number,rank,index,env,registry):
    number_id=f'MR{number:02d}';folder=root/'candidates'/seed['seed_id']/number_id/f'v{rank}';folder.mkdir(parents=True,exist_ok=True)
    rp=folder/'result.json'
    if rp.exists():
        result=read(rp)
        if result['status']=='VALID':
            action=CandidateAction(**result['action'])
            if digest(Path(action.p0_file).read_bytes())!=action.p0_sha256:raise ValueError('SAVED_P0_CHANGED')
            if digest(Path(result['oracle_reference']).read_bytes())!=result['oracle_sha256']:raise ValueError('SAVED_CONSTRUCTION_ORACLE_CHANGED')
        return result
    result=dict(mr_number=number_id,seed_id=seed['seed_id'],variant_rank=rank,status='PREPARATION_FAILED',directory=str(folder.resolve()))
    try:
        runtime=env['runtime']['path']
        if number<=3:
            if number==1:family='nested_two_addresses' if rank and p['nested_supported'] else 'split_pointer';e,data=plan_enrichment(ctx,p,family)
            elif number==2:family='typedef_callback';e,data=plan_enrichment(ctx,p,family)
            else:family='aggregate_nested' if rank else 'aggregate_direct';e,data=aggregate_plan(ctx,p,family,assignments=1)
            e['seed_id']=seed['seed_id']
        else:
            depth=1+(number+index+rank)%3;form=FORMS[(number+index*3+rank)%len(FORMS)]
            e,data=typed_plan(ctx,p,number,depth,form,seed['seed_id'])
        p0=folder/'P0.c';p0.write_bytes(data);e['p0_file']=str(p0.resolve());write(folder/'enrichment.json',e)
        admission=validate_seed(p0,env);write(folder/'P0_validation.json',admission)
        if admission['status']!='valid':raise ValueError('P0_NOT_DUAL_ACCEPTED')
        internal=LEGACY.get(number_id,number_id);identity=dict(seed_id=seed['seed_id'],P0_id=digest(data),mr_id=internal,position_id=p['position_id'],
            enrichment_family=e['enrichment_family'],semantic_context_signature=e['semantic_context_signature'])
        aid=digest(canonical(identity));identity['candidate_id']=aid
        action=CandidateAction(aid,seed['seed_id'],digest(data),digest(data),internal,p['position_id'],e['enrichment_family'],e['semantic_context_signature'],identity,
            str((folder/'P0_validation.json').resolve()),str((folder/'enrichment.json').resolve()),str(p0.resolve()))
        construction=folder/'construction';construction.mkdir(exist_ok=True);p1=construction/'P1.c'
        w,p1bytes=registry.generate(action,p1,runtime,read(root/'integer_profile.json'),admission,e)
        if p1bytes is None:raise ValueError('NO_INDEPENDENT_ORACLE')
        # This program is saved solely for source/witness replay, never compiled
        # by candidate construction. Executed actions receive a fresh witness.
        p1.write_bytes(p1bytes);write(construction/'Oracle.json',w)
        if not registry.replay(w):raise ValueError('ORACLE_REPLAY_FAILED')
        if number>3:
            ast,link=typed_scan(p0,runtime,e);facts=extract_new(ctx,e,ast,number_id)
            target=ast['changed_declaration'];dependency=dict(oracle_reference=str((construction/'Oracle.json').resolve()),
                ast_nodes=len(ast['nodes']),ast_edges=len(ast['edges']),changed_declaration=target,type=ast['changed_type'],original_computation_link=link)
        else:
            facts=extract_legacy(ctx,e,w,number_id)
            formal=w if number==3 else w['formal_witness'];target=formal.get('source_anchors',{})
            dependency=dict(oracle_reference=str((construction/'Oracle.json').resolve()),formal_schema=formal.get('schema_version',formal.get('schema')),
                original_computation_link=w.get('value_route',w.get('route')),legacy_proof_retained=True)
        write(folder/'AST_dependencies.json',dependency)
        raw=dict(action_id=aid,seed_id=action.seed_id,p0_id=action.p0_id,semantic_context_signature=action.semantic_context_signature,schema_version='ast-context-stage7b-v2',facts=facts)
        result.update(status='VALID',action=action.to_dict(),facts_row=raw,s_sha256=seed['sha256'],p0_sha256=action.p0_sha256,
            p0_normalized_sha256=__import__('edgm_second.stage7b_seeds',fromlist=['normalized_hash']).normalized_hash(data),
            source_kind='Enriched',original_AST_position=p,P0_mutation_target=target,semantic_variant=e.get('variant',dict(family=e['enrichment_family'])),
            oracle_reference=str((construction/'Oracle.json').resolve()),oracle_sha256=digest((construction/'Oracle.json').read_bytes()),
            preconditions=dict(P0_dual_accepted=True,independent_oracle_constructed=True,oracle_replayed=True,P1_compiled=False),
            dependency_reference=str((folder/'AST_dependencies.json').resolve()))
    except Exception as exc:result['failure']=f'{type(exc).__name__}: {exc}'
    write(rp,result);return result


def prepare_seed(job):
    root,seed,index=job;root=Path(root);env=read(root/'environment.json');registry=Stage7BRegistry(read(root/'enabled_mr_registry.json'))
    ctx,positions,reasons=enumerate_positions(seed['source'],env['runtime']['path'],allowed_kinds=KINDS)
    if digest(ctx.data)!=seed['sha256']:raise ValueError('ORIGINAL_SEED_CHANGED')
    rows=[]
    for number_id in registry.config['enabled_numbers']:
        number=int(number_id[2:])
        for rank,p in enumerate(choose_positions(positions,number,index)):
            rows.append(prepare_action(root,seed,ctx,p,number,rank,index,env,registry))
    out=root/'seed_candidates';out.mkdir(exist_ok=True)
    summary=dict(seed_id=seed['seed_id'],positions=len(positions),rejected_positions=reasons,native=native_summary(ctx),attempts=len(rows),
        valid=sum(r['status']=='VALID' for r in rows),results=rows)
    write(out/(seed['seed_id']+'.json'),summary)
    return dict(seed_id=seed['seed_id'],attempts=len(rows),valid=summary['valid'])


def build(root=BASE,workers=4,limit=None):
    root=Path(root);partition=read(root/'seed_pool_partition.json');seeds=partition['groups']['engineering']
    plan=dict(schema_version='stage7b-generation-plan-v1',partition_sha256=digest((root/'seed_pool_partition.json').read_bytes()),
        enabled_config_sha256=digest((root/'enabled_mr_registry.json').read_bytes()),positions_per_MR_per_seed=2,
        order='partition seed order, workbook MR order, rank0/1; non-main/offset inventory then fixed index+MR first and second differing function/type/operator',
        variants='depth=1+(MR+seed_index+rank)%3; wrapper=(MR+3*seed_index+rank)%5; old3 unchanged legal families',
        duplicate_rule='exact action identity and identical (S_SHA,MR,position,normalized semantic signature) dropped; cross-seed signatures retained and counted',
        compiler_boundary='P0 only during construction; save source-only P1/witness for proof replay, no P1 compiler invocation',
        smoke_selection='first valid per MR then earliest different seed per MR in frozen pool order; no diagnostic filtering',workers=workers)
    pp=root/'candidate_generation_plan.json'
    if pp.exists():
        saved=read(pp)
        compared=dict(saved);compared.pop('sampling_amendment',None);compared['smoke_selection']=plan['smoke_selection']
        if compared!=plan:raise ValueError('GENERATION_RULE_CHANGED')
        plan=saved
    if (root/'feature_predecision_boundary.json').exists():raise FileExistsError('CANDIDATE_POOL_ALREADY_FROZEN')
    write(pp,plan)
    if not (root/'integer_profile.json').exists():(root/'integer_profile.json').write_bytes((ROOT/'evidence/stage2g/integer_profile.json').read_bytes())
    jobs=[(str(root),seed,i) for i,seed in enumerate(seeds,1)][:limit]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,r in enumerate(pool.map(prepare_seed,jobs,chunksize=1),1):print(json.dumps(dict(progress=i,**r)),flush=True)
    if limit:return
    aggregate(root)


def aggregate(root=BASE):
    root=Path(root)
    if (root/'smoke_selection.json').exists() or (root/'integration_smoke').exists() or (root/'random_interface').exists() or (root/'linucb_interface').exists():raise ValueError('POOL_FEATURES_FROZEN_FOR_ONLINE_USE')
    partition=read(root/'seed_pool_partition.json');allrows=[];native=[]
    for s in partition['groups']['engineering']:
        r=read(root/'seed_candidates'/(s['seed_id']+'.json'));allrows.extend(r['results']);native.append(dict(seed_id=s['seed_id'],**r['native']))
    valid=[];duplicates=[];seen=set();aidset=set()
    for r in allrows:
        if r['status']!='VALID':continue
        a=r['action'];key=(r['s_sha256'],a['mr_id'],a['position_id'],a['semantic_context_signature'])
        if key in seen or a['action_id'] in aidset:duplicates.append(dict(action_id=a['action_id'],reason='exact_action_or_semantic_position_duplicate'));continue
        seen.add(key);aidset.add(a['action_id']);valid.append(r)
    records=[];frows=[];fact_corrections=[]
    for r in valid:
        a=CandidateAction(**r['action']);record=dict(candidate_id=a.action_id,seed_id=a.seed_id,P0_id=a.p0_id,mr_id=a.mr_id,position_id=a.position_id,
            enrichment_family=a.enrichment_family,semantic_context_signature=a.semantic_context_signature,directory=r['directory'],p0_file=a.p0_file,
            mr_number=r['mr_number'],s_sha256=r['s_sha256'],source_kind=r['source_kind'],semantic_variant=r['semantic_variant'],original_AST_position=r['original_AST_position'],
            P0_mutation_target=r['P0_mutation_target'],oracle_reference=r['oracle_reference'],oracle_sha256=r['oracle_sha256'],dependency_reference=r['dependency_reference'],
            preconditions=r['preconditions'],p0_normalized_sha256=r['p0_normalized_sha256'])
        records.append(record)
        if int(r['mr_number'][2:])<=3:
            for field in ('related_declarations','related_reference_edges'):
                if r['facts_row']['facts'].get(field) is not None:fact_corrections.append(dict(action_id=a.action_id,field=field,provisional_value=r['facts_row']['facts'][field],final_value=None,reason='legacy proof-wide count not extracted; preserve missingness instead of using an estimate'))
            r['facts_row']['facts']['related_declarations']=None
            r['facts_row']['facts']['related_reference_edges']=None
        if int(r['mr_number'][2:])>3:
            proof_ast=read(r['oracle_reference'])['proof']['p0_ast']
            flags=dependency_flags(proof_ast,r['facts_row']['facts']['core_flow'])
        else:flags=dict(control_dependency=False)
        for field,value in flags.items():
            old=r['facts_row']['facts'].get(field)
            if old!=value:fact_corrections.append(dict(action_id=a.action_id,field=field,provisional_value=old,final_value=value,reason='AST-backed input-dependent runtime control is separated from generic/static type selection'))
            r['facts_row']['facts'][field]=value
        frows.append(r['facts_row'])
    pool=dict(schema_version='stage7b-candidate-pool-v1',valid_candidates=records,excluded_duplicates=duplicates,
        enabled_registry_reference=str((root/'enabled_mr_registry.json').resolve()),seed_partition_reference=str((root/'seed_pool_partition.json').resolve()),
        generation_plan_sha256=digest((root/'candidate_generation_plan.json').read_bytes()),P1_full_pool_compilation=False)
    write(root/'candidate_pool.json',pool)
    schema=fit_schema(frows);write(root/'feature_schema.json',schema)
    for r in frows:r['vector']=encode(r['facts'],schema)
    (root/'feature_vectors.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in frows))
    write(root/'feature_analysis.json',analyze(frows,schema));write(root/'feature_fact_corrections.json',fact_corrections)
    counts=Counter(r['mr_number'] for r in valid);sig=Counter(r['action']['semantic_context_signature'] for r in valid)
    stats=dict(attempted=len(allrows),valid_actions=len(valid),duplicate_actions=len(duplicates),failures=dict(Counter(r.get('failure') for r in allrows if r['status']!='VALID')),
        by_mr=dict(sorted(counts.items())),native=0,enriched=len(valid),original_seeds=len({r['seed_id'] for r in valid}),
        distinct_semantic_signatures=len(sig),semantic_signature_duplicate_excess=sum(n-1 for n in sig.values()),
        distinct_normalized_P0=len({r['p0_normalized_sha256'] for r in valid}),distinct_P0_sha=len({r['p0_sha256'] for r in valid}),
        structure_families=dict(Counter(r['action']['enrichment_family'] for r in valid)),P1_compilations_during_generation=0)
    write(root/'candidate_pool_statistics.json',stats);write(root/'native_candidate_summary.json',dict(valid=0,engineering_seeds=native))
    write(root/'mr_applicability_summary.json',dict(by_mr=[dict(number=m,attempts=sum(r['mr_number']==m for r in allrows),valid=counts[m],failures=[r.get('failure') for r in allrows if r['mr_number']==m and r['status']!='VALID']) for m in read(root/'enabled_mr_registry.json')['enabled_numbers']]))
    write(root/'enrichment_summary.json',dict(valid=len(valid),failures=[{k:r.get(k) for k in ('mr_number','seed_id','variant_rank','failure')} for r in allrows if r['status']!='VALID'],all_original_reads_proved=True,whole_program_equivalence_proved=False))
    write(root/'semantic_structure_analysis.json',dict(unique_signatures=len(sig),families=stats['structure_families'],
        raw_fact_distributions={k:dict(Counter(json.dumps(r['facts'][k]) for r in frows)) for k in ('input_kind','expression_kind','operator_group','function_role','wrapper','call_type_depth','record_depth','core_flow','constraint_relation')},
        within_mr=read(root/'feature_analysis.json')['by_mr'],same_signature_across_seeds_not_new_mechanisms=True,
        independent_competing_causes=0,note='MR59 has two rules with one changed declaration, not two independent causes; repeated wrappers do not multiply root causes'))
    write(root/'feature_predecision_boundary.json',dict(completed_ns=time.time_ns(),created_ns=time.time_ns(),pool_sha256=digest((root/'candidate_pool.json').read_bytes()),
        schema_sha256=digest((root/'feature_schema.json').read_bytes()),vectors_sha256=digest((root/'feature_vectors.jsonl').read_bytes()),
        plan_sha256=digest((root/'candidate_generation_plan.json').read_bytes()),all_features_before_P1_online=True))
    print(json.dumps(dict(actions=len(valid),dimension=schema['dimension'],failures=len(allrows)-len(valid))),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);p.add_argument('--limit',type=int);p.add_argument('--aggregate',action='store_true');a=p.parse_args()
    aggregate() if a.aggregate else build(workers=a.workers,limit=a.limit)
