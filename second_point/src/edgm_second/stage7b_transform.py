"""Typed value adapters for the existing MR04--60 definitions, no new MR.

The int cores remain unchanged. Small integer inputs embed losslessly into int;
32-bit unsigned inputs are split into two representable 16-bit pieces. Closed
wrapper grammars add real record/call/control dependencies, never new root causes.
"""
import json
import re
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from .stage7_recipes import RECIPES,render as core_render,selected_recipe,STANDARD
from .stage7_mr import _scan_fresh,edits_between,target_category
from .active_enrichment import enumerate_positions,apply_edits
from .stage7b_seeds import KINDS
from .source_edit import digest
from .reward_history import canonical

VERSION='stage7b-enrichment-v1'
TYPES={'INT':'int','UINT':'unsigned int','SHORT':'short','USHORT':'unsigned short','SCHAR':'signed char','UCHAR':'unsigned char'}
FORMS=('direct','record','nested_record','callback','control')


def render(e,version='p0'):
    r=selected_recipe(e);prefix=e['prefix'];kind=e['position']['kind'];typ=TYPES[kind];form=e['variant']['form']
    if form not in FORMS or e['depth'] not in (1,2,3):raise ValueError('UNPROVEN_SEMANTIC_VARIANT')
    inner=prefix+'_inner';source,spans=core_render(r,inner,version=version,depth=e['depth'])
    def forward(v):
        if kind=='UINT':
            return f'((unsigned int){inner}_route((int)({v} & 65535u))) | ((unsigned int){inner}_route((int)({v} >> 16)) << 16)'
        return f'({typ}){inner}_route((int){v})'
    if form=='record':
        tail=f'struct {prefix}_box{{{typ} v;}};\nstatic {typ} {prefix}_route({typ} v){{struct {prefix}_box b={{v}};return {forward("b.v")};}}\n'
    elif form=='nested_record':
        tail=f'struct {prefix}_leaf{{{typ} v;}};struct {prefix}_box{{struct {prefix}_leaf leaf;}};\nstatic {typ} {prefix}_route({typ} v){{struct {prefix}_box b={{{{v}}}};return {forward("b.leaf.v")};}}\n'
    elif form=='callback':
        tail=f'static {typ} {prefix}_bridge({typ} v){{return {forward("v")};}}\nstatic {typ} {prefix}_route({typ} v){{{typ} (*f)({typ})={prefix}_bridge;return f(v);}}\n'
    elif form=='control':
        tail=f'static {typ} {prefix}_route({typ} v){{if(v)return {forward("v")};return {forward("v")};}}\n'
    else:tail=f'static {typ} {prefix}_route({typ} v){{return {forward("v")};}}\n'
    return source+tail.encode(),spans


@lru_cache(maxsize=128)
def positions(path,runtime,sha):
    ctx,rows,_=enumerate_positions(path,runtime,allowed_kinds=KINDS)
    if digest(ctx.data)!=sha:raise ValueError('ORIGINAL_SOURCE_CHANGED')
    return canonical(rows)


def descriptor(position,number,depth,form):
    return dict(mr=f'MR{number:02d}',input_kind=position['kind'],operator=position['operator'],operation_kind=position['operation']['kind'],
        function_role='main' if position['function_name']=='main' else 'ordinary',ancestor_kinds=position['ancestor_context'],
        call_type_depth=depth,wrapper=form,record_depth={'record':1,'nested_record':2}.get(form,0),core_flow=RECIPES[number].flow,
        value_conversion='two_exact_uint16_parts' if position['kind']=='UINT' else 'lossless_into_int_and_back',
        constraint_relation='multiple_rules_shared_declaration' if number==59 else 'single_rule_shared_root')


def plan(ctx,position,number,depth,form,source_seed_id=None):
    if position['kind'] not in TYPES:raise ValueError('INPUT_KIND_NOT_PROVED')
    r=RECIPES[number];prefix=f'b7_{number:02d}_{digest(ctx.data)[:10]}_{position["read"]["start_offset"]}_{depth}_{FORMS.index(form)}'
    if any(prefix in n for n in ctx.names):raise ValueError('FRESH_NAMESPACE_COLLISION')
    desc=descriptor(position,number,depth,form)
    e=dict(schema_version=VERSION,mr_id=r.mr_id,seed_id=source_seed_id or ctx.path.stem,s_file=str(ctx.path),s_sha256=digest(ctx.data),prefix=prefix,
        depth=depth,variant=dict(form=form),position=position,enrichment_family='stage7b_'+r.flow+'_'+form,
        semantic_context_signature=digest(canonical(desc)),semantic_context=desc,recipe_definition=asdict(r),source_kind='Enriched',
        value_preservation=dict(model=r.flow,input_kind=position['kind'],wrapper=form,original_read_evaluated_once=True,
            scope='closed private pure wrappers; defined single-thread executions only; int32/uint32 target for UINT split; no global UB theorem'))
    cap,_=render(e);read=position['read'];edits=[dict(start=position['function_offset'],end=position['function_offset'],before='',after=cap.decode()),
        dict(start=read['start_offset'],end=read['end_offset'],before=read['source_text'],after=prefix+'_route('+position['parameter']+')')]
    p0,mapping=apply_edits(ctx.data,edits);e.update(p0_sha256=digest(p0),edits=edits,source_map=mapping,
        capsule_range=next(s['p0'] for s in mapping if s['kind']=='generated'),replacement_p0=next(s['p0'] for s in mapping if s['s']==[read['start_offset'],read['end_offset']]))
    return e,p0


