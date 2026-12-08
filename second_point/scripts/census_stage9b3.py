"""Read-only aggregate inventory for the 7B engineering partition."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from clang import cindex as c

from edgm_second.aggregate_analysis import AggregateQueries, modifiability, record_key
from edgm_second.c11_type_queries import ARRAY_KINDS, array_element, compatibility, kind, parameter_types, qualifiers
from edgm_second.environment import PROJECT, probe_libclang
from edgm_second.mr_member_const_aggregate_write import scan as historical_scan
from edgm_second.native_array_analysis import operator
from edgm_second.source_edit import digest

K = c.CursorKind
BASE = PROJECT / 'evidence'


def initializer(cursor):
    lib = c.conf.lib
    lookup = lib.clang_Cursor_getVarDeclInitializer
    lookup.argtypes, lookup.restype = [c.Cursor], c.Cursor
    lookup.errcheck = c.Cursor.from_cursor_result
    return lookup(cursor)


def census(task):
    seed, runtime = task
    q = AggregateQueries(seed['source'], runtime)
    ast = q.ast
    if ast.source_sha256 != seed['sha256'] or digest(ast.path.read_bytes()) != seed['sha256']:
        raise ValueError(f"Frozen source mismatch: {seed['seed_id']}")
    if q.queries.graph['status'] != 'OK':
        raise ValueError(f"AST error: {seed['seed_id']}")
    counts = Counter()
    depth = Counter()
    examples = {}
    uses = defaultdict(set)
    fields_seen = set()
    sites_seen = set()
    unresolved = Counter()

    def key_for(typ):
        if kind(typ) == 'RECORD':
            identity = typ['levels'][0].get('declaration_identity')
            return record_key(identity) if identity else None

    def keep(category, i, key, **facts):
        site = ast.location(i)
        site_key = (category, key, site['offset'], tuple(site['range']), facts.get('position'))
        if site_key in sites_seen:
            return
        sites_seen.add(site_key)
        counts[category] += 1
        if key:
            uses[key].add(site_key)
        if category not in examples:
            start, end = site['range']
            definition = q.definitions.get(key)
            if definition is not None:
                record_id = ast.index[definition]
                a, b = ast.extent(record_id)
                facts['record_definition'] = dict(site=ast.location(record_id),
                                                  source=ast.data[a:b].decode(),
                                                  fields=q.fields(q.records[key][0]))
            examples[category] = dict(site=site, identity=key, source=ast.data[start:end].decode(),
                                      **facts)

    def field_walk(identity, level, active):
        key = record_key(identity)
        if key in active:
            return level
        fields = q.fields(identity)
        if fields is None:
            return level
        deepest = level
        for field in fields:
            typ = field['type']
            original = typ
            while kind(typ) in ARRAY_KINDS:
                typ = array_element(typ)
            if level == 0:
                field_id = record_key(field['identity'])
                if field_id not in fields_seen:
                    fields_seen.add(field_id)
                    category = ('array_members' if kind(original) in ARRAY_KINDS else
                                'pointer_members' if kind(original) == 'POINTER' else
                                'record_members' if kind(original) == 'RECORD' else 'ordinary_members')
                    counts[category] += 1
                    if field['bitfield'] is not None:
                        counts['bitfield_members'] += 1
                    if kind(typ) == 'RECORD':
                        counts['by_value_record_members_including_arrays'] += 1
                    if 'const' in qualifiers(typ['levels'][0]):
                        counts['const_members'] += 1
                        counts['const:' + category] += 1
                    if category == 'pointer_members':
                        if 'const' in qualifiers(typ['levels'][0]):
                            counts['const_pointer_members'] += 1
                        elif not qualifiers(typ['levels'][0]) and 'const' in qualifiers(typ['levels'][1]):
                            counts['unqualified_pointer_to_const_members'] += 1
            deepest = max(deepest, level + 1)
            if key_for(typ):
                nested = typ['levels'][0]['declaration_identity']
                if record_key(nested) not in q.definitions:
                    unresolved['NESTED_RECORD_FIELDS_UNAVAILABLE'] += 1
                deepest = max(deepest, field_walk(nested, level+1, active | {key}))
        return deepest

    for key, declarations in q.records.items():
        counts[key[0]] += 1
        counts['record_declaration_nodes'] += len(declarations)
        if key in q.definitions:
            counts['complete_records'] += 1
            depth[field_walk(declarations[0], 0, set())] += 1
            definition = q.definitions[key]
            if definition.semantic_parent.kind == K.FUNCTION_DECL:
                counts['function_local_record_definitions'] += 1
            verdict = modifiability(ast.fact(definition.type), lvalue=True,
                                   record_fields=q.fields, complete=True)
            counts['hypothetical_unqualified_object:' + verdict['status']] += 1

    for ids in q.references.values():
        for i in ids:
            details = q.member(i)
            if details['status'] != 'KNOWN':
                unresolved[details['reason']] += 1
            node = ast.nodes[i]
            if (parent := node.referenced.semantic_parent) is not None:
                owner = record_key(ast.binding(parent))
                role = q.member_role(i)
                if role == 'UNKNOWN':
                    unresolved['MEMBER_ROLE_UNPROVED'] += 1
                verdict = q.expression(i)
                if verdict['status'] == 'UNKNOWN':
                    unresolved['MEMBER_' + verdict['reason']] += 1
                keep('member:' + role, i, owner, member=details, verdict=verdict)

    counts['unbound_member_nodes'] = (sum(n.kind == K.MEMBER_REF_EXPR for n in ast.nodes)
                                      - sum(map(len, q.references.values())))
    for i, node in enumerate(ast.nodes):
        if node.kind == K.VAR_DECL and node.type.get_canonical().kind == c.TypeKind.RECORD:
            init = initializer(node)
            if init is not None and (j := ast.index.get(init)) is not None:
                typ = ast.fact(node.type)
                keep('initialization', j, key_for(typ), declaration=ast.binding(node),
                     declaration_site=ast.location(i), type=typ)
            elif init is not None:
                unresolved['INITIALIZER_SITE_UNAVAILABLE'] += 1
        elif node.kind == K.BINARY_OPERATOR and node.type.get_canonical().kind == c.TypeKind.RECORD:
            children = ast.children[i]
            if operator(node, 'Binary') != '=':
                continue
            if len(children) != 2:
                unresolved['ASSIGNMENT_OPERANDS_UNAVAILABLE'] += 1
                continue
            left, right = map(ast.peel, children)
            verdict = q.expression(left)
            rtype = ast.fact(ast.nodes[right].type)
            relation = compatibility(parameter_types(verdict['type'])['signature'],
                                     parameter_types(rtype)['signature'])
            if verdict['status'] == 'UNKNOWN':
                unresolved[verdict['reason']] += 1
            if relation.status == 'UNKNOWN':
                unresolved[relation.reason] += 1
            counts['assignment:' + verdict['status']] += 1
            counts['assignment_lhs:' + ast.nodes[left].kind.name] += 1
            if relation.status == 'COMPATIBLE':
                counts['compatible_whole_assignments'] += 1
            keep('whole_assignment', i, key_for(verdict['type']), lhs=verdict, rhs=rtype,
                 lhs_binding=ast.binding(ast.nodes[left].referenced),
                 rhs_binding=ast.binding(ast.nodes[right].referenced),
                 compatibility=relation._asdict())
        elif node.kind == K.RETURN_STMT and len(ast.children[i]) == 1:
            typ = ast.fact(ast.nodes[ast.children[i][0]].type)
            if kind(typ) == 'RECORD':
                keep('return_by_value', i, key_for(typ), type=typ)

    for edge in q.queries.graph['edges']:
        if edge['kind'] != 'ARGUMENT_TO_PARAMETER':
            continue
        if kind(edge['adjusted']) != 'RECORD':
            if kind(edge['before']) == 'RECORD' and not edge['parameter']:
                unresolved['RECORD_ARGUMENT_PARAMETER_UNRESOLVED'] += 1
            continue
        i = edge['source']
        keep('argument_by_value', i, key_for(edge['adjusted']), target=edge['callee'],
             parameter=edge['parameter'], position=edge['position'], type=edge['adjusted'],
             before=edge['before'])
    counts['records_with_multiple_usage_sites'] = sum(len(v) > 1 for k, v in uses.items() if k in q.records)
    legacy = historical_scan(ast.path, runtime)
    counts['historical_scanner_candidates'] = len(legacy['candidates'])
    return dict(seed=seed['seed_id'], sha256=seed['sha256'], counts=counts, depth=depth,
                unknown=unresolved, historical_rejections=Counter(x['reason'] for x in legacy['rejected_fields']),
                examples=examples)


def main():
    partition = (BASE / 'stage7b/seed_pool_partition.json').read_bytes()
    engineering = json.loads(partition)['groups']['engineering']
    if len(engineering) != 100 or len({s['seed_id'] for s in engineering}) != 100:
        raise ValueError('Expected frozen engineering partition of 100 unique seeds')
    runtime = (PROJECT.parent / 'src/csmithedge/csmith/runtime').resolve()
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(census, ((seed, runtime) for seed in engineering)))
    totals = {key: Counter() for key in ('counts', 'depth', 'unknown', 'historical_rejections')}
    seed_counts = Counter()
    examples = []
    sample_categories = ('whole_assignment', 'initialization', 'member:WRITE', 'return_by_value',
                         'argument_by_value', 'member:READ')
    for row in rows:
        saved = row.pop('examples')
        for group, values in totals.items():
            values.update(row[group])
        seed_counts.update(key for key, n in row['counts'].items() if n)
        if len(examples) >= 3:
            continue
        for category in sample_categories:
            if category in saved and not any(x['category'] == category or x['seed'] == row['seed'] for x in examples):
                examples.append(dict(seed=row['seed'], sha256=row['sha256'], category=category,
                                     **saved[category]))
                break
    evidence = BASE / 'stage9b3'
    evidence.mkdir(exist_ok=True)
    summary = dict(seeds=len(rows), partition_sha256=digest(partition),
                   runtime_header_sha256=digest((runtime / 'csmith.h').read_bytes()),
                   libclang_version=probe_libclang()['version'], seeds_by_count=seed_counts, **totals)
    for name, obj in [('summary', summary), ('per_seed', rows), ('examples', examples)]:
        with (evidence / (name + '.json')).open('x', encoding='utf-8') as output:
            json.dump(obj, output, indent=2, sort_keys=True, ensure_ascii=False)
            output.write('\n')


if __name__ == '__main__':
    main()
