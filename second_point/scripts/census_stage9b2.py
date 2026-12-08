"""Inventory C11 calls in only the frozen engineering partition."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from clang.cindex import CursorKind
from edgm_second.c11_type_queries import ARITHMETIC_KINDS, compatibility, kind
from edgm_second.environment import PROJECT, probe_libclang
from edgm_second.function_call_analysis import DirectCallQueries
from edgm_second.source_edit import digest

BASE = PROJECT / 'evidence'
PARTITION = BASE / 'stage7b/seed_pool_partition.json'


def write(name, data):
    path = BASE / 'stage9b2' / name
    path.parent.mkdir(exist_ok=True)
    with path.open('x', encoding='utf-8') as output:
        json.dump(data, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write('\n')


def excerpt(ast, site):
    start, end = site['range']
    return ast.data[start:end].decode('utf-8', errors='replace')


def struct_layout_facts(ast):
    """Collect complete named main-file structs with observed layout facts."""
    result = {}
    for cursor in ast.nodes:
        if (cursor.kind != CursorKind.STRUCT_DECL or not cursor.spelling or not cursor.is_definition()
                or cursor.type.get_size() < 0 or cursor.type.get_align() < 0):
            continue
        fact = ast.fact(cursor.type)
        key = DirectCallQueries.identity_key(fact['levels'][0]['declaration_identity'])
        fields = [(field.get_field_offsetof(), field.get_bitfield_width() if field.is_bitfield() else None,
                   ast.fact(field.type)) for field in cursor.type.get_fields()]
        if all(offset >= 0 for offset, _, _ in fields):
            result[key] = (cursor.spelling, cursor.type.get_size(), cursor.type.get_align(), fields)
    return result


def same_observed_layout(left, right):
    return (left[1:3] == right[1:3] and len(left[3]) == len(right[3])
            and all(a[:2] == b[:2] and compatibility(a[2], b[2]).status == 'COMPATIBLE'
                    for a, b in zip(left[3], right[3])))


def scan(task):
    seed, runtime = task
    query = DirectCallQueries(seed['source'], runtime)
    ast = query.analysis
    if ast.source_sha256 != seed['sha256'] or digest(ast.path.read_bytes()) != seed['sha256']:
        raise ValueError(f"Source hash mismatch: {seed['seed_id']}")
    if query.queries.graph['status'] != 'OK':
        raise ValueError(f"AST failure: {seed['seed_id']}: {ast.diagnostics}")
    bins = defaultdict(Counter)
    identities, bindings, actual_decls, parameter_ids, definitions = [defaultdict(set) for _ in range(5)]
    examples, pointer_disagreements, structural_matches = {}, [], []
    layout = struct_layout_facts(ast)
    physical_arguments = defaultdict(set)
    for i, node in enumerate(ast.nodes):
        if node.kind != CursorKind.CALL_EXPR:
            continue
        row = query.call(i)
        identity = row['target']
        scope = 'unbound'
        if identity:
            key = query.identity_key(identity)
            path = Path(identity['file']) if identity['file'] else None
            if path == ast.path:
                scope = 'main'
            elif path and path.is_relative_to(runtime):
                scope = 'runtime'
            elif path and path.is_relative_to('/usr'):
                scope = 'system'
            else:
                scope = 'external_other'
            identities[scope].add(key)
            actual_decls[scope].add((identity['declaration_file'], identity['declaration_offset']))
            definition = row.get('definition')
            if definition:
                definitions[scope].add((definition['declaration_file'], definition['declaration_offset']))
        counts = bins[scope]
        counts['call_nodes'] += 1
        counts[f"call:{row['reason']}"] += 1
        if not identity:
            continue
        counts['bound_target_nodes'] += 1
        if row['resolution'] == 'direct':
            counts['direct_nodes'] += 1
        if row['status'] != 'KNOWN':
            continue
        bindings[scope].add((key, row['site']['offset'], tuple(row['site']['range'])))
        for arg in row['arguments']:
            decision = arg['decision']
            counts[f"conversion:{decision['status']}:{decision['reason']}"] += 1
            if not arg['signature']:
                continue
            counts['fixed_argument_sites'] += 1
            physical_arguments[scope].add((key, row['site']['offset'], tuple(row['site']['range']),
                                           arg['position']))
            signature = arg['signature']
            tag = kind(signature)
            counts[f'type:{tag}'] += 1
            if tag in ARITHMETIC_KINDS:
                counts['arithmetic_sites'] += 1
            if tag == 'RECORD':
                identity_kind = (signature['levels'][0].get('declaration_identity') or {}).get('kind', 'UNIDENTIFIED_RECORD')
                counts[identity_kind + '_sites'] += 1
                record = signature['levels'][0].get('declaration_identity')
                if scope == 'main' and identity_kind == 'STRUCT_DECL' and record and decision['status'] == 'ALLOWED':
                    record_key = query.identity_key(record)
                    if record_key in layout:
                        matches = [dict(tag=other[0], identity=other_key) for other_key, other in layout.items()
                                   if other_key != record_key and other[0] != layout[record_key][0]
                                   and same_observed_layout(layout[record_key], other)]
                        if matches:
                            structural_matches.append(dict(call=row['site'], function=identity,
                                position=arg['position'], struct=record, others=matches))
            if scope == 'main' and decision['status'] == 'DISALLOWED':
                pointer_disagreements.append(dict(call=row['site'], function=identity, argument=arg))
            if tag == 'POINTER':
                counts['pointer_sites'] += 1
            written = arg['written_parameter'] or signature
            if written['array_related'] or signature['array_related'] or arg['before']['array_related']:
                counts['array_related_sites'] += 1
            if arg['parameter_typedefs'] or arg['actual_typedefs']:
                counts['typedef_related_sites'] += 1
            if arg['parameter']:
                counts['parameter_binding_sites'] += 1
                binding = arg['parameter']
                parameter_ids[scope].add((binding['declaration_file'], binding['declaration_offset']))
            if scope == 'main':
                label = ('record' if tag == 'RECORD' else 'pointer' if tag == 'POINTER' else 'arithmetic')
                if label not in examples:
                    target = ast.nodes[identity['node']]
                    example = dict(callee=target.spelling, target=identity, declarations=row['declarations'],
                                   declaration_source=excerpt(ast, ast.location(identity['node'])).split('{', 1)[0].strip(),
                                   call_location=row['site'], call_source=excerpt(ast, row['site']),
                                   prototype=row['prototype'], arguments=row['arguments'])
                    for item in example['arguments']:
                        item['source'] = excerpt(ast, item['original_site'])
                    examples[label] = example
    for scope, counts in bins.items():
        calls_by_identity = Counter(key for key, _, _ in bindings[scope])
        counts['unique_prototyped_call_sites'] = len(bindings[scope])
        counts['unique_fixed_argument_sites'] = len(physical_arguments[scope])
        counts['targets_with_multiple_call_sites'] = sum(n > 1 for n in calls_by_identity.values())
    return dict(seed=seed['seed_id'], sha256=seed['sha256'], counts=bins,
                canonical_targets={k: sorted(v, key=str) for k, v in identities.items()},
                referenced_declarations={k: sorted(v, key=str) for k, v in actual_decls.items()},
                visible_target_definitions={k: sorted(v, key=str) for k, v in definitions.items()},
                bound_parameters={k: sorted(v, key=str) for k, v in parameter_ids.items()},
                main_functions=dict(declarations=sum(map(len, query.declarations.values())),
                                    definitions=sum(d['definition'] for group in query.declarations.values() for d in group),
                                    canonical=len(query.declarations),
                                    multiple_declarations=sum(len(v) > 1 for v in query.declarations.values())),
                examples=examples, disallowed=pointer_disagreements, layout_matches=structural_matches)


def main():
    partition = PARTITION.read_bytes()
    group = json.loads(partition)['groups']['engineering']
    if len(group) != 100 or len({s['seed_id'] for s in group}) != 100:
        raise ValueError('Expected exactly 100 engineering seeds')
    runtime = (PROJECT.parent / 'src/csmithedge/csmith/runtime').resolve()
    if not (runtime / 'csmith.h').is_file():
        raise ValueError('Csmith runtime header missing')
    with ProcessPoolExecutor(max_workers=4) as pool:
        per_seed = list(pool.map(scan, ((s, runtime) for s in group)))
    totals = defaultdict(Counter)
    seeds_by_scope = Counter()
    external_targets = defaultdict(set)
    external_parameters = defaultdict(set)
    external_declarations = defaultdict(set)
    definitions = defaultdict(set)
    functions = Counter()
    examples, disallowed, layout_matches = [], [], []
    for row in per_seed:
        functions.update(row['main_functions'])
        available = row.pop('examples')
        disallowed.extend(dict(seed=row['seed'], **x) for x in row.pop('disallowed'))
        layout_matches.extend(dict(seed=row['seed'], **x) for x in row.pop('layout_matches'))
        if available and len(examples) < 3:
            best = next(label for label in ('record', 'pointer', 'arithmetic') if label in available)
            examples.append(dict(seed=row['seed'], **available[best]))
        for scope, counts in row['counts'].items():
            totals[scope].update(counts)
            seeds_by_scope[scope] += 1
        for scope, keys in row['canonical_targets'].items():
            external_targets[scope].update(map(tuple, keys))
        for scope, keys in row['referenced_declarations'].items():
            external_declarations[scope].update(map(tuple, keys))
        for scope, keys in row['visible_target_definitions'].items():
            definitions[scope].update(map(tuple, keys))
        for scope, keys in row['bound_parameters'].items():
            external_parameters[scope].update(map(tuple, keys))
    libclang = probe_libclang()
    write('summary.json', dict(seeds=len(group), partition_sha256=digest(partition),
                                libclang_version=libclang['version'],
                                layout_match_sites=len(layout_matches),
                                layout_match_seeds=len({x['seed'] for x in layout_matches}),
                                main_record_argument_seeds=sum(
                                    bool(r['counts']['main'].get('type:RECORD')) for r in per_seed),
                                runtime_header_sha256=digest((runtime / 'csmith.h').read_bytes()),
                                calls=totals, seeds_by_scope=seeds_by_scope, main_functions=functions,
                                canonical_targets={k: len(v) for k, v in external_targets.items()},
                                referenced_declarations={k: len(v) for k, v in external_declarations.items()},
                                visible_target_definitions={k: len(definitions[k]) for k in external_targets},
                                bound_parameters={k: len(v) for k, v in external_parameters.items()}))
    write('per_seed.json', per_seed)
    write('examples.json', examples)
    write('struct_layout_matches.json', layout_matches)
    write('disallowed.json', disallowed)


if __name__ == '__main__':
    main()
