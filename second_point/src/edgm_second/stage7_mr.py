"""Opt-in closed-capsule MR adapter, source transport and precompile witness.

The proof model is source-grammar restricted and grounded in the legal P0 AST.
It is not a general C11 verifier and does not parse P1 diagnostics to build truth.
"""
from pathlib import Path
import difflib
import json
from functools import lru_cache
from .stage7_recipes import RECIPES,render,STANDARD,selected_recipe
from .seed_enrichment import Context,K,T
from .semantic_profile import usr
from .source_edit import digest,anchor
from .active_enrichment import apply_edits,enumerate_positions
from .reward_history import canonical

IDS=tuple(f'MR{i:02d}' for i in range(4,61))


@lru_cache(maxsize=4)
def _positions(source,runtime,sha):
    ctx,positions,_=enumerate_positions(source,runtime)
    if digest(ctx.data)!=sha:raise ValueError('ORIGINAL_SOURCE_CHANGED_DURING_PARSE')
    return canonical([p for p in positions if p['kind']=='INT'])


def verify_enrichment(e,s,p0,runtime):
    """Verify the actual immutable source read and exactly two permitted edits."""
    import re
    if digest(s)!=e['s_sha256'] or digest(Path(e['s_file']).read_bytes())!=e['s_sha256']:raise ValueError('ORIGINAL_SOURCE_CHANGED')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',e['prefix']) or e['prefix'].encode() in s:raise ValueError('CAPSULE_NAMESPACE_CAPTURE')
    choices=json.loads(_positions(str(Path(e['s_file']).resolve()),str(runtime),e['s_sha256']))
    if e['position'] not in choices:raise ValueError('ORIGINAL_READ_NOT_IN_PROVED_INT_POSITIONS')
    recipe=selected_recipe(e);capsule,_=render(recipe,e['prefix'],depth=e['depth']);pos=e['position'];read=pos['read']
    expected=[dict(start=pos['function_offset'],end=pos['function_offset'],before='',after=capsule.decode()),
              dict(start=read['start_offset'],end=read['end_offset'],before=read['source_text'],after=e['prefix']+'_route('+pos['parameter']+')')]
    if e['edits']!=expected:raise ValueError('UNAUTHORIZED_ENRICHMENT_EDIT')
    actual,mapping=apply_edits(s,expected)
    cap=next(x for x in mapping if x['kind']=='generated')['p0']
    replaced=next(x for x in mapping if x['s']==[read['start_offset'],read['end_offset']])['p0']
    signature=digest(canonical(dict(mr=recipe.mr_id,flow=recipe.flow,depth=e['depth'],operator=pos['operator'],function_role='main' if pos['function_name']=='main' else 'ordinary')))
    if actual!=p0 or mapping!=e['source_map'] or cap!=e['capsule_range'] or replaced!=e['replacement_p0']:raise ValueError('ENRICHMENT_MAPPING_CHANGED')
    if e['semantic_context_signature']!=signature or e['enrichment_family']!='stage7a_'+recipe.flow:raise ValueError('SEMANTIC_CONTEXT_IDENTITY_CHANGED')
    return True


def edits_between(before,after,base=0):
    return [dict(start=base+a,end=base+b,before=before[a:b].decode(),after=after[c:d].decode())
            for tag,a,b,c,d in difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes() if tag!='equal']


def type_fact(t):
    c=t.get_canonical();info=dict(kind=t.kind.name,canonical_kind=c.kind.name,spelling=t.spelling,canonical=c.spelling,
                                 size=c.get_size(),alignment=c.get_align(),const=c.is_const_qualified(),volatile=c.is_volatile_qualified())
    if c.kind in (T.CONSTANTARRAY,T.INCOMPLETEARRAY,T.VARIABLEARRAY):info['array_length']=c.get_array_size()
    if c.kind==T.POINTER:info['pointee_kind']=c.get_pointee().get_canonical().kind.name
    return info


