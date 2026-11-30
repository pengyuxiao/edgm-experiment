"""Decision-time S/P0 AST facts. No P1, diagnostic, feedback or outcome reads."""
import json
import math
from pathlib import Path
from .seed_enrichment import Context,K
from .semantic_profile import usr
from .active_enrichment import verify_enrichment
from .unified_contract import MRRegistry,BITFIELD,TYPEDEF,CONST
from .source_edit import digest

VERSION='ast-context-v1'
CATEGORIES={
 'mr_id':[BITFIELD,TYPEDEF,CONST,'UNKNOWN'],
 'family':['split_pointer','nested_two_addresses','typedef_callback','aggregate_direct','aggregate_nested','UNKNOWN'],
 'input_type':['INT','UINT','UNKNOWN'],
 'operator_group':['arithmetic','bitwise','comparison','logical','return_value','function_argument','OTHER','UNKNOWN'],
 'function_role':['main','ordinary','UNKNOWN']}
NUMERIC={'original_ast_depth':32,'original_scope_depth':8,'parameter_references':64,
         'related_member_references':16,'related_type_references':32,'type_path_depth':8,'target_count':4}
BOOLEANS=['declaration_target_cross_scope','in_if_condition','in_call_argument']
SOURCES={
 'mr_id':'frozen CandidateAction plus provenance binding','family':'frozen enrichment plus P0 proof binding',
 'input_type':'original S parameter canonical AST type','operator_group':'original S operation AST/operator tokens',
 'function_role':'original S enclosing FunctionDecl (main versus ordinary)',
 'original_ast_depth':'S parent chain; TU depth 0','original_scope_depth':'S containing CompoundStmt count minus function body',
 'parameter_references':'S DeclRefExpr references to the exact original parameter identity',
 'related_member_references':'P0 references to target/contained/identity-helper member declarations',
 'related_type_references':'P0 TypeRef references to the selected record/typedef propagation identities',
 'type_path_depth':'P0 record containment edges plus scalar member, or typedef dependency edges to record',
 'target_count':'P0 address/call/whole-record-assignment nodes, checked against P0 proof',
 'declaration_target_cross_scope':'P0 declaration and target nearest lexical CompoundStmt/TU identities differ',
 'cross_function_value':'known callback initializer -> pure member-return helper -> original call; false for local-only routes',
 'in_if_condition':'original read contained in the first (condition) child of an S IfStmt',
 'in_return':'original S read has a ReturnStmt ancestor','in_call_argument':'original S read is within an actual CallExpr argument extent'}


class FeatureEncoder:
    def __init__(self):
        self.dimensions=[]
        for field,vocab in CATEGORIES.items():
            self.dimensions.extend(dict(name=f'{field}={v}',field=field,kind='one_hot',category=v,range=[0,1],source=SOURCES[field]) for v in vocab)
        for field,cap in NUMERIC.items():
            self.dimensions.extend([dict(name=field,field=field,kind='clipped_numeric',cap=cap,range=[0,1],source=SOURCES[field]),
                dict(name=field+':missing',field=field,kind='missing',range=[0,1],source=SOURCES[field])])
        for field in BOOLEANS:
            self.dimensions.extend([dict(name=field,field=field,kind='boolean',range=[0,1],source=SOURCES[field]),
                dict(name=field+':missing',field=field,kind='missing',range=[0,1],source=SOURCES[field])])

    def schema(self):
        return dict(schema_version=VERSION,dimension=len(self.dimensions),dimensions=self.dimensions,categories=CATEGORIES,numeric_caps=NUMERIC,
            missing_rule='None -> zero payload and missing=1; unknown category -> reserved UNKNOWN; no silent unknown-as-zero',
            normalization='fixed positive caps, clip(raw/cap,0,1); no fitted outcome statistics',
            excluded=['IDs/hashes/coordinates as model inputs','P1 diagnostics/return codes/times','runtime semantic path length without proof',
                'cross_statement (constant in frozen subset; retained as raw fact)','cross_function_type (raw fact only)','cross_function_value (duplicates typedef family in frozen pool; raw evidence retained)','in_return (duplicates return_value operation category in frozen pool; raw evidence retained)'],
            llm_extension='future separately versioned fixed-size block via append_block(); no unused LLM dimensions now')

    def encode(self,facts):
        vector=[]
        for d in self.dimensions:
            v=facts.get(d['field']);kind=d['kind']
            if kind=='one_hot':value=int((v if v in CATEGORIES[d['field']] else 'UNKNOWN')==d['category'])
            elif kind=='missing':value=int(v is None)
            elif kind=='boolean':
                if v is not None and not isinstance(v,bool):raise ValueError('BOOLEAN_FEATURE_TYPE')
                value=int(v is True)
            else:
                if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0):raise ValueError('NUMERIC_FEATURE_TYPE')
                value=0.0 if v is None else min(v/d['cap'],1.0)
            vector.append(value)
        assert all(math.isfinite(v) and 0<=v<=1 for v in vector)
        return vector

    def append_block(self,vector,block,*,declared_dimension,block_schema):
        if len(vector)!=len(self.dimensions) or len(block)!=declared_dimension or not block_schema:raise ValueError('EXTENSION_SCHEMA_REQUIRED')
        if any(not isinstance(v,(float,int)) or not math.isfinite(v) for v in block):raise ValueError('NONFINITE_EXTENSION')
        return dict(base_schema=VERSION,extension_schema=block_schema,vector=list(vector)+list(block))


