"""AST-context-v2 for the new pool only; outcome-free facts and frozen encoding.

Raw facts retain provenance. The frozen pool schema removes constant and exact
redundant columns before P1 activity, retaining explicit rejection of future
missing/unknown values outside that schema instead of silently replacing them.
"""
import json
import math
from collections import Counter,defaultdict
from .source_edit import digest
from .reward_history import canonical
from .seed_enrichment import K
from .context_features import ancestors,locate,group_operator

VERSION='ast-context-stage7b-v2'
CATEGORICAL=('mr_number','constraint_category','core_flow','wrapper','input_kind','expression_kind','operator_group','function_role','source_kind','constraint_relation')
NUMERIC={'original_ast_depth':32,'original_scope_depth':8,'parameter_references':64,'call_type_depth':8,'record_depth':4,
         'related_declarations':64,'related_reference_edges':128,'target_count':8,'function_count':16,'original_function_read_count':64}
BOOLEAN=('in_if_condition','in_call_argument','runtime_value_dependency','compile_time_type_dependency','control_dependency','cross_function_dependency')
FLOW_COMPILE={'unevaluated_type_to_value','scope_type_to_value','type_bound_value_carrier','private_zero_dependency','generic_type_bound_forward','generic_value_forward','generic_assignment_forward','runtime_generic_call'}


def original_facts(ctx,p):
    read=locate(ctx,p['read']);operation=locate(ctx,p['operation']);parameter=locate(ctx,p['declaration']);chain=list(ancestors(ctx,read))
    fi=next(j for j in chain if ctx.nodes[j].kind==K.FUNCTION_DECL)
    in_if=False;in_arg=False
    for j in chain:
        n=ctx.nodes[j]
        if n.kind==K.IF_STMT and ctx.children[j]:
            c=ctx.nodes[ctx.children[j][0]];in_if|=c.extent.start.offset<=ctx.nodes[read].extent.start.offset<c.extent.end.offset
        if n.kind==K.CALL_EXPR:in_arg|=any(a.extent.start.offset<=ctx.nodes[read].extent.start.offset<a.extent.end.offset for a in n.get_arguments())
    identity=p['declaration']['usr']
    return dict(input_kind=ctx.nodes[parameter].type.get_canonical().kind.name,expression_kind=ctx.nodes[operation].kind.name,
        operator_group=group_operator(p['operator']),function_role='main' if ctx.nodes[fi].spelling=='main' else 'ordinary',
        original_ast_depth=len(list(ancestors(ctx,operation)))-1,original_scope_depth=max(0,sum(ctx.nodes[j].kind==K.COMPOUND_STMT for j in chain)-1),
        parameter_references=len(ctx.refs[identity]),original_function_read_count=sum(ctx.nodes[j].kind==K.DECL_REF_EXPR for j in ctx.refs[identity]),
        in_if_condition=in_if,in_call_argument=in_arg)


def dependency_flags(ast,flow):
    """Input-dependent runtime control is distinct from generic type selection.

    Closed-wrapper proof binds these private parameters to the original value.
    A constant switch or equality of two known aliases is not value control.
    """
    nodes=ast['nodes'];children=defaultdict(list)
    for edge in ast['edges']:
        if edge['kind']=='AST_PARENT':children[edge['source']].append(edge['target'])
    params={n['declaration_usr'] for n in nodes if n['anchor']['kind']=='PARM_DECL'}
    control=False
    for node in nodes:
        if node['anchor']['kind'] not in ('IF_STMT','SWITCH_STMT','CONDITIONAL_OPERATOR'):continue
        kids=children[node['index']]
        if not kids:continue
        first=min(kids,key=lambda j:nodes[j]['anchor']['start_offset']);stack=[first]
        while stack:
            i=stack.pop();n=nodes[i]
            if n['anchor']['kind']=='DECL_REF_EXPR' and n['referenced_usr'] in params:control=True
            stack.extend(children[i])
    static=flow in FLOW_COMPILE or any(n['anchor']['kind']=='STATIC_ASSERT' for n in nodes)
    return dict(control_dependency=control,compile_time_type_dependency=static)