def _scan_fresh(path,runtime,e,*,rendered=None,input_kind='INT'):
    if e['mr_id'] not in IDS:raise ValueError('UNKNOWN_STAGE7_MR')
    recipe=selected_recipe(e);capsule,spans=rendered if rendered is not None else render(recipe,e['prefix'],depth=e['depth'])
    ctx=Context(path,runtime);a,b=e['capsule_range']
    if ctx.data[a:b]!=capsule or digest(ctx.data)!=e['p0_sha256']:raise ValueError('CAPSULE_OR_P0_HASH_CHANGED')
    if any(a<y and x<b for x,y in ctx.macros):raise ValueError('CAPSULE_MACRO_EXPANSION')
    if e['depth'] not in (1,2,3):raise ValueError('UNPROVEN_CALL_DEPTH')
    ca,cb=(a+x for x in spans['C']);semantic_end=cb
    while semantic_end>ca and ctx.data[semantic_end-1:semantic_end] in (b';',b' ',b'\n'):semantic_end-=1
    declarations=[i for i,n in enumerate(ctx.nodes) if n.kind.is_declaration() and a<=n.extent.start.offset<=ca
                  and semantic_end<=n.extent.end.offset<=b and n.kind!=K.FUNCTION_DECL]
    if not declarations:raise ValueError('CHANGED_DECLARATION_NOT_AST_RESOLVED')
    stable=[i for i in declarations if usr(ctx.nodes[i]) and ctx.clean(i)]
    if not stable:raise ValueError('UNSTABLE_CHANGED_DECLARATION')
    root=min(stable,key=lambda i:ctx.nodes[i].extent.end.offset-ctx.nodes[i].extent.start.offset)
    nodes=[];edges=[];index={}
    for i,n in enumerate(ctx.nodes):
        if n.kind==K.TRANSLATION_UNIT or not a<=n.extent.start.offset<b:continue
        j=len(nodes);index[i]=j
        fact=dict(index=j,anchor=ctx.anchor(i),type=type_fact(n.type),ast_parent=ctx.parents[i],
                  declaration_usr=usr(n) if n.kind.is_declaration() else None,referenced_usr=usr(n.referenced))
        if n.kind==K.ENUM_CONSTANT_DECL:fact['enum_value']=n.enum_value
        if n.kind==K.FIELD_DECL:fact['bitfield_width']=n.get_bitfield_width() if n.is_bitfield() else None
        nodes.append(fact)
    declared={n['declaration_usr'] for n in nodes if n['declaration_usr']}
    for i,j in index.items():
        parent=ctx.parents[i]
        if parent in index:edges.append(dict(kind='AST_PARENT',source=index[parent],target=j))
        ref=usr(ctx.nodes[i].referenced)
        if ref:edges.append(dict(kind='REFERENCES_DECLARATION_IDENTITY',declaration_usr=ref,target=j))
    outward=[]
    for identity in declared:
        for i in ctx.refs[identity]:
            if i not in index:outward.append(ctx.anchor(i))
    # Exactly one read was replaced by one call; lookup is physical AST identity,
    # never a fixed field/typedef name. This also closes all outward fresh uses.
    integration=e['replacement_p0'];calls=[i for i,n in enumerate(ctx.nodes) if n.kind==K.CALL_EXPR
        and n.extent.start.offset==integration[0] and n.extent.end.offset==integration[1]]
    if len(calls)!=1:raise ValueError('ORIGINAL_COMPUTATION_CALL_NOT_AST_RESOLVED')
    call=calls[0];callee=ctx.nodes[call].referenced
    if not callee or usr(callee) not in declared:raise ValueError('ROUTE_IDENTITY_NOT_CONNECTED')
    if any(not integration[0]<=x['start_offset']<x['end_offset']<=integration[1] for x in outward):raise ValueError('UNCONTROLLED_EXTERNAL_CAPSULE_USE')
    refs=[i for i in ctx.children[call] if ctx.nodes[i].kind==K.DECL_REF_EXPR]
    stack=list(ctx.children[call]);argrefs=[]
    while stack:
        i=stack.pop();n=ctx.nodes[i]
        if n.kind==K.DECL_REF_EXPR and n.referenced and n.referenced.kind==K.PARM_DECL:argrefs.append(i)
        stack.extend(ctx.children[i])
    if len(argrefs)!=1 or ctx.nodes[argrefs[0]].type.get_canonical().kind.name!=input_kind:raise ValueError('ORIGINAL_INT_PARAMETER_IDENTITY_LOST')
    if ctx.nodes[call].type.get_canonical().kind.name!=input_kind:raise ValueError('ROUTE_RETURN_NOT_INT')
    original=e['position']['operation']
    def mapped(off):
        for seg in e['source_map']:
            if seg['kind']=='identity' and seg['s'][0]<=off<=seg['s'][1]:return seg['p0'][0]+off-seg['s'][0]
            if seg['kind']=='replacement' and off==seg['s'][0]:return seg['p0'][0]
            if seg['kind']=='replacement' and off==seg['s'][1]:return seg['p0'][1]
        raise ValueError('ORIGINAL_OPERATION_BOUNDARY_NOT_TRANSPORTABLE')
    old_range=[original['start_offset'],original['end_offset']];new_range=[mapped(x) for x in old_range]
    parent=call;operation=None
    while parent>=0:
        n=ctx.nodes[parent]
        if n.kind.name==original['kind'] and [n.extent.start.offset,n.extent.end.offset]==new_range:
            operation=ctx.anchor(parent);break
        parent=ctx.parents[parent]
    if operation is None:raise ValueError('ORIGINAL_COMPUTATION_AST_NOT_PRESERVED')
    link=dict(schema_version='stage7a-original-computation-link-v1',s_sha256=e['s_sha256'],p0_sha256=digest(ctx.data),
              original_operation_S=original,actual_operation_P0=operation,actual_route_call=ctx.anchor(call),
              actual_input_read=ctx.anchor(argrefs[0]),relation='route call is an actual AST descendant feeding the source-transported original computation',
              source_map_reference='enrichment.json',no_full_program_value_flow_claim=True)
    # Every capsule syntax is closed over builtin C types and fresh declarations;
    # callbacks/initializers are in this same exact grammar. Snapshot all uses,
    # including unevaluated expressions and unselected generic associations.
    result=dict(schema_version='stage7a-closed-ast-v1',p0_sha256=digest(ctx.data),changed_declaration=ctx.anchor(root),
                changed_type=type_fact(ctx.nodes[root].type),capsule_range=[a,b],capsule_sha256=digest(capsule),nodes=nodes,edges=edges,
                target_spans={k:[a+x for x in v] for k,v in spans.items() if k.startswith('T')},
                outside_references=outward,original_call=ctx.anchor(call),original_parameter_read=ctx.anchor(argrefs[0]),
                original_parameter_usr=usr(ctx.nodes[argrefs[0]].referenced),
                closure='exact builtin/fresh-identity capsule grammar; all AST refs captured; no arbitrary native-C closure claim',
                flow=dict(model=recipe.flow,identity_result_for_all_int_inputs=True,call_depth=e['depth']+2,
                          scope='local int value preservation and no extra observable effects in the closed single-thread capsule; no global UB/equivalence theorem'))
    return result,link


