"""Small, sequential Stage7A validation batches, not an online learning run."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from .context_run import ROOT,write
from .environment import load_config,inspect_environment,run_process
from .active_enrichment import enumerate_positions,apply_edits
from .stage7_recipes import RECIPES,render
from .stage7_mr import scan
from .source_edit import digest
from .reward_history import canonical
from .unified_contract import CandidateAction,MRRegistry
from .unified_execution import online
from .seeds import validate_seed
from .mr_library_sheet import load_sheet


def prepare_case(folder,source,ctx,position,number,depth,runtime):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);data=ctx.data;recipe=RECIPES[number]
    prefix=f's7_{number:02d}_{digest(data)[:8]}_{position["read"]["start_offset"]}_{depth}'
    if any(name.startswith(prefix) for name in ctx.names):raise ValueError('FRESH_NAMESPACE_COLLISION')
    capsule,spans=render(recipe,prefix,depth=depth)
    replacement=prefix+'_route('+position['parameter']+')'
    read=position['read'];edits=[dict(start=position['function_offset'],end=position['function_offset'],before='',after=capsule.decode()),
        dict(start=read['start_offset'],end=read['end_offset'],before=read['source_text'],after=replacement)]
    p0,mapping=apply_edits(data,edits);p0_file=folder/'P0.c'
    if p0_file.exists() and p0_file.read_bytes()!=p0:raise ValueError('EXISTING_CASE_CHANGED_USE_NEW_REVISION')
    p0_file.write_bytes(p0)
    capseg=next(s for s in mapping if s['kind']=='generated');readseg=next(s for s in mapping if s['s']==[read['start_offset'],read['end_offset']])
    family='stage7a_'+recipe.flow;signature=digest(canonical(dict(mr=recipe.mr_id,flow=recipe.flow,depth=depth,operator=position['operator'],function_role='main' if position['function_name']=='main' else 'ordinary')))
    e=dict(schema_version='stage7a-enrichment-v1',mr_id=recipe.mr_id,seed_id=Path(source).stem,s_file=str(Path(source).resolve()),s_sha256=digest(data),
        p0_sha256=digest(p0),p0_file=str(p0_file.resolve()),prefix=prefix,depth=depth,capsule_range=capseg['p0'],replacement_p0=readseg['p0'],
        position=position,enrichment_family=family,semantic_context_signature=signature,edits=edits,source_map=mapping,recipe_definition=asdict(recipe),
        value_preservation=dict(model=recipe.flow,immutable_int_parameter=True,evaluation_at_original_read=True,
            scope='one selected read only; defined single-thread executions; no whole-program UB proof',deeper_semantics_claim=False))
    write(folder/'enrichment.json',e)
    control,_=render(recipe,prefix,version='control',depth=depth);a,b=e['capsule_range'];control_data=p0[:a]+control+p0[b:]
    (folder/'LegalControl.c').write_bytes(b'/* independently legal boundary/control; not P1 */\n'+control_data)
    sha=digest(p0);aid=digest(canonical(dict(mr_id=recipe.mr_id,p0=sha,position=position['position_id'],family=family,signature=signature)))
    identity=dict(candidate_id=aid,seed_id=Path(source).stem,P0_id=sha,mr_id=recipe.mr_id,position_id=position['position_id'],enrichment_family=family,semantic_context_signature=signature)
    action=CandidateAction(aid,Path(source).stem,sha,sha,recipe.mr_id,position['position_id'],family,signature,identity,
        str(folder/'P0_validation.json'),str(folder/'enrichment.json'),str(p0_file.resolve()))
    write(folder/'CandidateAction.json',action.to_dict())
    return action,e


def execute_case(folder,source,ctx,position,number,depth,env):
    folder=Path(folder)
    if (folder/'case_summary.json').exists():return json.loads((folder/'case_summary.json').read_text())
    result=dict(mr_id=f'MR{number:02d}',directory=str(folder.resolve()),source=str(source),depth=depth)
    try:
        action,e=prepare_case(folder,source,ctx,position,number,depth,env['runtime']['path'])
        admission=validate_seed(action.p0_file,env);write(folder/'P0_validation.json',admission)
        control=validate_seed(folder/'LegalControl.c',env);write(folder/'control_validation.json',control)
        if admission['status']!='valid':raise ValueError('P0_DUAL_ADMISSION_FAILED')
        if control['status']!='valid':raise ValueError('LEGAL_CONTROL_FAILED')
        ast=scan(action.p0_file,env['runtime']['path'],e);write(folder/'AST_dependencies.json',ast)
        feedback=online(action,folder/'execution',env,{},'stage7a-closed-library',evidence_kind='STAGE7A_VALIDATION',registry=MRRegistry(include_stage7a=True))
        result.update(generation=feedback['generation_status'],status='EXECUTED',candidate_action_id=action.action_id)
        if (folder/'execution/compilation.json').exists():
            processes=json.loads((folder/'execution/compilation.json').read_text())
            result['compiler_returncodes']={k:v['returncode'] for k,v in processes.items()}
            result['compiler_statuses']={k:v['status'] for k,v in processes.items()}
            result['comparison']={k:v['comparison']['status'] for k,v in feedback['compiler_observations'].items()}
            view=MRRegistry(include_stage7a=True).view(json.loads((folder/'execution/Oracle.json').read_text()))
            result['expected_targets']=len(view['targets'])
        result['feedback_reference']=str((folder/'execution/TestFeedback.json').resolve())
        result['anomaly_types']=sorted({code for x in feedback['compiler_observations'].values() for code in x['comparison']['anomaly_types']})
    except Exception as exc:
        result.update(status='REJECTED_OR_BLOCKED',reason=f'{type(exc).__name__}: {exc}')
        folder.mkdir(parents=True,exist_ok=True)
    write(folder/'case_summary.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--numbers',default='4:60');p.add_argument('--kind',choices=['minimal','enriched'],default='minimal');p.add_argument('--revision',default='r1');a=p.parse_args()
    root=ROOT/'evidence/stage7a';root.mkdir(exist_ok=True)
    if (root/'environment.json').exists():env=json.loads((root/'environment.json').read_text())
    else:
        env=inspect_environment(load_config());write(root/'environment.json',env)
    if not env['ready'] or '18.1.3' not in env['libclang'].get('version',''):raise ValueError('PINNED_ENVIRONMENT_NOT_READY')
    sheet=ROOT/'蜕变策略.xlsx';items=load_sheet(sheet)
    if not (root/'source_workbook.xlsx').exists():(root/'source_workbook.xlsx').write_bytes(sheet.read_bytes())
    if digest(sheet.read_bytes())!=digest((root/'source_workbook.xlsx').read_bytes()):raise ValueError('DESIGN_WORKBOOK_CHANGED')
    inventory=dict(source_workbook=str(sheet),source_sha256=digest(sheet.read_bytes()),items=items)
    if not (root/'design_inventory.json').exists():write(root/'design_inventory.json',inventory)
    elif json.loads((root/'design_inventory.json').read_text())!=inventory:raise ValueError('INVENTORY_CHANGED')
    if ':' in a.numbers:start,end=map(int,a.numbers.split(':'));numbers=list(range(start,end+1))
    else:numbers=list(map(int,a.numbers.split(',')))
    if not set(numbers)<=set(RECIPES):raise ValueError('ONLY_WORKBOOK_MR04_TO_MR60')
    if a.kind=='minimal':
        source=root/'minimal_seed.c'
        if not source.exists():source.write_text('int main(int argc,char **argv){return argc;}\n')
        ctx,positions,rejected=enumerate_positions(source,env['runtime']['path']);choices=[x for x in positions if x['kind']=='INT']
        sources=[(source,ctx,choices)]
    else:
        selected=json.loads((ROOT/'evidence/stage2g/selection.json').read_text())[:2];sources=[]
        for s in selected:
            source=Path(s['source']);ctx,positions,rejected=enumerate_positions(source,env['runtime']['path']);choices=[x for x in positions if x['kind']=='INT']
            if not choices:raise ValueError('NO_IMMUTABLE_INT_READ_IN_SELECTED_SEED')
            # Use genuinely different original operations/roles where available.
            sources.append((source,ctx,choices))
        write(root/'seed_adaptation_plan.json',dict(original_seeds=[dict(path=str(s),sha256=digest(c.data),safe_int_positions=len(ps)) for s,c,ps in sources],
            policy='two source seeds parsed once, then active legal enhancement; no repeated50-seed zero-candidate census',
            limitation='controlled capsules; native arbitrary-C extraction not claimed'))
    for n in numbers:
        source,ctx,positions=sources[(n-4)%len(sources)];position=positions[(n-4)%len(positions)]
        execute_case(root/a.kind/f'MR{n:02d}'/a.revision,source,ctx,position,n,1 if a.kind=='minimal' else 1+n%2,env)


if __name__=='__main__':main()
