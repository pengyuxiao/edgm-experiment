"""Real continuation: fixed smoke gate, existing collector, deferred human gate.

Never execute the local dotenv as shell code or serialize its secret values.
"""
import json
import os
import shlex
from pathlib import Path
from edgm_second.context_run import ROOT, write
from edgm_second.llm_provider import ChatProvider, FeatureCache, config_from_env
from edgm_second.llm_preparation import prepare, selected, collect


def main():
    for line in (ROOT/'.env').read_text().splitlines():
        line=line.strip().removeprefix('export ')
        if not line or line.startswith('#') or '=' not in line:
            continue
        name,value=line.split('=',1)
        if name.strip().startswith('LLM_'):
            parts=shlex.split(value,comments=True)
            if len(parts)!=1:
                raise ValueError('INVALID_LOCAL_CONFIG_VALUE')
            os.environ[name.strip()]=parts[0]
    root=ROOT/'evidence/stage6_qwen_real'
    if (root/'frozen/bundle.json').exists():
        raise ValueError('FROZEN_EXPERIMENT_REQUIRES_READ_ONLY_RESUME')
    config=config_from_env()
    config.update(output_mode='json_object',enable_thinking=False,
                  explicit_output_contract=True,request_contract_version='qwen-json-object-schema-prompt-v1')
    provider=ChatProvider(config,os.environ['LLM_API_KEY'])
    if not (root/'llm_input_manifest.json').exists():
        prepare(root)
    manifest=json.loads((root/'llm_input_manifest.json').read_text())['actions']
    sample=selected(manifest)
    smoke=[next(a for a in sample if a['family']==family) for family in sorted({a['family'] for a in sample})]
    write(root/'real_request_plan.json',dict(provider=provider.identity(),smoke_action_ids=[a['action_id'] for a in smoke],
          review_action_ids=[a['action_id'] for a in sample],primary_count=len(manifest),repeats_per_review_input=2,
          prior_status='DEFERRED_UNTIL_INDEPENDENT_HUMAN_REVIEW',smoke_concurrency=1,primary_concurrency=4))
    cache=FeatureCache(root/'real_llm/cache',provider)
    results=[]
    for a in smoke:
        receipt=cache.obtain(json.loads(Path(a['input_reference']).read_text()))
        results.append(dict(action_id=a['action_id'],family=a['family'],status=receipt['status'],cache_key=receipt['cache_key']))
        write(root/'smoke_results.json',dict(results=results,requests_this_invocation=cache.requests,cache_hits=cache.hits,
              passed=len(results)==5 and all(r['status']=='VALID' for r in results)))
        print(json.dumps(results[-1]),flush=True)
    if not all(r['status']=='VALID' for r in results):
        print('SMOKE_FAILED: full scoring, prior and online runs not executed',flush=True)
        return
    collect(root,provider=provider,defer_prior=True,workers=4)
    print('COLLECTION_COMPLETE_PENDING_INDEPENDENT_HUMAN_REVIEW',flush=True)


if __name__=='__main__':
    main()