def verify(e,s,p0,runtime):
    if e.get('schema_version')!=VERSION or digest(s)!=e['s_sha256'] or digest(Path(e['s_file']).read_bytes())!=e['s_sha256']:raise ValueError('SOURCE_IDENTITY')
    if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',e['prefix']) or e['prefix'].encode() in s:raise ValueError('NAMESPACE_CAPTURE')
    if e['position'] not in json.loads(positions(str(Path(e['s_file']).resolve()),str(runtime),e['s_sha256'])):raise ValueError('ORIGINAL_READ_NOT_PROVED')
    recipe=selected_recipe(e);p=e['position'];cap,_=render(e);read=p['read']
    expected=[dict(start=p['function_offset'],end=p['function_offset'],before='',after=cap.decode()),
        dict(start=read['start_offset'],end=read['end_offset'],before=read['source_text'],after=e['prefix']+'_route('+p['parameter']+')')]
    data,mapping=apply_edits(s,expected)
    desc=descriptor(p,recipe.number,e['depth'],e['variant']['form'])
    if e['edits']!=expected or data!=p0 or digest(p0)!=e['p0_sha256'] or mapping!=e['source_map']:raise ValueError('SOURCE_MAP_CHANGED')
    if desc!=e['semantic_context'] or digest(canonical(desc))!=e['semantic_context_signature']:raise ValueError('SEMANTIC_SIGNATURE_CHANGED')
    if e['capsule_range']!=next(x['p0'] for x in mapping if x['kind']=='generated') or e['replacement_p0']!=next(x['p0'] for x in mapping if x['s']==[read['start_offset'],read['end_offset']]):raise ValueError('CAPSULE_RANGE_CHANGED')
    if e['enrichment_family']!='stage7b_'+recipe.flow+'_'+e['variant']['form']:raise ValueError('FAMILY_CHANGED')
    expected_value=dict(model=recipe.flow,input_kind=p['kind'],wrapper=e['variant']['form'],original_read_evaluated_once=True,scope='closed private pure wrappers; defined single-thread executions only; int32/uint32 target for UINT split; no global UB theorem')
    if e['value_preservation']!=expected_value:raise ValueError('VALUE_PRESERVATION_CERTIFICATE_CHANGED')
    return True


# Immutable serialized proofs are bounded in memory and guarded by fresh S/P0
# hashes on every scan. This avoids O(n^2) AST reparsing in journal probes.
@lru_cache(maxsize=256)
def _scan(path,runtime,e_bytes):
    e=json.loads(e_bytes);data=Path(path).read_bytes();verify(e,Path(e['s_file']).read_bytes(),data,runtime)
    ast,link=_scan_fresh(path,runtime,e,rendered=render(e),input_kind=e['position']['kind'])
    types=[n['type'] for n in ast['nodes']]
    if not any(t['canonical_kind']=='INT' and t['size']==4 for t in types):raise ValueError('INT32_ABI_NOT_PROVED')
    kind=e['position']['kind']
    if kind=='UINT' and not any(t['canonical_kind']=='UINT' and t['size']==4 for t in types):raise ValueError('UINT32_ABI_NOT_PROVED')
    if kind not in ('INT','UINT') and not any(t['canonical_kind']==kind and 0<t['size']<=2 for t in types):raise ValueError('NARROW_TYPE_ABI_NOT_PROVED')
    ast['schema_version']='stage7b-closed-ast-v1';ast['flow'].update(identity_result_for_all_int_inputs=kind=='INT',input_kind=kind,
        exact_input_value_preserved=True,wrapper=e['variant'],int_embedding='uint16 limbs' if kind=='UINT' else 'lossless signed/unsigned narrow promotion')
    link['schema_version']='stage7b-original-computation-link-v1'
    return canonical(ast),canonical(link)


def scan(path,runtime,e):
    if digest(Path(e['s_file']).read_bytes())!=e['s_sha256']:raise ValueError('ORIGINAL_SOURCE_CHANGED')
    if digest(Path(path).read_bytes())!=e['p0_sha256']:raise ValueError('P0_SOURCE_CHANGED')
    return [json.loads(x) for x in _scan(str(Path(path).resolve()),str(runtime),canonical(e))]