@lru_cache(maxsize=8)
def _ast_cache(path,runtime,sha,certificate_bytes):
    value,link=_scan_fresh(path,runtime,json.loads(certificate_bytes))
    if value['p0_sha256']!=sha:raise ValueError('P0_CHANGED_DURING_AST_EXTRACTION')
    return canonical(value),canonical(link)


def scan(path,runtime,e):
    """Replay exact hash-bound P0 AST data; callers cannot mutate the cache."""
    path=str(Path(path).resolve());sha=digest(Path(path).read_bytes())
    if sha!=e['p0_sha256']:raise ValueError('P0_SOURCE_CHANGED')
    return json.loads(_ast_cache(path,str(runtime),sha,canonical(e))[0])


def computation_link(path,runtime,e):
    path=str(Path(path).resolve());sha=digest(Path(path).read_bytes())
    if sha!=e['p0_sha256']:raise ValueError('P0_SOURCE_CHANGED')
    return json.loads(_ast_cache(path,str(runtime),sha,canonical(e))[1])


def target_category(recipe,key):
    if recipe.number==59:return 'address_of_bitfield' if key=='T0' else 'sizeof_bitfield'
    return recipe.category


def make_view(w,p1):
    # The finite token-start set is built from semantic constraint-site syntax
    # before compiler invocation. Exact mismatches are retained, not +/-1 matched.
    import re
    targets=[];token=re.compile(rb'[A-Za-z_][A-Za-z_0-9]*|(?:[0-9]+[A-Za-z_0-9]*)|"(?:\\.|[^"\\])*"|==|!=|<=|>=|->|&&|\|\||\S')
    for spec in w['targets']:
        a,b=spec['p1_range'];identity=spec['identity'];anchors=[]
        for n,m in enumerate(token.finditer(p1[a:b])):
            offset=a+m.start();anchors.append(dict(role='constraint_token_'+str(n),**anchor(w['p1_file'],p1,offset,a,b,identity)))
        targets.append(dict(target_id=identity,category=spec['category'],anchors=anchors,
                            expression=dict(start_offset=a,end_offset=b)))
    contexts=[]
    for n in w['proof']['p0_ast']['nodes']:
        a=n['anchor'];text=a['source_text']
        if a['kind']=='FIELD_DECL' and n.get('bitfield_width') is not None and ':' in text:
            start=text.index(':')+1;role='bitfield_width'
        elif a['kind']=='CASE_STMT':
            # The first actual AST child is the case constant expression; this
            # avoids guessing from a ':' in a conditional/nested statement.
            children=[x['target'] for x in w['proof']['p0_ast']['edges'] if x['kind']=='AST_PARENT' and x['source']==n['index']]
            if not children:continue
            a=min((w['proof']['p0_ast']['nodes'][j]['anchor'] for j in children),key=lambda z:z['start_offset'])
            text=a['source_text'];start=0;role='case_label'
        else:continue
        positions=[]
        for m in token.finditer(text[start:].encode()):
            off=a['start_offset']+len(text[:start].encode())+m.start()
            for seg in w['source_map']['segments']:
                if seg['kind']=='identity' and seg['s'][0]<=off<seg['s'][1]:
                    positions.append(seg['p0'][0]+off-seg['s'][0]);break
        contexts.append(dict(role=role,declaration_usr=a['usr'],file=w['p1_file'],exact_offsets=positions))
    return dict(schema_version='oracle-view-v1',mr_id=w['mr_id'],constraint_id=w['constraint_id'],category=w['expected_category'],
                dependency_type=w['enrichment_family'],dependency_facts=dict(closed_grammar=True,recipe=w['mr_id'],depth=w['depth'],flow=w['flow_model']),
                targets=targets,p1_file=w['p1_file'],p1_sha256=w['p1_sha256'],identifiers={},diagnostic_rule_set='stage7a-c11-v1',diagnostic_contexts=contexts,
                standard_policy='C11 requires diagnostic, not these carets or error severity; finite token-start anchors are the stricter local experiment contract')


