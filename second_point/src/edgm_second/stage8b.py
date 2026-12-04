"""Resumable full engineering-pool diagnostic exploration."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import fcntl

from .context_run import ROOT, write
from .stage7c import B, frozen, read
from .stage7b_integration import inputs
from .stage7b_registry import Stage7BRegistry
from .stage8a import hashfile
from .unified_contract import CandidateAction
from .unified_execution import online
from .source_edit import digest

BASE = ROOT / 'evidence/stage8b'
RUN = 'stage8b-full-engineering-v1'
KIND = 'ENGINEERING_EXPLORATION_REAL'
FLAGS = ['-std=c11', '-fsyntax-only', '-w']


def checked_feedback(folder, row, env, *, kind='ONLINE_REAL'):
    feedback = read(folder / 'TestFeedback.json')
    for key, wanted in dict(action_id=row['action_id'], seed_id=row['seed_id'], p0_id=row['p0_sha256'],
                            mr_id=row['mr_id'], semantic_context_signature=row['signature'],
                            evidence_kind=kind, generation_status='GENERATED', oracle_valid=True).items():
        if feedback.get(key) != wanted:
            raise ValueError('FEEDBACK_BINDING:' + key)
    oracle = folder / 'Oracle.json'
    p1 = folder / 'P1.c'
    if hashfile(p1) != row['p1_sha256']:
        raise ValueError('P1_IDENTITY')
    w = read(oracle)
    barrier = read(folder / 'oracle_before_compilation.json')
    if (barrier['oracle_sha256'] != hashfile(oracle) or barrier['replay'] is not True
            or barrier['persisted_before_P1_compilation'] is not True or w['p1_sha256'] != row['p1_sha256']
            or w['p0_sha256'] != row['p0_sha256'] or w['s_sha256'] != row['s_sha256']):
        raise ValueError('ORACLE_BINDING')
    admission = read(folder / 'P0_validation.json')
    if admission['status'] != 'valid' or admission['sha256'] != row['p0_sha256']:
        raise ValueError('ADMISSION_BINDING')
    processes = read(folder / 'compilation.json')
    comparisons = {}
    for compiler in ('gcc', 'clang'):
        p = processes[compiler]
        command = [env['compilers'][compiler]['path'], *FLAGS, '-I', env['runtime']['path'], str(p1.resolve())]
        admission_check = admission['checks'][compiler]
        if (admission_check['returncode'] != 0 or admission_check['status'] != 'ok'
                or admission_check['command'] != [*command[:-1], row['p0_file']]):
            raise ValueError('P0_COMMAND:' + compiler)
        if p['command'] != command:
            raise ValueError('P1_COMMAND:' + compiler)
        for stream in ('stdout', 'stderr'):
            if (folder / f'{compiler}.{stream}.txt').read_text() != p[stream]:
                raise ValueError('RAW_STREAM:' + compiler)
        comparisons[compiler] = feedback['compiler_observations'][compiler]['comparison']['status']
    return dict(action_id=row['action_id'], path=str(folder.relative_to(ROOT)), run_id=feedback['run_id'],
                feedback_sha256=hashfile(folder / 'TestFeedback.json'), oracle_sha256=hashfile(oracle),
                oracle_valid=True, execution_valid=feedback['execution_valid'], comparisons=comparisons,
                process_status={c: p['status'] for c, p in processes.items()},
                anomaly_records=feedback['anomaly_records'])


def prepare():
    env = read(B / 'environment.json')
    actions, schema, _, bindings, registry = inputs(B)
    data = read(B / 'candidate_pool.json')['valid_candidates']
    rows = []
    groups = defaultdict(list)
    for action, candidate in zip(actions, data, strict=True):
        oracle = Path(candidate['oracle_reference'])
        w = read(oracle)
        expected = dict(p0_sha256=action.p0_sha256, s_sha256=candidate['s_sha256'])
        if (candidate['oracle_sha256'] != hashfile(oracle) or any(w[k] != v for k, v in expected.items())
                or hashfile(action.p0_file) != action.p0_sha256 or hashfile(w['p1_file']) != w['p1_sha256']
                or hashfile(w['s_file']) != w['s_sha256']):
            raise ValueError('CONSTRUCTION_BINDING')
        if candidate['original_AST_position']['position_id'] != candidate['position_id']:
            raise ValueError('AST_POSITION_BINDING')
        row = dict(action_id=action.action_id, seed_id=action.seed_id, mr_id=action.mr_id, **expected,
                   p0_file=str(Path(action.p0_file).resolve()), signature=action.semantic_context_signature,
                   mr=candidate['mr_number'], ast_position=candidate['original_AST_position'],
                   p1_sha256=w['p1_sha256'], construction_oracle=str(oracle.relative_to(ROOT)),
                   construction_oracle_sha256=candidate['oracle_sha256'])
        groups[w['p1_sha256']].append(action.action_id)
        rows.append(row)
    index = {r['action_id']: r for r in rows}
    if (len(index), len(registry.ids), schema['dimension'], len({r['seed_id'] for r in rows})) != (10325, 52, 85, 100):
        raise ValueError('POOL_CARDINALITY')
    historical, incomplete, duplicates = {}, [], []
    roots = [B / name for name in ('integration_smoke', 'random_interface', 'linucb_interface')]
    roots.append(ROOT / 'evidence/stage7d/defect_exploration')
    roots.extend(path for path in (ROOT / 'evidence').iterdir()
                 if path.is_dir() and path.name not in ('stage7b', 'stage7d', 'stage8b'))
    for root in roots:
        for path in sorted(root.rglob('TestFeedback.json')):
            feedback = read(path)
            identity = feedback.get('action_id')
            if identity not in index:
                continue
            try:
                observation = checked_feedback(path.parent, index[identity], env)
                if not observation['execution_valid']:
                    raise ValueError('INVALID_HISTORICAL_EXECUTION')
                if identity in historical:
                    duplicates.append(observation)
                else:
                    historical[identity] = observation
            except (ValueError, KeyError, OSError) as exc:
                incomplete.append(dict(action_id=identity, path=str(path.relative_to(ROOT)), error=str(exc)))
    pending = [r['action_id'] for r in rows if r['action_id'] not in historical]
    artifacts = dict(candidate_inventory=rows, previously_executed_actions=list(historical.values()),
                     untested_actions=pending, incomplete_execution_records=incomplete,
                     duplicate_p1_analysis=dict(distinct_p1=len(groups), duplicate_groups=[g for g in groups.values() if len(g)>1],
                                                repeated_historical_observations=duplicates))
    hashes = {}
    for name, value in artifacts.items():
        path = BASE / (name + '.json')
        frozen(path, value)
        hashes[path.name] = hashfile(path)
    frozen(BASE / 'full_exploration_plan.json', dict(run_id=RUN, bindings=bindings, artifacts=hashes,
           action_ids=pending, previous=len(historical), unexplored=len(pending), flags=FLAGS,
           environment_sha256=hashfile(B / 'environment.json'), learning=False))
    print(f'Historical complete {len(historical)}, incomplete {len(incomplete)}, pending {len(pending)}', flush=True)


class BoundRegistry(Stage7BRegistry):
    def generate(self, action, *args, **kwargs):
        witness, data = super().generate(action, *args, **kwargs)
        if data is not None and digest(data) != self.expected_p1:
            raise ValueError('FROZEN_P1_CHANGED')
        return witness, data


def worker_init():
    global env, profile, registry
    env = read(B / 'environment.json')
    profile = read(B / 'integer_profile.json')
    registry = BoundRegistry(read(B / 'enabled_mr_registry.json'))


def execute(job):
    action, row = job
    folder = BASE / 'execution' / action.action_id
    result = folder / 'TestFeedback.json'
    registry.expected_p1 = row['p1_sha256']
    if folder.exists() and not result.exists():
        # Keep interrupted attempts and permit only the incomplete action to resume.
        recovery = BASE / 'interrupted'
        recovery.mkdir(exist_ok=True)
        folder.rename(recovery / f'{action.action_id}-{folder.stat().st_mtime_ns}')
    try:
        reused = result.exists()
        if not reused:
            online(action, folder, env, profile, RUN, registry=registry, evidence_kind=KIND)
        observation = checked_feedback(folder, row, env, kind=KIND)
        if observation['run_id'] != RUN:
            raise ValueError('EXPLORATION_RUN_ID')
        return dict(observation, reused=reused)
    except (ValueError, KeyError, OSError) as exc:
        detail = read(result).get('detail') if result.exists() else None
        return dict(action_id=action.action_id, error=f'{type(exc).__name__}: {exc}', detail=detail)


def verified_plan():
    plan = read(BASE / 'full_exploration_plan.json')
    if (plan['run_id'] != RUN or plan['flags'] != FLAGS
            or plan['environment_sha256'] != hashfile(B / 'environment.json')
            or any(hashfile(BASE / path) != sha for path, sha in plan['artifacts'].items())):
        raise ValueError('EXPLORATION_PLAN_INTEGRITY')
    return plan


def run(workers, limit):
    plan = verified_plan()
    rows = {r['action_id']: r for r in read(BASE / 'candidate_inventory.json')}
    actions, _, _, bindings, _ = inputs(B)
    if bindings != plan['bindings']:
        raise ValueError('POOL_CHANGED')
    action_map = {a.action_id: a for a in actions}
    jobs = [(action_map[i], rows[i]) for i in plan['action_ids'][:limit]]
    (BASE / 'execution').mkdir(exist_ok=True)
    with (BASE / '.writer.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dispatch(jobs, workers)


def dispatch(jobs, workers):
    with ProcessPoolExecutor(max_workers=workers, initializer=worker_init) as executor:
        for index, result in enumerate(executor.map(execute, jobs), 1):
            if 'error' in result:
                print(json.dumps(result), flush=True)
            if index % 100 == 0 or index == len(jobs):
                print(f'Processed {index}/{len(jobs)}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['prepare', 'run'])
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--limit', type=int)
    opts = parser.parse_args()
    if opts.phase == 'prepare':
        prepare()
    else:
        run(opts.workers, opts.limit)
