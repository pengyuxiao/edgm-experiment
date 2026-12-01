"""Baseline protection and honest four-group status, with no invented runs."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .context_run import ROOT,write
from .source_edit import digest


def audit(root):
    root=Path(root);before=json.loads((root/'before_hashes.json').read_text());repo=ROOT.parent
    expected={str(repo/k):v for k,v in before['files'].items()};expected.update(before['seeds']);expected.update(before['environment'])
    for a in json.loads((ROOT/'evidence/archive_manifest.json').read_text())['files']:expected[str(ROOT/a['original'])]=a['original_sha256']
    expected.update(json.loads((ROOT/'evidence/stage3/historical_defect_index.json').read_text())['protected_file_hashes'])
    def check(pair):
        p,sha=pair;path=Path(p);current=digest(path.read_bytes()) if path.is_file() else None
        return None if current==sha else dict(path=p,before=sha,after=current)
    with ThreadPoolExecutor(max_workers=8) as ex:changes=[c for c in ex.map(check,expected.items()) if c]
    allowed={str(repo/'second_point/README.md'),str(repo/'second_point/src/edgm_second/bandit_run.py'),str(repo/'second_point/.gitignore')};unexpected=[c for c in changes if c['path'] not in allowed]
    write(root/'readonly_check.json',dict(baseline_commit=before['baseline_commit'],protected_paths=len(expected),intentional_compatible_extension_and_readme=[c for c in changes if c['path'] in allowed],unexpected_changes=unexpected,original_seeds=len(before['seeds']),passed=not unexpected,
        scope='first point tracked paths, originals50, frozen MR/Oracles/detector/Stage4 features+rewards/Stage5 models+data and toolchain/runtime; only default-preserving optional driver hooks, README and additive local-secret ignore rules allowed'))
    if unexpected:raise ValueError('READONLY_CHECK_FAILED')
    groups={}
    for name,ref in [('Random',ROOT/'evidence/stage4/random_baseline/summary.json'),('CB-only',ROOT/'evidence/stage5/contextual_bandit/summary.json')]:
        groups[name]=dict(status='HISTORICAL_REAL_REFERENCE',summary=json.loads(ref.read_text()),reference=str(ref),sha256=digest(ref.read_bytes()))
    for name in ('feature_only','feature_and_prior'):
        p=root/name/'summary.json';groups[name]=json.loads(p.read_text()) if p.exists() else dict(status='NOT_EXECUTED')
    complete=all(groups[g].get('completed_actions')==100 for g in ('feature_only','feature_and_prior'))
    if complete:
        from .llm_bandit import group_context
        from .bandit_run import inputs,replay
        from .reward_history import RewardHistory,canonical
        for group in ('feature_only','feature_and_prior'):
            resolved,bundle,frozen,bindings,factory=group_context(root,group);out=resolved/group
            manifest=json.loads((out/'manifest.json').read_text());settings=manifest['settings']
            if settings.get('strategy_initialization')!=bindings:raise ValueError('GROUP_FROZEN_BINDING_MISMATCH')
            actions,schema,features,hashes=inputs(bundle['pool_reference'],frozen);history=RewardHistory(out/'journal.jsonl',manifest['run_id'],settings['lambda'])
            strategy,_,_,n,_=replay(out,history,actions,schema,features,settings,hashes,frozen,factory)
            if n!=100 or strategy.pending is not None or canonical(strategy.snapshot())!=canonical(json.loads((out/'final_model.json').read_text())):raise ValueError('GROUP_REPLAY_FAILED')
        same_historical_pool=bundle['common_candidate_count']==398
    else:same_historical_pool=False
    write(root/'strategy_comparison.json',dict(status='REAL_GROUPS_MODEL_REPLAYED' if complete else 'INCOMPLETE_NO_REAL_LLM_EXPERIMENT',groups=groups,historical_reference_groups_reexecuted=False,
        new_groups_metrics_comparable=complete,four_way_common_pool=same_historical_pool,
        reason='Descriptive engineering only; no defect-discovery or statistical superiority claim.' if complete else 'No configured real LLM; no genuine fused candidates/initial prior or new strategy results. Do not rank or compare unexecuted methods.',
        future_common_pool_rule='C/D exact same complete-case pool. If it differs from historical398, A/B are historical context only, not a fair four-way performance comparison.'))
    print(json.dumps(dict(readonly=True,protected_paths=len(expected),phase6_real_groups_replayed=complete)))


if __name__=='__main__':
    import sys
    audit(sys.argv[1])