def build(p0_file,p1_file,runtime,admission,e):
    p0=Path(p0_file).read_bytes()
    if (admission.get('status')!='valid' or set(admission.get('checks',{}))!={'gcc','clang'}
        or any(c.get('returncode')!=0 or c.get('status')!='ok' for c in admission['checks'].values())):raise ValueError('P0_NOT_DUAL_ACCEPTED')
    if admission.get('sha256')!=digest(p0) or admission.get('source_unchanged') is not True:raise ValueError('P0_ADMISSION_HASH_MISMATCH')
    s=Path(e['s_file']).read_bytes()
    if digest(s)!=e['s_sha256']:raise ValueError('ORIGINAL_SEED_CHANGED')
    verify_enrichment(e,s,p0,runtime)
    recreated,mapping=apply_edits(s,e['edits'])
    if recreated!=p0 or mapping!=e['source_map']:raise ValueError('S_TO_P0_MAP_INVALID')
    ast=scan(p0_file,runtime,e);recipe=selected_recipe(e)
    old,sp0=render(recipe,e['prefix'],depth=e['depth']);new,sp1=render(recipe,e['prefix'],version='p1',depth=e['depth'])
    a,b=e['capsule_range'];p1=p0[:a]+new+p0[b:];edits=edits_between(old,new,a);rebuilt,pmap=apply_edits(p0,edits)
    if p1!=rebuilt or p1==p0:raise ValueError('P0_TO_P1_MAP_INVALID')
    targets=[dict(identity=e['mr_id']+':'+k,category=target_category(recipe,k),p0_range=[a+x for x in sp0[k]],
                  p1_range=[a+x for x in v]) for k,v in sp1.items() if k.startswith('T')]
    w=dict(schema_version='stage7a-constraint-witness-v1',mr_id=e['mr_id'],constraint_id='C11:'+recipe.clause,standard=STANDARD,
           s_file=e['s_file'],s_sha256=digest(s),p0_file=str(Path(p0_file).resolve()),p0_sha256=digest(p0),
           p1_file=str(Path(p1_file).resolve()),p1_sha256=digest(p1),runtime=str(runtime),
           enrichment_family=e['enrichment_family'],depth=e['depth'],prefix=e['prefix'],flow_model=recipe.flow,
           capsule_range=[a,b],expected_category=recipe.category,targets=targets,proof=dict(rule=recipe.reason,
           p0_ast=ast,proof_model='exact admitted C11 capsule grammar plus AST declaration/type/identity closure; no P1 AST or diagnostics'),
           provenance=e,source_map=dict(edits=edits,segments=pmap),source_map_S_to_P0=mapping,
           expected_error=dict(required_severities=['error','fatal error'],warning_satisfies=False,exact_caret_mandated_by_standard=False))
    w['proof_sha256']=digest(canonical(w['proof']))
    return w,p1


