"""One fresh shared AST snapshot per frozen engineering seed."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.bitfield_queries import BitFieldQueries
from edgm_second.c11_type_queries import qualifiers
from edgm_second.environment import PROJECT, probe_libclang
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.native_array_analysis import operator
from edgm_second.semantic_profile import ASSIGNS
from edgm_second.source_edit import digest

BASE = PROJECT / 'evidence'


def scope(path, ast, runtime):
    if not path:
        return 'unbound'
    path = Path(path)
    if path == ast.path:
        return 'main'
    if path.is_relative_to(runtime):
        return 'runtime'
    return 'system' if path.is_relative_to('/usr') else 'external_other'


def analyze(task):
    seed, runtime, previous = task
    q = AggregateQueries(seed['source'], runtime)
    ast = q.ast
    graph = q.queries.graph
    if graph['status'] != 'OK' or ast.source_sha256 != seed['sha256']:
        raise ValueError(f"Frozen AST unavailable: {seed['seed_id']}")
    expr = ExpressionQueries(q)
    bitfields = BitFieldQueries(expr)
    counts = Counter()
    identities = defaultdict(set)
    examples = {}
    call_counts = Counter()
    expressions = set()

    def example(label, i, facts):
        if label in examples:
            return
        site = ast.location(i)
        a, b = site['range']
        examples[label] = dict(seed=seed['seed_id'], sha256=seed['sha256'],
                               site=site, source=ast.data[a:b].decode(), **facts)

    for i, decl in graph['declarations'].items():
        identity = decl['identity']
        counts['decl:' + identity['kind']] += 1
        identities[identity['kind']].add((identity['file'], identity['offset'], identity['usr']))
        counts['linkage:' + decl['linkage']] += 1
        parent = decl['lexical_parent']
        counts['lexical_parent:' + (ast.nodes[parent].kind.name if parent is not None else 'UNKNOWN')] += 1
        if ast.nodes[i].is_definition():
            counts['definitions:' + identity['kind']] += 1
        if identity['canonical_node'] is not None and identity['canonical_node'] != i:
            counts['redeclarations:' + identity['kind']] += 1
        for location, level in enumerate(decl['type']['levels']):
            counts[f"type_layer:{location}:{level['kind']}"] += 1
            for qualifier in qualifiers(level):
                counts[f'qualifier:{location}:{qualifier}'] += 1
        if identity['kind'] == 'FIELD_DECL':
            field = bitfields.field(i)
            if field['bitfield']:
                counts['bitfield:' + ('named' if field['named'] else 'unnamed')] += 1
                counts['bitfield_ice:' + field['ice']['status']] += 1
                counts['bitfield_width:' + field['constraint']['status']] += 1
                if len(field['uses']) > 1:
                    counts['bitfield_multiple_references'] += 1
                example('bitfield', i, {'facts': field})
        if identity['kind'] == 'FUNCTION_DECL':
            typ = ast.nodes[i].type.get_canonical()
            counts['function_type:' + typ.kind.name] += 1
            counts['function_return:' + typ.get_result().get_canonical().kind.name] += 1
            if typ.kind.name == 'FUNCTIONPROTO':
                counts.update('prototype_parameter:' + t.get_canonical().kind.name for t in typ.argument_types())

    interesting = {K.UNARY_OPERATOR, K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR,
                   K.ARRAY_SUBSCRIPT_EXPR, K.CALL_EXPR, K.MEMBER_REF_EXPR, K.CXX_UNARY_EXPR,
                   K.CSTYLE_CAST_EXPR, K.CONDITIONAL_OPERATOR, K.GENERIC_SELECTION_EXPR,
                   K.UNEXPOSED_EXPR}
    related_kinds = {'GOTO_STMT', 'SWITCH_STMT', 'CASE_STMT', 'DEFAULT_STMT',
                     'STATIC_ASSERT', 'COMPOUND_LITERAL_EXPR', 'INIT_LIST_EXPR',
                     'ALIGNED_ATTR', 'MEMBER_REF'}
    for i, node in enumerate(ast.nodes):
        if node.kind.name in related_kinds:
            counts['other_ast:' + node.kind.name] += 1
        if node.kind not in interesting:
            continue
        k = node.kind
        counts['expression_ast:' + k.name] += 1
        expressions.add((k.name, node.location.offset, *ast.extent(i)))
        if k == K.CALL_EXPR and ast.children[i]:
            resolution, target = ast.call_target(i, ast.children[i][0])
            identity = ast.binding(target)
            area = scope(identity['file'] if identity else None, ast, runtime)
            counts[f'call:{area}:{resolution}'] += 1
            if identity:
                call_counts[(area, identity['file'], identity['offset'], identity['usr'])] += 1
            if area == 'main':
                if 'call' not in examples:
                    example('call', i, {'facts': expr.operands(i), 'target': identity})
        elif k in {K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR, K.UNARY_OPERATOR}:
            op = operator(node, 'Unary' if k == K.UNARY_OPERATOR else 'Binary')
            counts[f'operator:{k.name}:{op}'] += 1
            if k != K.UNARY_OPERATOR and op in ASSIGNS:
                counts['assignment_operator'] += 1
            if k == K.UNARY_OPERATOR and op in {'&', '*'}:
                category = 'address' if op == '&' else 'indirection'
                if category not in examples and len(ast.children[i]) == 1:
                    child = ast.children[i][0]
                    example(category, i, {'facts': bitfields.operand(child) if op == '&' else expr.operands(i)})
        elif k == K.CXX_UNARY_EXPR:
            op = expr.special_operator(i)
            counts['type_trait:' + (op or 'UNKNOWN')] += 1
            operand = expr.sizeof_expression(i)
            if operand is not None:
                counts['sizeof_expression_operand'] += 1
                if 'sizeof' not in examples:
                    example('sizeof', i, {'facts': bitfields.operand(operand)})
            else:
                counts['type_trait_operand_unknown'] += 1
        elif k == K.UNEXPOSED_EXPR and len(ast.children[i]) == 1:
            child = ast.nodes[ast.children[i][0]]
            if node.type.get_canonical() != child.type.get_canonical():
                counts['observed_implicit_type_change'] += 1
        elif k in {K.ARRAY_SUBSCRIPT_EXPR, K.MEMBER_REF_EXPR, K.CSTYLE_CAST_EXPR, K.CONDITIONAL_OPERATOR}:
            label = k.name.lower()
            if label not in examples:
                example(label, i, {'facts': expr.operands(i),
                                   'member': q.member(i) if k == K.MEMBER_REF_EXPR else None})
    counts['distinct_expression_locations_by_kind'] = len(expressions)
    for (area, *_), n in call_counts.items():
        counts[f'call_target_instances:{area}'] += 1
        if n > 1:
            counts[f'call_targets_with_multiple_nodes:{area}'] += 1
    for edge in graph['edges']:
        relation = edge['kind']
        counts['edge:' + relation] += 1
        if relation == 'ARGUMENT_TO_PARAMETER':
            target = edge['callee']
            area = scope(target['file'] if target else None, ast, runtime)
            counts[f'argument:{area}:' + ('bound' if edge['parameter'] else 'unbound')] += 1
            if edge['adjusted']:
                counts[f'argument_signature:{area}:' + edge['adjusted']['levels'][0]['kind']] += 1
        if relation in {'TYPEDEF_REFERS_TO', 'REFERENCES_DECLARATION'}:
            area = scope(edge['binding']['file'], ast, runtime)
            counts[f'{relation}:{area}'] += 1

    if previous['sha256'] != ast.source_sha256:
        raise ValueError('Prior aggregate evidence does not match original source')
    if digest(ast.path.read_bytes()) != ast.source_sha256:
        raise ValueError('Source changed during semantic inventory')
    return dict(seed=seed['seed_id'], sha256=ast.source_sha256, counts=counts,
                unique_declarations={k: len(v) for k, v in identities.items()},
                target_identities=sorted(call_counts), aggregate_9b3=previous['counts'],
                aggregate_unknown_9b3=previous['unknown'], examples=examples)


def main():
    partition = (BASE / 'stage7b/seed_pool_partition.json').read_bytes()
    engineering = json.loads(partition)['groups']['engineering']
    if len(engineering) != 100 or len({e['seed_id'] for e in engineering}) != 100:
        raise ValueError('Expected 100 unique engineering seeds')
    runtime = (PROJECT.parent / 'src/csmithedge/csmith/runtime').resolve()
    previous_path = BASE / 'stage9b3/per_seed.json'
    raw = previous_path.read_bytes()
    previous = {r['seed']: r for r in json.loads(raw)}
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(analyze, ((s, runtime, previous[s['seed_id']]) for s in engineering)))
    totals, seeds, unique, aggregate = Counter(), Counter(), Counter(), Counter()
    examples, targets = {}, set()
    for row in rows:
        totals.update(row['counts'])
        aggregate.update(row['aggregate_9b3'])
        seeds.update(k for k, n in row['counts'].items() if n)
        unique.update(row['unique_declarations'])
        targets.update(tuple(t) for t in row['target_identities'])
        for key, value in row.pop('examples').items():
            examples.setdefault(key, value)
    out = BASE / 'stage9b_complete'
    out.mkdir(exist_ok=True)
    summary = dict(seeds=len(rows), partition_sha256=digest(partition), aggregate_9b3_sha256=digest(raw),
                   mode='ONE_FRESH_AST_PER_ENGINEERING_SEED_NO_PERSISTENT_CACHE',
                   runtime_header_sha256=digest((runtime / 'csmith.h').read_bytes()),
                   libclang=probe_libclang()['version'], totals=totals, aggregate_9b3_totals=aggregate,
                   seeds_by_count=seeds,
                   unique_main_declarations=unique, targets_by_scope=Counter(t[0] for t in targets))
    for name, value in [('profile_summary', summary), ('per_seed', rows), ('examples', examples)]:
        with (out / f'{name}.json').open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    main()
