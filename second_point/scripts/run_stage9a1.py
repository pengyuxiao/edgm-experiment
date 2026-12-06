"""Inventory the frozen engineering partition without creating C programs."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess

from edgm_second.environment import PROJECT, inspect_environment, load_config
from edgm_second.native_array_analysis import analyze_file
from edgm_second.source_edit import digest

OUTPUT = PROJECT / 'evidence/stage9a1'
PARTITION = PROJECT / 'evidence/stage7b/seed_pool_partition.json'
BASELINE = '54163ae9c7e8db46945ec0418d53f2d79cf6ca8f'
CASE_RULE = 'First occurrence in seed ID and AST order for each declaration structure and relation kind.'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=PROJECT.parent, text=True)


def write(name, value):
    (OUTPUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + '\n')


def proof(groups, env):
    entries = {Path(row['source']): row['sha256'] for rows in groups.values() for row in rows}
    tool_paths = [env['libclang']['binding_path'], *env['libclang']['loaded_library_paths'],
                  *(row['path'] for row in env['compilers'].values()), env['runtime']['header']]
    hashes = {str(p): digest(p.read_bytes()) for p in (*entries, *map(Path, tool_paths))}
    changed = [str(p) for p, expected in entries.items() if hashes[str(p)] != expected]
    tracked_diff = git('diff', '--no-ext-diff', '--binary', BASELINE, '--',
                       '.', ':(exclude)second_point/evidence/stage9a1',
                       ':(exclude)second_point/src/edgm_second/native_array_analysis.py',
                       ':(exclude)second_point/scripts/run_stage9a1.py',
                       ':(exclude)second_point/tests/test_native_array_analysis.py',
                       ':(exclude)second_point/docs/STAGE9A1_NATIVE_ARRAY_SEMANTIC_ANALYSIS.md')
    return dict(hashes=hashes, changed_seeds=changed, tracked_diff_sha256=digest(tracked_diff.encode()),
                tracked_diff_summary=git('diff', '--name-status', BASELINE).splitlines())


def scan(task):
    row, runtime = task
    graph = analyze_file(row['source'], runtime)
    if graph['sha256'] != row['sha256']:
        raise ValueError(f'Engineering seed changed: {row["seed_id"]}')
    return row['seed_id'], graph


def summarize(graph):
    declarations = graph['declarations']
    edges = graph['edges']
    arrays = {i: d for i, d in declarations.items() if d['type']['rank'] and
              d['identity']['kind'] in {'VAR_DECL', 'PARM_DECL', 'FIELD_DECL'}}
    by_decl, by_site = defaultdict(set), defaultdict(set)
    blockers = defaultdict(set)
    referenced = {}
    for edge in edges:
        if edge['kind'] in {'REFERENCES_DECLARATION', 'TYPEDEF_REFERS_TO'}:
            referenced[edge['source']] = edge['target']
    for limit in graph['limitations']:
        i, reason = limit['node'], limit['reason']
        by_site['limit:' + reason].add(i)
        i = referenced.get(i, i)
        if i in arrays:
            blockers[i].add(reason)
    for i, d in arrays.items():
        fact = d['type']
        by_decl['array_declarations'].add(i)
        by_decl['rank:' + str(min(fact['rank'], 3))].add(i)
        by_decl['element:' + fact['levels'][fact['rank']]['kind']].add(i)
        for level in fact['levels'][:fact['rank']]:
            by_decl['bound:' + level['kind']].add(i)
        # A referenced typedef or a redeclared array can carry dependencies
        # beyond this declaration occurrence.
        if d['identity']['canonical_node'] is None:
            blockers[i].add('CANONICAL_DECLARATION_OUTSIDE_MAIN_FILE')
    for i, d in declarations.items():
        kind = d['identity']['kind']
        if d['type']['array_related']:
            by_decl['array_related:' + kind].add(i)
        if d['type']['array_related'] and d['type']['levels'][0]['kind'] == 'POINTER':
            by_decl['pointer_to_array_related_type'].add(i)
        if i in arrays and d['type']['levels'][d['type']['rank']]['kind'] == 'POINTER':
            by_decl['array_of_pointer'].add(i)

    relations = Counter()
    for edge in edges:
        source, target, kind = edge['source'], edge['target'], edge['kind']
        relations[kind] += 1
        if kind != 'DECLARES_TYPE':
            by_site[kind].add(source)
        if kind == 'SUBSCRIPT_RESULT_TYPE':
            by_site['subscript:multi' if edge['depth'] > 1 else 'subscript:depth_one'].add(source)
            if not edge['type']['rank']:
                access = edge['access']
                if access == 'read_write':
                    by_site['element:read'].add(source)
                    by_site['element:write'].add(source)
                else:
                    by_site['element:' + access].add(source)
        if kind == 'ARGUMENT_TO_PARAMETER':
            if edge['parameter'] and edge['adjusted']:
                by_site['argument:resolved_parameter'].add(source)
            if edge['before']['array_related'] or edge['after']['array_related']:
                by_site['argument:array_related'].add(source)
        if kind in {'ADDRESS_OF', 'POINTER_INITIALIZATION', 'POINTER_ASSIGNMENT', 'ARGUMENT_TO_PARAMETER'}:
            binding = edge.get('binding')
            if binding and binding['node'] in arrays:
                blockers[binding['node']].add('ADDRESS_OR_POINTER_FLOW_NOT_CLOSED')
        if kind == 'ARRAY_TO_POINTER_CONVERSION' and source in referenced and referenced[source] in arrays:
            # An immediate subscript consumes the conversion locally. Other
            # pointer uses are outside the direct syntactic closure.
            if edge.get('consumer') != 'ARRAY_SUBSCRIPT_EXPR':
                blockers[referenced[source]].add('ARRAY_DECAY_FLOW_NOT_CLOSED')
    for i in arrays:
        by_decl['closure:limited' if blockers[i] else 'closure:direct'].add(i)
        for reason in blockers[i]:
            by_decl['closure_reason:' + reason].add(i)
    graph['declaration_closure'] = {i: sorted(blockers[i]) for i in arrays}
    return dict(status=graph['status'], declarations={k: len(v) for k, v in by_decl.items()},
                use_sites={k: len(v) for k, v in by_site.items()}, edges=dict(relations))


def main():
    raw = PARTITION.read_bytes()
    groups = json.loads(raw)['groups']
    seeds = sorted(groups['engineering'], key=lambda r: r['seed_id'])
    if len({row['seed_id'] for row in seeds}) != len(seeds) or len(seeds) != 100:
        raise ValueError('Expected exactly 100 distinct engineering seeds')
    env = inspect_environment(load_config())
    if (not env['ready'] or '18.1.3' not in env['libclang']['version']
            or env['compilers']['gcc']['expected_version'] != '15.1.0'
            or env['compilers']['clang']['expected_version'] != '22.1.0'):
        raise ValueError('Unexpected toolchain')
    OUTPUT.mkdir(exist_ok=True, parents=True)
    write('environment.json', env)
    before = proof(groups, env)
    write('scope.json', dict(baseline=BASELINE, head=git('rev-parse', 'HEAD').strip(),
          git_status=git('status', '--short', '--branch', '--untracked-files=normal').splitlines(),
          partition_sha256=digest(raw), engineering=[row['seed_id'] for row in seeds],
          case_rule=CASE_RULE, command='PYTHONPATH=second_point/src python3 second_point/scripts/run_stage9a1.py'))
    totals, seed_counts = defaultdict(Counter), defaultdict(Counter)
    per_seed = {}
    cases = {}
    with ProcessPoolExecutor(max_workers=5) as pool, gzip.GzipFile(
            OUTPUT / 'graphs.jsonl.gz', 'wb', mtime=0) as output:
        for seed, graph in pool.map(scan, ((row, env['runtime']['path']) for row in seeds)):
            stats = per_seed[seed] = summarize(graph)
            for dimension in ('declarations', 'use_sites', 'edges'):
                totals[dimension].update(stats[dimension])
                seed_counts[dimension].update(stats[dimension].keys())
            for i, declaration in graph['declarations'].items():
                fact = declaration['type']
                if fact['array_related']:
                    label = '/'.join([declaration['identity']['kind']] +
                                     [l['kind'] for l in fact['levels'] if 'next' in l])
                    cases.setdefault(label, dict(seed=seed, node=i, site=graph['sites'][i],
                                                 declaration=declaration))
            for e in graph['edges']:
                if e['kind'] not in {'DECLARES_TYPE', 'FUNCTION_PARAMETER'}:
                    label = e['kind'] + (':' + e['resolution'] if 'resolution' in e else '')
                    cases.setdefault(label, dict(seed=seed, site=graph['sites'][e['source']], edge=e))
            output.write((json.dumps(dict(seed=seed, **graph), ensure_ascii=False) + '\n').encode())
    write('per_seed.json', per_seed)
    write('summary.json', dict(statuses=Counter(s['status'] for s in per_seed.values()),
                                totals=totals, seeds_with_structure=seed_counts))
    write('cases.json', cases)
    after = proof(groups, env)
    passed = before == after and not after['changed_seeds']
    write('protection.json', dict(before=before, passed=passed, after=after))
    if not passed:
        raise ValueError('Read-only verification failed')


if __name__ == '__main__':
    main()
