"""Fixed15 real Qwen categorical pilot; exactly 45 logical requests maximum.

No candidate expansion, fitting, formal fusion freeze or bandit execution.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from edgm_second.context_run import ROOT, write
from edgm_second.llm_provider import ChatProvider, FeatureCache, config_from_local_file
from edgm_second.llm_preparation import selected
from edgm_second.llm_categories import CategoryContract,project,encoding_spec
from edgm_second.llm_inputs import build_input
from edgm_second.unified_contract import CandidateAction
from edgm_second.context_run import POOL
from edgm_second.reward_history import canonical,atomic
from edgm_second.source_edit import digest


def prepare(root,provider):
    old=ROOT/'evidence/stage6_qwen_real'
    source_manifest=json.loads((old/'llm_input_manifest.json').read_text())
    samples=selected(source_manifest['actions'])
    human=json.loads((old/'human_review/semantic_review.template.json').read_text())
    if [s['action_id'] for s in human['samples']]!=[s['action_id'] for s in samples] or len(samples)!=15:
        raise ValueError('FIXED15_SELECTION_MISMATCH')
    pool={a['candidate_id']:a for a in json.loads(POOL.read_text())['valid_candidates']}
    rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
    actions=[];(root/'inputs').mkdir(parents=True,exist_ok=True)
    for n,a in enumerate(samples,1):
        payload,trace=build_input(CandidateAction.from_record(pool[a['action_id']]),rows[a['action_id']])
        if digest(canonical(payload))!=a['input_sha256']:raise ValueError('OLD_INPUT_PROJECTION_CHANGED')
        p=project(payload);sha=digest(canonical(p));path=root/'inputs'/f'{sha}.json'
        atomic(path,canonical(p)+b'\n')
        actions.append(dict(number=n,action_id=a['action_id'],family=a['family'],input_sha256=sha,
                     input_reference=str(path.resolve()),old_input_sha256=a['input_sha256'],source_trace=trace))
    plan=dict(schema_version='categorical-fixed15-plan-v2',baseline_commit='46fa31fc650d4cceb36f10c7b47130e1ca4f418f',
              provider=provider.identity(),actions=actions,logical_primary_requests=15,logical_repeat_requests=30,
              workers=3,repeats_per_action=2,selection='same original first3-per-family fixed15, no replacement',
              primary_rule='first locally valid response within max3 fixed attempts; repeats never replace primary',
              unknown_rule='accepted as explicit unknown, never converted to basic_control/zero',
              excluded_operations=['all398 rescore','formal feature freeze','theta_prior fit','bandit runs','P1 diagnostic input'],
              contract=provider.contract.identity(),encoding_proposal=encoding_spec())
    path=root/'request_plan.json'
    if path.exists() and path.read_bytes()!=canonical(plan)+b'\n':raise ValueError('EXISTING_PLAN_CHANGED')
    atomic(path,canonical(plan)+b'\n')
    (root/'prompt_template.txt').write_text(provider.contract.prompt)
    write(root/'output_schema.json',provider.contract.output_schema());write(root/'encoding_proposal.json',encoding_spec())
    return actions


def main():
    root=ROOT/'evidence/stage6_categories_v2'
    if (root/'frozen').exists():raise ValueError('PILOT_CANNOT_TOUCH_FROZEN_FEATURES')
    config,key=config_from_local_file(ROOT/'.env')
    config.update(output_mode='json_object',enable_thinking=False,explicit_output_contract=True,
                  request_contract_version='qwen-categorical-pilot-v2')
    provider=ChatProvider(config,key,contract=CategoryContract())
    actions=prepare(root,provider)
    def obtain(task):
        a,repeat=task;p=json.loads(Path(a['input_reference']).read_text())
        cache=FeatureCache(root/'responses',provider);r=cache.obtain(p,repeat_id=repeat)
        print(json.dumps(dict(case=a['number'],repeat_id=repeat,status=r['status'],requests=cache.requests)),flush=True)
        return dict(action_id=a['action_id'],number=a['number'],repeat_id=repeat,
                    receipt_reference=str((cache.root/(r['cache_key']+('' if repeat is None else '.repeat_'+str(repeat))+'.json')).resolve()),
                    receipt_sha256=r['receipt_sha256'],status=r['status'],requests_this_invocation=cache.requests,cache_hits=cache.hits)
    # The full primary round precedes all repeats. Order is fixed, not response driven.
    with ThreadPoolExecutor(max_workers=3) as executor:
        primary=list(executor.map(obtain,[(a,None) for a in actions]))
    write(root/'primary_index.json',dict(evidence_kind='REAL_LLM',actions=primary))
    with ThreadPoolExecutor(max_workers=3) as executor:
        repeats=list(executor.map(obtain,[(a,n) for a in actions for n in (1,2)]))
    write(root/'repeat_index.json',dict(evidence_kind='REAL_LLM',actions=repeats))
    write(root/'execution_status.json',dict(status='PILOT_COMPLETE_PENDING_INDEPENDENT_REVIEW',
          logical_requests=len(primary)+len(repeats),http_requests_this_invocation=sum(r['requests_this_invocation'] for r in primary+repeats),
          cache_hits=sum(r['cache_hits'] for r in primary+repeats),prior_fitted=False,features_frozen=False,bandit_actions=0))


if __name__=='__main__':main()