def extract_new(ctx,e,ast,number):
    facts=original_facts(ctx,e['position']);kind=e['variant']['form'];nodes=ast['nodes']
    facts.update(mr_number=number,constraint_category=__import__('edgm_second.stage7_recipes',fromlist=['RECIPES']).RECIPES[int(number[2:])].category,
        core_flow=e['value_preservation']['model'],wrapper=kind,source_kind='Enriched',constraint_relation=e['semantic_context']['constraint_relation'],
        call_type_depth=e['depth'],record_depth={'record':1,'nested_record':2}.get(kind,0),
        related_declarations=sum(n['declaration_usr'] is not None for n in nodes),related_reference_edges=sum(x['kind']=='REFERENCES_DECLARATION_IDENTITY' for x in ast['edges']),
        target_count=len(ast['target_spans']),function_count=sum(n['anchor']['kind']=='FUNCTION_DECL' for n in nodes),runtime_value_dependency=True,
        cross_function_dependency=True,**dependency_flags(ast,e['value_preservation']['model']))
    return facts


def extract_legacy(ctx,e,w,number):
    from .unified_contract import CONST,TYPEDEF
    formal=w if w['mr_id']==CONST else w['formal_witness'];facts=original_facts(ctx,e['position'])
    if w['mr_id']==CONST:
        proof=w['proof'];decls=len(proof['containment'])+3;refs=len(proof['assignments'])+1;targets=len(proof['assignments']);depth=1+len(proof['containment'])
    elif w['mr_id']==TYPEDEF:
        depth=len(formal['call_expression']['p0_argument_chain']);decls=depth+3;refs=None;targets=1
    else:
        depth=1;decls=None;refs=None;targets=len(formal['affected_uses'])
    family=e['enrichment_family']
    facts.update(mr_number=number,constraint_category=formal['expected_error']['category'],core_flow=family,wrapper=family,source_kind='Enriched',
        constraint_relation='single_rule_shared_root',call_type_depth=depth,record_depth=2 if family=='aggregate_nested' else 1,
        related_declarations=None,related_reference_edges=None,target_count=targets,function_count=1 if w['mr_id']==TYPEDEF else 0,
        runtime_value_dependency=True,compile_time_type_dependency=False,control_dependency=False,cross_function_dependency=w['mr_id']==TYPEDEF)
    return facts


def dimensions(rows):
    ds=[]
    for field in CATEGORICAL:
        vocab=sorted({r['facts'].get(field) for r in rows if r['facts'].get(field) is not None})
        for category in vocab+['UNKNOWN']:ds.append(dict(name=field+'='+category,field=field,kind='category',category=category,vocabulary=vocab))
    for field,cap in NUMERIC.items():ds.extend([dict(name=field,field=field,kind='numeric',cap=cap),dict(name=field+':missing',field=field,kind='missing')])
    for field in BOOLEAN:ds.extend([dict(name=field,field=field,kind='boolean'),dict(name=field+':missing',field=field,kind='missing')])
    return ds


def value(d,f):
    v=f.get(d['field']);k=d['kind']
    if k=='category':return float((v if v in d['vocabulary'] else 'UNKNOWN')==d['category'])
    if k=='missing':return float(v is None)
    if k=='boolean':
        if v is not None and not isinstance(v,bool):raise ValueError('BOOLEAN_FACT_TYPE')
        return float(v is True)
    if v is not None and (isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or v<0):raise ValueError('NUMERIC_FACT_TYPE')
    return 0. if v is None else min(v/d['cap'],1.)


def fit_schema(rows):
    ds=dimensions(rows);columns=[tuple(value(d,r['facts']) for r in rows) for d in ds];keep=[];excluded=[];seen={}
    mr_groups=defaultdict(list)
    for i,r in enumerate(rows):mr_groups[r['facts']['mr_number']].append(i)
    for i,c in enumerate(columns):
        if len(set(c))==1:excluded.append(dict(dimension=ds[i],reason='constant_in_frozen_engineering_pool',constant=c[0]))
        elif ds[i]['field']!='mr_number' and all(len({c[j] for j in ids})==1 for ids in mr_groups.values()):
            terms={'mr_number='+mr:c[ids[0]] for mr,ids in mr_groups.items() if c[ids[0]]!=0}
            excluded.append(dict(dimension=ds[i],reason='exactly_derived_from_MR_basis_in_frozen_pool',terms=terms))
        elif c in seen:excluded.append(dict(dimension=ds[i],reason='exact_duplicate_in_frozen_engineering_pool',retained=ds[seen[c]]['name']))
        else:seen[c]=i;keep.append(i)
    return dict(schema_version=VERSION,dimension=len(keep),dimensions=[ds[i] for i in keep],excluded=excluded,
        raw_fields=dict(categorical=list(CATEGORICAL),numeric_caps=NUMERIC,boolean=list(BOOLEAN)),
        normalization='fixed caps; no outcomes or rewards',missing_contract='explicit missing/UNKNOWN in raw encoding; excluded constants must remain exact or loading fails',
        scope='frozen engineering pool; new shapes or missingness require new schema version, never silent zero',
        llm_extension='separately versioned append block only; no LLM invocation or placeholder columns',
        excluded_inputs=['P1 diagnosis/returncode','feedback/reward','defect labels','action IDs/source hashes/coordinates'],
        fact_boundary='AST identity/count/context; value preservation and shared causes rely on separately replayed closed grammar proofs; no inferred independent competing causes')


