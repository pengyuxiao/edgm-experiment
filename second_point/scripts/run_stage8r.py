"""Read-only diagnostic comparison and isolated, seeded legacy mutation pilot."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import importlib.util
import json
from pathlib import Path
import random
import sys

from edgm_second.context_run import ROOT, write
from edgm_second.stage7c import B, frozen, read
from edgm_second.stage8a import hashfile
from edgm_second.diagnostic_parser import parse
from edgm_second.environment import run_process

BASE = ROOT / 'evidence/stage8r'
REPO = ROOT.parent
ENV = read(B / 'environment.json')
FLAGS = ['-std=c11', '-fsyntax-only', '-w', '-I', ENV['runtime']['path']]
spec = importlib.util.spec_from_file_location('legacy_differ', REPO / 'scripts/48_compile_diff_errors_norm.py')
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
DEFAULT, RULES = legacy.load_diag_norm(REPO / 'config/diag_norm.yaml')
SEED = 20261206
ARMS = {
    'add_const_keep_writes_adv': ('insert_add_const_keep_writes_adv', 'MR03'),
    'array_to_pointer_keep_subscript_adv': ('mutate', 'MR05'),
    'binary_op_incompatible_adv': ('mutate', 'MR19'),
    'break_deref_lvalue_adv': ('insert_break_deref_lvalue_adv', 'MR04'),
    'move_decl_after_first_use_adv': ('mutate', 'MR42'),
    'redeclare_conflicting_type_adv': ('mutate', 'MR58'),
    'insert_typedef_chain_proto_conflict': ('insert_typedef_chain_proto_conflict', 'MR02'),
}


def project(compiler, diagnostics):
    """Pass text-observable fields to the original category mapper."""
    errors = []
    for item in diagnostics:
        if item['severity'] not in ('error', 'fatal error'):
            continue
        message = item['raw_message']
        errors.append(dict(category=legacy.map_category(compiler, {'message': message}, DEFAULT, RULES),
                           sev=legacy.norm_sev(item['severity']), file=item['file'], line=item['line'],
                           col=item['column'], code='', message=message, parse_status=item['parse_status']))
    return errors


def compare(processes, observations):
    errors = {c: project(c, diagnostics) for c, diagnostics in observations.items()}
    if any(p['status'] not in ('ok', 'nonzero') for p in processes.values()):
        return 'TOOL_FAILURE', errors
    if any(p['status'] == 'nonzero' and (not errors[c] or any(d['line'] is None for d in errors[c]))
           for c, p in processes.items()):
        return 'PARSE_INCOMPLETE', errors
    has_error = [bool(errors[c]) or processes[c]['returncode'] != 0 for c in ('gcc', 'clang')]
    if not any(has_error):
        return 'BOTH_ACCEPT', errors
    if all(has_error) and legacy.same_errors_doctor(errors['gcc'], errors['clang']):
        return 'BOTH_REJECT_CONSISTENT', errors
    return 'DIFFERENCE', errors


def audit_one(row):
    folder = ROOT / row['path']
    feedback_path = folder / 'TestFeedback.json'
    if (hashfile(feedback_path) != row['feedback_sha256']
            or hashfile(folder / 'P1.c') != row['p1_sha256']
            or hashfile(folder / 'Oracle.json') != row['oracle_sha256']):
        raise ValueError('HISTORICAL_IDENTITY')
    feedback = read(feedback_path)
    historical_comparisons = {compiler: entry['comparison']['status']
                              for compiler, entry in feedback['compiler_observations'].items()}
    if (historical_comparisons != row['comparisons'] or not feedback['oracle_valid']
            or not feedback['execution_valid'] or feedback['action_id'] != row['action_id']):
        raise ValueError('HISTORICAL_FEEDBACK_MISMATCH')
    processes = read(folder / 'compilation.json')
    source = folder / 'P1.c'
    original = source.read_bytes()
    obs = {}
    for c, proc in processes.items():
        raw = folder / (c + '.stderr.txt')
        if raw.read_text() != proc['stderr']:
            raise ValueError('STDERR_MISMATCH')
        obs[c] = parse(proc, c, ENV['compilers'][c]['expected_version'], str(raw),
                       {str(source): original})['diagnostics']
    status, errors = compare(processes, obs)
    locs = {c: {(d['file'], d['line'], d['col']) for d in ds} for c, ds in errors.items()}
    return dict(action_id=row['action_id'], seed_id=row['seed_id'], mr=row['mr'], p1_sha256=row['p1_sha256'],
                reference=row['path'], source=row['source'], oracle=row['comparisons'], legacy=status,
                errors=errors, same_coordinates=locs['gcc'] == locs['clang'],
                counts_equal=len(errors['gcc']) == len(errors['clang']),
                reasons=reasons(errors) if status == 'DIFFERENCE' else [])


def reasons(errors):
    a, b = (legacy._line_to_cats(errors[c]) for c in ('gcc', 'clang'))
    if not a or not b:
        return ['ONE_SIDE_ACCEPTS']
    if min(a) != min(b):
        return ['EARLIEST_LINE']
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return sorted({code for line, categories in small.items()
                   for code in (['LINE_WITHOUT_COUNTERPART'] if line not in big
                               else ['CATEGORY_NO_INTERSECTION'] if 'unknown' not in (categories | big[line])
                                    and not categories & big[line] else [])})


def dump_rows(name, rows):
    with (BASE / name).open('w') as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')


def offline():
    index = ROOT / 'evidence/stage8b/full_pool_observation_index.jsonl'
    rows = list(map(json.loads, index.read_text().splitlines()))
    if len({r['action_id'] for r in rows}) != 10325 or len(rows) != 10325:
        raise ValueError('EXPECTED_COMPLETE_POOL')
    with ProcessPoolExecutor(max_workers=5) as executor:
        results = list(executor.map(audit_one, rows, chunksize=15))
    diff = [r for r in results if r['legacy'] == 'DIFFERENCE']
    dump_rows('full_pool_crosscheck.jsonl', results)
    dump_rows('cross_detector_differences.jsonl', diff)
    write(BASE / 'offline_summary.json', dict(
        count=len(results), by_status=Counter(r['legacy'] for r in results),
        by_source=Counter(r['source'] for r in results),
        diff_by_mr=Counter(r['mr'] for r in diff), diff_by_reason=Counter(c for r in diff for c in r['reasons']),
        coordinate_set_differences=sum(not r['same_coordinates'] for r in results),
        error_count_differences=sum(not r['counts_equal'] for r in results),
        unknown=Counter(c for r in results for c in ('gcc', 'clang') for d in r['errors'][c]
                        if d['category']=='unknown'),
        all_oracle_normal=sum(set(r['oracle'].values())=={'NORMAL'} for r in results),
        old_norm_rules_loaded=len(RULES), source_index_sha256=hashfile(index), recompilations=0))


def plan():
    rows = read(B / 'candidate_pool.json')['valid_candidates']
    seeds = read(B / 'seed_pool_partition.json')['groups']['engineering']
    structure = defaultdict(set)
    for row in rows:
        p = row['original_AST_position']
        structure[row['seed_id']].add((p['kind'], p['operation']['kind'], p['function_name']=='main', p['operator']))
    rng = random.Random(SEED)
    rng.shuffle(seeds)
    selected, covered = [], set()
    for _ in range(20):
        seed = max(seeds, key=lambda s: (len(structure[s['seed_id']]-covered), len(structure[s['seed_id']])))
        seeds.remove(seed)
        selected.append(seed)
        covered.update(structure[seed['seed_id']])
    jobs = [dict(arm=arm, seed_id=s['seed_id'], source=s['source'], source_sha256=s['sha256'],
                 mutation_seed=rng.getrandbits(32), replicate=attempt)
            for s in selected for arm in ARMS for attempt in range(4)]
    frozen(BASE / 'pilot_plan.json', dict(seed=SEED, arms=ARMS, seeds=selected, jobs=jobs,
            selection='Greedy predecision AST-role/type/operation coverage, seeded ties', flags=FLAGS))


def mutate_job(job):
    import contextlib
    import importlib
    import io
    source = Path(job['source'])
    if hashfile(source) != job['source_sha256']:
        raise ValueError('SEED_CHANGED')
    folder = BASE / 'pilot' / job['seed_id'] / job['arm'] / str(job['replicate'])
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / 'record.json'
    if result.exists():
        return read(result)
    p1 = folder / 'P1.c'
    stdout = io.StringIO()
    row = dict(job, artifact=str(folder.relative_to(BASE)))
    try:
        module = importlib.import_module('edgm.mutators.' + job['arm'])
        fn = getattr(module, ARMS[job['arm']][0])
        opts = {'clang_args': ['-std=c11','-I',ENV['runtime']['path']]} if job['arm']=='binary_op_incompatible_adv' else {}
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout):
            reported = fn(str(source), str(p1), seed=job['mutation_seed'], **opts)
        row['generator_return'] = reported
        row['generation'] = 'CHANGED' if p1.is_file() and hashfile(p1) != job['source_sha256'] else 'NO_CHANGE'
    except Exception as exc:
        row.update(generation='GENERATOR_EXCEPTION', detail=f'{type(exc).__name__}: {exc}')
    (folder / 'generator.log').write_text(stdout.getvalue())
    if row['generation']=='CHANGED':
        row['p1_sha256'] = hashfile(p1)
        row['processes'] = {}
        diagnostics = {}
        for c in ('gcc','clang'):
            proc = run_process([ENV['compilers'][c]['path'], *FLAGS, str(p1)], 20)
            row['processes'][c] = proc
            raw = folder / (c + '.stderr.txt')
            raw.write_text(proc['stderr'])
            diagnostics[c] = parse(proc,c,ENV['compilers'][c]['expected_version'],str(raw),
                                   {str(p1):p1.read_bytes()})['diagnostics']
        row['legacy'], row['errors'] = compare(row['processes'], diagnostics)
        row['reasons'] = reasons(row['errors']) if row['legacy']=='DIFFERENCE' else []
    write(result,row)
    return row


def pilot():
    jobs = read(BASE / 'pilot_plan.json')['jobs']
    with ProcessPoolExecutor(max_workers=5) as executor:
        results = list(executor.map(mutate_job,jobs))
    dump_rows('pilot_observations.jsonl',results)
    unique = {}
    for row in results:
        if row['generation']=='CHANGED':
            unique.setdefault(row['p1_sha256'],row)
    write(BASE / 'pilot_summary.json',dict(
        attempts=len(results), generation=Counter(r['generation'] for r in results), unique_changed=len(unique),
        per_arm={arm: Counter(r.get('legacy',r['generation']) for r in results if r['arm']==arm) for arm in ARMS},
        unique_legacy=Counter(r['legacy'] for r in unique.values()),
        distinct_anomaly_patterns=len({(r['arm'],tuple(r['reasons']),tuple((c,tuple(sorted({d['category'] for d in errors}))) for c,errors in r['errors'].items()))
                                       for r in unique.values() if r['legacy']=='DIFFERENCE'})))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('phase',choices=['offline','plan','pilot'])
    {'offline':offline,'plan':plan,'pilot':pilot}[cli.parse_args().phase]()