def ancestors(ctx,i):
    while i>=0:
        yield i;i=ctx.parents[i]


def owner(ctx,i):return next((usr(ctx.nodes[j]) for j in ancestors(ctx,i) if ctx.nodes[j].kind==K.FUNCTION_DECL),None)
def scope(ctx,i):return next((j for j in ancestors(ctx,i) if ctx.nodes[j].kind in (K.COMPOUND_STMT,K.TRANSLATION_UNIT)),-1)


def locate(ctx,a):
    hits=[i for i,n in enumerate(ctx.nodes) if n.kind.name==a['kind'] and n.extent.start.offset==a['start_offset'] and n.extent.end.offset==a['end_offset']]
    if len(hits)!=1:raise ValueError('ANCHOR_NOT_UNIQUE')
    if ctx.text(hits[0]).decode()!=a['source_text']:raise ValueError('ANCHOR_BYTES_CHANGED')
    return hits[0]


def group_operator(value):
    for group,ops in [('arithmetic',{'+','-','*','/','%'}),('bitwise',{'&','|','^','<<','>>'}),('comparison',{'==','!=','<','>','<=','>='}),('logical',{'&&','||'})]:
        if value in ops:return group
    return value if value in ('return_value','function_argument') else 'OTHER'


def extract(action,runtime,source_context=None):
    enrichment=json.loads(Path(action.provenance_reference).read_text());MRRegistry().bind_provenance(action,enrichment)
    source=source_context or Context(enrichment['s_file'],runtime);ctx=Context(action.p0_file,runtime)
    verify_enrichment(enrichment,source.data,ctx.data)
    p=enrichment['position'];original=locate(source,p['operation']);read=locate(source,p['read']);parameter=locate(source,p['declaration'])
    assert usr(source.nodes[read].referenced)==usr(source.nodes[parameter])
    # Find the same original operation with only the proven local replacement.
    oa,ob=p['operation']['start_offset'],p['operation']['end_offset'];a,b=p['read']['start_offset'],p['read']['end_offset']
    expected=source.data[oa:a]+enrichment['replacement'].encode()+source.data[b:ob]
    operations=[i for i,n in enumerate(ctx.nodes) if n.kind==source.nodes[original].kind and ctx.text(i)==expected]
    if len(operations)!=1:raise ValueError('ORIGINAL_OPERATION_ROUTE_NOT_UNIQUE')
    scan_path=Path(action.provenance_reference).parent/'formal_scan.json';proof=json.loads(scan_path.read_text())
    candidate=proof['candidates'][0];fid=candidate['field_usr'];fields=[i for i,n in enumerate(ctx.nodes) if n.kind==K.FIELD_DECL and usr(n)==fid]
    if len(fields)!=1:raise ValueError('P0_FIELD_IDENTITY')
    field=fields[0];record=ctx.nodes[field].semantic_parent;related_ids={usr(record)};member_ids={fid};targets=[]
    type_depth=None;cross_value=None;extra={}
    if action.mr_id==BITFIELD:
        for use in ctx.refs[fid]:
            if ctx.nodes[use].kind==K.MEMBER_REF_EXPR:
                _,j=ctx.operation_parent(use)
                if j>=0 and ctx.nodes[j].kind==K.UNARY_OPERATOR and ctx.op(j)=='&':targets.append(j)
        assert len(targets)==candidate['expected_addresses'];type_depth=1;cross_value=False
    elif action.mr_id==CONST:
        facts=candidate['proof'];assert facts['field']['usr']==fid
        for edge in facts['containment']:
            related_ids.update((edge['outer_usr'],edge['inner_usr']));member_ids.add(edge['member_usr'])
        type_depth=1+len(facts['containment'])
        targets=[locate(ctx,t['expression']) for t in facts['assignments']];cross_value=False
        extra['redundant_same_value_copy_count']=max(0,len(targets)-1)
    else:
        route=proof['route'];obj=locate(ctx,route['object']);helper=locate(ctx,route['helper_anchor'])
        current=[ctx.nodes[j].referenced for j in ctx.children[obj] if ctx.nodes[j].kind==K.TYPE_REF]
        if len(current)!=1:raise ValueError('TYPEDEF_HEAD_NOT_UNIQUE')
        node=current[0];chain=[];seen=set()
        while node.kind==K.TYPEDEF_DECL:
            if usr(node) in seen:raise ValueError('TYPEDEF_CYCLE')
            seen.add(usr(node));chain.append(usr(node));related_ids.add(usr(node))
            refs=[x.referenced for x in node.get_children() if x.kind==K.TYPE_REF]
            if len(refs)!=1:raise ValueError('TYPEDEF_DEPENDENCY_NOT_UNIQUE')
            node=refs[0]
        related_ids.add(usr(node));type_depth=len(chain)
        target=locate(ctx,route['route_expression']);targets=[target]
        helper_parameters=[j for j in ctx.children[helper] if ctx.nodes[j].kind==K.PARM_DECL]
        helper_members=[i for i,n in enumerate(ctx.nodes) if n.kind==K.MEMBER_REF_EXPR and owner(ctx,i)==usr(ctx.nodes[helper])]
        if len(helper_parameters)!=1 or len(helper_members)!=1:raise ValueError('HELPER_VALUE_ROUTE_UNPROVEN')
        member=helper_members[0];member_ids.add(usr(ctx.nodes[member].referenced))
        assert usr(ctx.nodes[helper_parameters[0]].type.get_canonical().get_declaration())==usr(node)
        helper_body=[n for n in ctx.nodes[helper].get_children() if n.kind==K.COMPOUND_STMT]
        assert len(helper_body)==1 and len(list(helper_body[0].get_children()))==1 and list(helper_body[0].get_children())[0].kind==K.RETURN_STMT
        helper_uses=ctx.refs[usr(ctx.nodes[helper])]
        if len(helper_uses)!=1:raise ValueError('CALLBACK_TARGET_NOT_PRIVATE')
        dispatch=next((j for j in ancestors(ctx,helper_uses[0]) if ctx.nodes[j].kind==K.VAR_DECL),None)
        if dispatch is None or len(ctx.refs[usr(ctx.nodes[dispatch])])!=1:raise ValueError('DISPATCH_ESCAPE')
        if not any(ctx.nodes[j].kind==K.DECL_REF_EXPR and usr(ctx.nodes[j].referenced)==usr(ctx.nodes[dispatch]) for j in descendants(ctx,target)):raise ValueError('CALLBACK_INITIALIZER_NOT_BOUND_TO_TARGET')
        returns=list(helper_body[0].get_children())[0]
        return_nodes=list(returns.walk_preorder())
        if any(n.kind not in (K.RETURN_STMT,K.UNEXPOSED_EXPR,K.MEMBER_REF_EXPR,K.DECL_REF_EXPR) for n in return_nodes):raise ValueError('HELPER_RETURN_NOT_PURE_MEMBER')
        param_uses=[n for n in return_nodes if n.kind==K.DECL_REF_EXPR]
        if len(param_uses)!=1 or usr(param_uses[0].referenced)!=usr(ctx.nodes[helper_parameters[0]]):raise ValueError('HELPER_PARAMETER_VALUE_UNBOUND')
        assert any(ctx.nodes[j].kind==K.DECL_REF_EXPR and usr(ctx.nodes[j].referenced)==usr(ctx.nodes[obj]) for j in descendants(ctx,target))
        cross_value=True;extra['typedef_chain']=chain
    type_refs=[i for identity in related_ids for i in ctx.refs[identity] if ctx.nodes[i].kind==K.TYPE_REF]
    member_refs=[i for identity in member_ids for i in ctx.refs[identity] if ctx.nodes[i].kind==K.MEMBER_REF_EXPR]
    target_owners={owner(ctx,i) for i in targets};type_owners={owner(ctx,i) for i in type_refs if owner(ctx,i)}
    parent_nodes=list(ancestors(source,read));op_function=next(source.nodes[j] for j in parent_nodes if source.nodes[j].kind==K.FUNCTION_DECL)
    in_if=False;in_arg=False
    for j in parent_nodes:
        n=source.nodes[j]
        if n.kind==K.IF_STMT and source.children[j]:
            predicate=source.nodes[source.children[j][0]]
            in_if|=predicate.extent.start.offset<=source.nodes[read].extent.start.offset<predicate.extent.end.offset
        if n.kind==K.CALL_EXPR:
            in_arg|=any(arg.extent.start.offset<=source.nodes[read].extent.start.offset<arg.extent.end.offset for arg in n.get_arguments())
    facts=dict(mr_id=action.mr_id,family=action.enrichment_family,input_type=source.nodes[parameter].type.get_canonical().kind.name,
        operator_group=group_operator(p['operator']),function_role='main' if op_function.spelling=='main' else 'ordinary',
        original_ast_depth=len(list(ancestors(source,original)))-1,
        original_scope_depth=max(0,sum(source.nodes[j].kind==K.COMPOUND_STMT for j in parent_nodes)-1),
        parameter_references=sum(source.nodes[j].kind==K.DECL_REF_EXPR for j in source.refs[usr(source.nodes[parameter])]),
        related_member_references=len(set(member_refs)),related_type_references=len(set(type_refs)),type_path_depth=type_depth,target_count=len(targets),
        declaration_target_cross_scope=any(scope(ctx,field)!=scope(ctx,i) for i in targets),cross_function_value=cross_value,
        in_if_condition=bool(in_if),in_return=any(source.nodes[j].kind==K.RETURN_STMT for j in parent_nodes),in_call_argument=bool(in_arg))
    raw=dict(cross_statement=all(ctx.parents[field]!=ctx.parents[i] for i in targets),cross_function_type=len(type_owners|{x for x in target_owners if x})>1,
        runtime_semantic_path_length=None,runtime_semantic_path_length_reason='no common full value-flow graph proof; not replaced by AST depth or byte distance',**extra)
    for redundant in ('cross_function_value','in_return'):raw[redundant]=facts.pop(redundant)
    return dict(schema_version=VERSION,action_id=action.action_id,seed_id=action.seed_id,p0_id=action.p0_id,semantic_context_signature=action.semantic_context_signature,
        facts=facts,raw_facts=raw,vector=FeatureEncoder().encode(facts),evidence=dict(p0_file=action.p0_file,p0_sha256=digest(ctx.data),s_file=enrichment['s_file'],s_sha256=digest(source.data),
            provenance_reference=action.provenance_reference,proof_reference=str(scan_path),proof_sha256=digest(scan_path.read_bytes()),
            original_operation=source.anchor(original),p0_operation=ctx.anchor(operations[0]),field=ctx.anchor(field),target_anchors=[ctx.anchor(i) for i in targets],
            related_type_ids=sorted(related_ids),related_member_ids=sorted(member_ids),decision_time_only=True))


def descendants(ctx,i):
    stack=[i]
    while stack:
        j=stack.pop();yield j;stack.extend(ctx.children[j])