def encode(f,schema):
    if schema['schema_version']!=VERSION:raise ValueError('FEATURE_SCHEMA_VERSION')
    byname={d['name']:value(d,f) for d in schema['dimensions']}
    for e in schema['excluded']:
        v=value(e['dimension'],f)
        expected=e['constant'] if 'constant' in e else sum(byname[k]*v for k,v in e['terms'].items()) if 'terms' in e else byname[e['retained']]
        if v!=expected:raise ValueError('FACT_OUTSIDE_FROZEN_SCHEMA:'+e['dimension']['name'])
    return [byname[d['name']] for d in schema['dimensions']]


def analyze(rows,schema):
    vectors=[r['vector'] for r in rows];ds=schema['dimensions'];n=len(rows);by=defaultdict(list)
    for r in rows:by[r['facts']['mr_number']].append(r)
    keep=[i for i,d in enumerate(ds) if d['field'] not in ('mr_number','constraint_category','core_flow','wrapper')]
    correlations=[]
    columns=list(zip(*vectors));means=[sum(c)/n for c in columns];norms=[math.sqrt(sum((v-means[i])**2 for v in c)) for i,c in enumerate(columns)]
    for i in range(len(ds)):
        for j in range(i+1,len(ds)):
            if norms[i]*norms[j]==0:continue
            corr=sum((a-means[i])*(b-means[j]) for a,b in zip(columns[i],columns[j]))/(norms[i]*norms[j])
            if abs(corr)>=.95:correlations.append(dict(a=ds[i]['name'],b=ds[j]['name'],pearson=corr))
    return dict(actions=n,dimension=schema['dimension'],unique_vectors=len({tuple(v) for v in vectors}),
        unique_without_MR_constraint_family_wrapper_labels=len({tuple(v[i] for i in keep) for v in vectors}),
        constants=[ds[i]['name'] for i,c in enumerate(columns) if len(set(c))==1],exact_duplicate_columns=[[ds[i]['name'],ds[j]['name']] for i in range(len(ds)) for j in range(i+1,len(ds)) if columns[i]==columns[j]],
        high_correlations=correlations,missing_and_unknown={k:dict(missing=sum(r['facts'].get(k) is None for r in rows),unknown=sum(r['facts'].get(k)=='UNKNOWN' for r in rows)) for k in CATEGORICAL+tuple(NUMERIC)+BOOLEAN},
        by_mr={k:dict(actions=len(v),unique_vectors=len({tuple(r['vector']) for r in v}),unique_without_labels=len({tuple(r['vector'][i] for i in keep) for r in v})) for k,v in sorted(by.items())},
        feature_source_counts={'actual_AST_and_replayed_precompile_proof':n},no_P1_information=True)


def append_block(vector,block,*,base_schema,block_schema,declared_dimension):
    """Pure future extension contract; never calls a provider or alters this pool."""
    if len(vector)!=base_schema['dimension'] or len(block)!=declared_dimension or not block_schema or not isinstance(declared_dimension,int) or isinstance(declared_dimension,bool) or declared_dimension<1:raise ValueError('DECLARED_EXTENSION_DIMENSION')
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in list(vector)+list(block)):raise ValueError('NONFINITE_EXTENSION')
    return dict(base_schema=base_schema['schema_version'],extension_schema=block_schema,dimension=len(vector)+len(block),vector=list(vector)+list(block))