def replay(w,s,p0,p1):
    if w.get('schema_version')!='stage7a-constraint-witness-v1' or w['mr_id'] not in IDS:raise ValueError('WRONG_STAGE7_WITNESS')
    if any(digest(data)!=w[key+'_sha256'] for key,data in [('s',s),('p0',p0),('p1',p1)]):raise ValueError('WITNESS_SOURCE_CHANGED')
    e=w['provenance'];r=selected_recipe(e)
    verify_enrichment(e,s,p0,w['runtime'])
    if w['constraint_id']!='C11:'+r.clause or w['expected_category']!=r.category or w['proof']['rule']!=r.reason:raise ValueError('RULE_PROOF_CHANGED')
    if apply_edits(s,e['edits'])!=(p0,w['source_map_S_to_P0']):raise ValueError('SEED_MAP_CHANGED')
    if apply_edits(p0,w['source_map']['edits'])!=(p1,w['source_map']['segments']):raise ValueError('MUTATION_MAP_CHANGED')
    actual=scan(w['p0_file'],w['runtime'],e)
    if actual!=w['proof']['p0_ast'] or digest(canonical(w['proof']))!=w['proof_sha256']:raise ValueError('AST_PROOF_CHANGED')
    new,sp1=render(r,e['prefix'],version='p1',depth=e['depth']);a,b=e['capsule_range']
    if p1!=p0[:a]+new+p0[b:]:raise ValueError('WRONG_RECIPE_TRANSFORMATION')
    expected=[dict(identity=e['mr_id']+':'+k,category=target_category(r,k),p0_range=actual['target_spans'][k],p1_range=[a+x for x in v]) for k,v in sp1.items() if k.startswith('T')]
    if expected!=w['targets'] or w['expected_error']!=dict(required_severities=['error','fatal error'],warning_satisfies=False,exact_caret_mandated_by_standard=False):raise ValueError('TARGET_OR_POLICY_CHANGED')
    return True