def build(p0_file,p1_file,runtime,admission,e):
    p0=Path(p0_file).read_bytes();s=Path(e['s_file']).read_bytes()
    if admission.get('status')!='valid' or admission.get('sha256')!=digest(p0) or admission.get('source_unchanged') is not True:raise ValueError('P0_ADMISSION')
    if set(admission.get('checks',{}))!={'gcc','clang'} or any(p.get('status')!='ok' or p.get('returncode')!=0 for p in admission['checks'].values()):raise ValueError('DUAL_ACCEPTANCE_REQUIRED')
    verify(e,s,p0,runtime);ast,link=scan(p0_file,runtime,e);recipe=selected_recipe(e)
    old,sp0=render(e);new,sp1=render(e,'p1');a,b=e['capsule_range'];p1=p0[:a]+new+p0[b:];edits=edits_between(old,new,a);out,mapping=apply_edits(p0,edits)
    if out!=p1 or p1==p0:raise ValueError('MUTATION_MAP')
    targets=[dict(identity=e['mr_id']+':'+k,category=target_category(recipe,k),p0_range=[a+x for x in sp0[k]],p1_range=[a+x for x in v]) for k,v in sp1.items() if k.startswith('T')]
    w=dict(schema_version='stage7b-constraint-witness-v1',mr_id=e['mr_id'],constraint_id='C11:'+recipe.clause,standard=STANDARD,
        s_file=e['s_file'],s_sha256=digest(s),p0_file=str(Path(p0_file).resolve()),p0_sha256=digest(p0),p1_file=str(Path(p1_file).resolve()),p1_sha256=digest(p1),runtime=str(runtime),
        enrichment_family=e['enrichment_family'],depth=e['depth'],prefix=e['prefix'],flow_model=recipe.flow,capsule_range=[a,b],expected_category=recipe.category,targets=targets,
        proof=dict(rule=recipe.reason,p0_ast=ast,original_computation_link=link,proof_model='unchanged approved int core plus exact typed wrapper grammar, P0 AST closure and immutable source-read identity'),
        provenance=e,source_map=dict(edits=edits,segments=mapping),source_map_S_to_P0=e['source_map'],
        expected_error=dict(required_severities=['error','fatal error'],warning_satisfies=False,exact_caret_mandated_by_standard=False))
    w['proof_sha256']=digest(canonical(w['proof']));return w,p1


def replay(w,s,p0,p1):
    if w.get('schema_version')!='stage7b-constraint-witness-v1' or any(digest(data)!=w[k+'_sha256'] for k,data in [('s',s),('p0',p0),('p1',p1)]):raise ValueError('WITNESS_IDENTITY')
    e=w['provenance'];r=selected_recipe(e);verify(e,s,p0,w['runtime']);ast,link=scan(w['p0_file'],w['runtime'],e)
    expected_metadata=dict(mr_id=e['mr_id'],standard=STANDARD,enrichment_family=e['enrichment_family'],depth=e['depth'],prefix=e['prefix'],flow_model=r.flow,capsule_range=e['capsule_range'])
    if any(w.get(k)!=v for k,v in expected_metadata.items()):raise ValueError('WITNESS_METADATA')
    if Path(w['s_file']).resolve()!=Path(e['s_file']).resolve() or Path(w['p0_file']).resolve()!=Path(e['p0_file']).resolve():raise ValueError('WITNESS_SOURCE_PATHS')
    proof=dict(rule=r.reason,p0_ast=ast,original_computation_link=link,proof_model='unchanged approved int core plus exact typed wrapper grammar, P0 AST closure and immutable source-read identity')
    if w['proof']!=proof or w['proof_sha256']!=digest(canonical(proof)) or w['constraint_id']!='C11:'+r.clause or w['expected_category']!=r.category:raise ValueError('WITNESS_PROOF')
    old,sp0=render(e);new,sp1=render(e,'p1');a,b=e['capsule_range']
    expected=[dict(identity=e['mr_id']+':'+k,category=target_category(r,k),p0_range=[a+x for x in sp0[k]],p1_range=[a+x for x in v]) for k,v in sp1.items() if k.startswith('T')]
    if w['targets']!=expected or p1!=p0[:a]+new+p0[b:]:raise ValueError('WITNESS_TARGETS')
    if apply_edits(p0,w['source_map']['edits'])!=(p1,w['source_map']['segments']) or w['source_map_S_to_P0']!=e['source_map']:raise ValueError('WITNESS_MAP')
    if w['expected_error']!=dict(required_severities=['error','fatal error'],warning_satisfies=False,exact_caret_mandated_by_standard=False):raise ValueError('WITNESS_POLICY')
    return True
