"""Rebuild the complete engineering ledger from persisted receipts only."""
from collections import Counter, defaultdict
import json

from edgm_second.stage8b import BASE, B, KIND, ROOT, checked_feedback, verified_plan, read, write
from edgm_second.stage7b_registry import Stage7BRegistry
from edgm_second.unified_contract import CandidateAction
from edgm_second.unified_execution import inspect_process


def jsonl(path, rows):
    with path.open('w') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')


def summarize():
    plan = verified_plan()
    rows = read(BASE / 'candidate_inventory.json')
    old = {r['action_id']: r for r in read(BASE / 'previously_executed_actions.json')}
    facts = {r['action_id']: r for r in map(json.loads, (B / 'feature_vectors.jsonl').read_text().splitlines())}
    env = read(B / 'environment.json')
    registry = Stage7BRegistry(read(B / 'enabled_mr_registry.json'))
    actions = {r['candidate_id']: CandidateAction.from_record(r)
               for r in read(B / 'candidate_pool.json')['valid_candidates']}
    ledger, anomalies, new_feedback, failures = [], [], [], []
    compiler_counts = Counter()
    strata = defaultdict(lambda: defaultdict(Counter))
    trace_counts = Counter()
    normal_count = 0
    new_count = 0
    review = BASE / 'defect_review'
    review.mkdir(exist_ok=True)
    for row in rows:
        action_id = row['action_id']
        previous = old.get(action_id)
        folder = ROOT / previous['path'] if previous else BASE / 'execution' / action_id
        finding = None
        try:
            finding = checked_feedback(folder, row, env, kind='ONLINE_REAL' if previous else KIND)
            feedback = read(folder / 'TestFeedback.json')
            references = {c: str(folder / f'{c}.stderr.txt') for c in ('gcc', 'clang')}
            witness = read(folder / 'Oracle.json')
            view, _, comparisons = inspect_process(actions[action_id], witness,
                read(folder / 'compilation.json'), env, references, registry)
            if comparisons != {c: v['comparison'] for c, v in feedback['compiler_observations'].items()}:
                raise ValueError('OFFLINE_DIAGNOSTIC_REPLAY_CHANGED')
            if previous and finding != previous:
                raise ValueError('HISTORICAL_RECEIPT_CHANGED')
            if not previous:
                new_feedback.append(feedback)
                new_count += 1
        except (KeyError, ValueError, OSError) as exc:
            status = 'INCOMPLETE'
            receipt = folder / 'TestFeedback.json'
            detail = read(receipt).get('detail') if receipt.is_file() else None
            failures.append(dict(action_id=action_id, artifact=str(folder.relative_to(ROOT)), error=str(exc), detail=detail))
        else:
            normal = all(c == 'NORMAL' for c in finding['comparisons'].values())
            status = 'NORMAL' if normal else 'ANOMALY' if finding['execution_valid'] else 'INVALID_EXECUTION'
            for compiler, process_status in finding['process_status'].items():
                trace_counts[(compiler, process_status)] += 1
                if process_status in ('ok', 'nonzero'):
                    compiler_counts[compiler] += 1
            if status == 'INVALID_EXECUTION':
                failures.append(dict(action_id=action_id, artifact=finding['path'],
                                     process_status=finding['process_status'], comparisons=finding['comparisons']))
            normal_count += normal
            for anomaly in finding['anomaly_records']:
                sources = {k: witness[k] for k in ('s_file', 'p0_file', 'p1_file')}
                repetition = [str(p.relative_to(ROOT)) for p in sorted(folder.glob('*.repeat*'))]
                case = dict(anomaly, artifact=finding['path'], semantic_facts=facts[action_id]['facts'],
                            ast_vector_reference='../stage7b/feature_vectors.jsonl',
                            construction_oracle=row['construction_oracle'], sources=sources,
                            change_diff=str((folder / 'P0_to_P1.diff').relative_to(ROOT)),
                            repetition=repetition, language_constraint=view.get('standard_clause'),
                            independent_review='PENDING')
                anomalies.append(case)
                write(review / (case['anomaly_id'] + '.json'), case)
        f = facts[action_id]['facts']
        axes = dict(mr=row['mr'], seed=row['seed_id'], semantic_signature=row['signature'],
                    structure_family=(f['core_flow'], f['wrapper']), input_type=f['input_kind'],
                    function_role=f['function_role'], wrapper=f['wrapper'], propagation_depth=f['call_type_depth'],
                    record_depth=f['record_depth'], operator_group=f['operator_group'])
        for axis, value in axes.items():
            strata[axis][str(value)][status] += 1
        compact = {k: v for k, v in (finding or {}).items() if k != 'anomaly_records'}
        ledger.append(dict(compact, action_id=action_id, source='stage8b' if not previous else previous['path'].split('/')[1],
                           status=status, p1_sha256=row['p1_sha256'], mr=row['mr'], seed_id=row['seed_id'],
                           semantic_signature=row['signature']))
    jsonl(BASE / 'test_feedback.jsonl', new_feedback)
    jsonl(BASE / 'full_pool_observation_index.jsonl', ledger)
    write(BASE / 'per_mr_statistics.json', strata.pop('mr'))
    write(BASE / 'semantic_context_statistics.json', strata)
    write(BASE / 'anomaly_index.json', anomalies)
    write(BASE / 'execution_failures.json', failures)
    stable = [r for r in anomalies if r['reproduction_status'] == 'STABLE_THREE_OBSERVATIONS']
    write(review / 'independent_review.template.json', dict(reviewer=None, reviewed=False,
          cases=[dict(action_id=r['action_id'], artifact=r['artifact'], anomaly_id=r['anomaly_id'],
                      semantic_obligation=None, extension_or_severity=None, disposition=None) for r in stable]))
    write(BASE / 'full_pool_detection_summary.json', dict(
        total_actions=len(rows), historical_reused=len(old), planned_new=len(plan['action_ids']), observed_new=new_count,
        attempted_new=sum((BASE / 'execution' / i).is_dir() for i in plan['action_ids']),
        distinct_p1_observed=len({r['p1_sha256'] for r in ledger if r.get('oracle_valid')}),
        valid_oracles=sum(r.get('oracle_valid', False) for r in ledger),
        completed_valid=sum(r.get('execution_valid', False) for r in ledger),
        completed_receipts=sum('feedback_sha256' in r for r in ledger),
        compiler_observations=compiler_counts, process_status={c: {s: n for (k, s), n in trace_counts.items() if k == c}
                                                              for c in ('gcc', 'clang')},
        normal_actions=normal_count, classifications=Counter(r['status'] for r in ledger),
        anomaly_observations=len(anomalies), repeatable_anomaly_observations=len(stable),
        anomaly_types=Counter(code for a in anomalies for code in a['anomaly_types']),
        distinct_anomaly_patterns=len({a['signature']['signature'] for a in anomalies if a['signature']}),
        independent_review_pending=len({a['action_id'] for a in anomalies}), credible_candidates=0,
        independently_confirmed_defects=0, production_reward_history_updates=0, offline_comparison_replays=sum('feedback_sha256' in r for r in ledger), dataset='engineering development'))


if __name__ == '__main__':
    summarize()
