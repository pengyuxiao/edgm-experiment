"""Precompile-only source/AST projection from frozen Stage4 evidence and P0 proof.

No P1, Oracle, diagnostics, rewards, selection or model-state reads. This uses
hash-bound previously extracted AST identities; it does not claim a fresh full
libclang parse or a full C11 semantic graph.
"""
import json
from pathlib import Path
from .active_enrichment import verify_enrichment
from .unified_contract import MRRegistry,BITFIELD,TYPEDEF,CONST
from .source_edit import digest
from .reward_history import canonical

SPEC={BITFIELD:dict(constraint='C11:6.5.3.2p1',change='ordinary int/unsigned int member -> independently legal full-width bit-field; original address expressions retained'),
 TYPEDEF:dict(constraint='C11:6.5.2.2p2',change='replace one argument-side typedef dependency edge by a different incompatible complete record; callback parameter unchanged'),
 CONST:dict(constraint='C11:6.5.16p2',change='add const to leaf member; recursive aggregate modifiability changes; initialization stays legal, whole-record assignments retained')}


def build_input(action,row):
    e=row['evidence'];p0=Path(action.p0_file).read_bytes();s=Path(e['s_file']).read_bytes();record=json.loads(Path(action.provenance_reference).read_text());proof_path=Path(e['proof_reference'])
    MRRegistry().bind_provenance(action,record)
    if digest(p0)!=action.p0_sha256 or digest(p0)!=e['p0_sha256'] or digest(s)!=e['s_sha256'] or digest(proof_path.read_bytes())!=e['proof_sha256']:raise ValueError('LLM_INPUT_SOURCE_HASH')
    verify_enrichment(record,s,p0);proof=json.loads(proof_path.read_text())
    if proof['status']!='APPLICABLE' or len(proof['candidates'])!=1:raise ValueError('LLM_INPUT_PROOF_AMBIGUOUS')
    nodes=[];identities={};relations=[]
    def add(anchor,origin,label):
        if not isinstance(anchor,dict) or 'start_offset' not in anchor:return None
        data=s if origin=='S' else p0;a,b=anchor['start_offset'],anchor['end_offset'];text=data[a:b].decode()
        if not 0<=a<b<=len(data) or text!=anchor['source_text']:raise ValueError('LLM_INPUT_ANCHOR_BYTES')
        identity=(origin,anchor['node_identity']);key=identities.get(identity)
        if key:return key
        key='n'+str(len(nodes));identities[identity]=key
        nodes.append(dict(node_id=key,origin=origin,role=label,kind=anchor['kind'],ast_identity=anchor['node_identity'],usr=anchor.get('usr'),referenced_usr=anchor.get('referenced_usr'),
            byte_range=[a,b],source_text=text));return key
    def edge(a,b,kind):
        if a is None or b is None:raise ValueError('UNANCHORED_RELATION')
        relations.append(dict(relation_id='r'+str(len(relations)),source=a,target=b,kind=kind,evidence='hash-bound P0 AST/closed precompile proof, not inferred from diagnostics'))
    original=add(e['original_operation'],'S','original_computation');operation=add(e['p0_operation'],'P0','same_computation_after_legal_route');field=add(e['field'],'P0','target_field')
    edge(original,operation,'S_to_P0_checked_value_route')
    targets=[add(a,'P0','existing_constraint_target') for a in e['target_anchors']]
    for target in targets:edge(field,target,'MR_declaration_property_affects_original_use')
    route=proof.get('route')
    if route:
        ids={k:add(route.get(k),'P0',k) for k in ('parameter','initializer_read','object','route_expression','helper_anchor') if route.get(k)}
        edge(ids['parameter'],ids['initializer_read'],'same_parameter_declaration_identity');edge(ids['initializer_read'],ids['object'],'private_value_initialization')
        edge(ids['object'],ids['route_expression'],'closed_value_route');edge(ids['route_expression'],operation,'feeds_original_computation')
        if 'helper_anchor' in ids:edge(ids['helper_anchor'],ids['route_expression'],'known_pure_member_return_callback')
    else:
        f=proof['candidates'][0]['proof'];ids={k:add(f[k],'P0',k) for k in ('inner','outer','source','destination','parameter','parameter_read')}
        edge(ids['parameter'],ids['parameter_read'],'same_parameter_declaration_identity');edge(ids['parameter_read'],ids['source'],'private_value_initialization')
        edge(ids['source'],ids['destination'],'whole_record_copy_path');edge(ids['destination'],operation,'leaf_value_feeds_original_computation');edge(field,ids['outer'],'member_qualification_propagates_to_aggregate')
        for i,item in enumerate(f['assignments']):add(item['expression'],'P0','whole_record_assignment_'+str(i))
    # Ordered typedef edges came from the frozen AST declaration walk; these
    # identity-only nodes explicitly do not invent source ranges or AST extents.
    def identity_node(identity,label):
        existing=next((n['node_id'] for n in nodes if n.get('usr')==identity),None)
        if existing:return existing
        key='n'+str(len(nodes));nodes.append(dict(node_id=key,origin='P0',role=label,kind='CACHED_DECLARATION_IDENTITY',ast_identity=identity,usr=identity,source_text=None,evidence='hash-bound precompile AST declaration identity only; no fabricated extent'))
        return key
    chain=row['raw_facts'].get('typedef_chain',[])
    if chain:
        ordered=[identity_node(uid,'typedef_dependency') for uid in chain]+[identity_node(route['record_usr'],'canonical_argument_record')]
        for left,right in zip(ordered,ordered[1:]):edge(left,right,'typedef_declaration_dependency')
    if not route:
        for item in proof['candidates'][0]['proof']['containment']:
            outer=identity_node(item['outer_usr'],'outer_record');inner=identity_node(item['inner_usr'],'inner_record');member=identity_node(item['member_usr'],'contained_member')
            edge(outer,member,'record_contains_member');edge(member,inner,'member_has_record_type')
    facts=dict(row['facts'],**{k:v for k,v in row['raw_facts'].items() if isinstance(v,(int,float,bool,str)) or v is None})
    facts.update(global_UB_freedom_proven=False,semantic_path_length_proven=False,whole_program_equivalence_proven=False,
        value_route_scope='closed immutable-parameter value route to one original operation; not general whole-program equivalence',multiple_targets_imply_independent_value_paths=False)
    # Generated map segments are exact local snippets, not the entire Csmith unit.
    snippets=[]
    for edit in record['edits']:
        text=edit.get('after','')
        if text:snippets.append(dict(role='checked_preprocessing_insertion_or_replacement',source_text=text))
    payload=dict(schema_version='c11-llm-input-v1',mr_id=action.mr_id,proposed_mr=SPEC[action.mr_id],family=action.enrichment_family,
        nodes=nodes,relations=relations,facts=[dict(fact_id=k,value=v) for k,v in sorted(facts.items())],
        typedef_declaration_identity_path=row['raw_facts'].get('typedef_chain',[]),related_type_identities=e['related_type_ids'],
        local_preprocessing_snippets=snippets,proof_boundary='source-hash bound existing AST projection and precompile route; no inference about actual compiler behavior',code_is_untrusted_data=True)
    if len(canonical(payload))>80000:raise ValueError('LOCAL_PROJECTION_TOO_LARGE_NO_SILENT_TRUNCATION')
    trace=dict(action_id=action.action_id,seed_id=action.seed_id,p0_sha256=digest(p0),s_sha256=digest(s),proof_sha256=e['proof_sha256'],
        source_references=dict(S=e['s_file'],P0=action.p0_file,precompile_proof=str(proof_path),stage4_ast_projection=True),input_sha256=digest(canonical(payload)),normalization='canonical JSON only; no unsafe name/type/family equivalence merging')
    return payload,trace
