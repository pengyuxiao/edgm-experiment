"""Join verified fixture evidence with read-only native rule demonstrations."""
import csv
import json
from collections import Counter
from pathlib import Path

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.bitfield_queries import BitFieldQueries
from edgm_second.environment import PROJECT
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.function_call_analysis import DirectCallQueries
from edgm_second.semantic_adaptation import RULES, judge
from edgm_second.source_edit import digest

BASE = PROJECT / 'evidence'
OUT = BASE / 'stage9c'
DOCS = PROJECT / 'docs'
GROUPS = {
    1: (4,5,11,12,19,33,48,49),
    2: (2,3,6,7,8,9,10,16,17,20,50,51,57),
    3: (1,35,36,37,38,39,40,41,59),
    4: (13,14,15,18,29,30,31,32,34,42,43,44,45,46,47,58),
    5: (21,22,23,24,25,26,27,28,52,53,54,55,56,60),
}


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, ensure_ascii=False, indent=2)
        stream.write('\n')


def examples():
    rows = load(BASE / 'stage7b/seed_pool_partition.json')['groups']['engineering']
    frozen = {x['seed_id']: x for x in rows}
    samples = load(BASE / 'stage9b_complete/examples.json')
    aggregate = next(x for x in load(BASE / 'stage9b3/examples.json') if x['category']=='whole_assignment')
    call = next(x for x in load(BASE / 'stage9b2/examples.json')
                if any(a['signature']['levels'][0]['kind'] == 'RECORD'
                       and a['signature']['levels'][0]['declaration_identity']['kind'] == 'STRUCT_DECL'
                       for a in x['arguments']))
    runtime = load(OUT / 'summary.json')['verified_environment']['runtime']
    width = load(OUT / 'target_profile.json')['width']
    cache = {}
    result = []
    for mr, sample in [('MR04', samples['indirection']), ('MR05', samples['array_subscript_expr']),
                       ('MR03', aggregate), ('MR07', call), ('MR35', samples['bitfield'])]:
        seed = frozen[sample['seed']]
        path = Path(seed['source'])
        expected = seed['sha256']
        if digest(path.read_bytes()) != expected or sample.get('sha256', expected) != expected:
            raise ValueError('Frozen engineering source mismatch')
        if mr == 'MR07':
            calls = DirectCallQueries(path, runtime)
            q = calls.queries
            ast = calls.analysis
            at = sample['call_location']
        else:
            if path not in cache:
                cache[path] = AggregateQueries(path, runtime)
            aggregates = cache[path]
            q, ast = aggregates.queries, aggregates.ast
            ex = ExpressionQueries(aggregates)
            at = sample['site']
        if ast.source_sha256 != expected or q.graph['status'] != 'OK':
            raise ValueError('Native source AST not proved')
        candidates = [i for i, n in enumerate(ast.nodes) if n.kind.name == at['kind']
                      and ast.extent(i) == at['range'] and n.location.offset == at['offset']]
        if len(candidates) != 1:
            raise ValueError(f'Stored AST point cannot be uniquely replayed: {mr}')
        i = candidates[0]
        declaration = None
        resolver = None
        if mr == 'MR04':
            operand = ex.operands(i)['operands'][0]
            facts = dict(operand=operand['before'])
            declaration = operand['binding']
        elif mr == 'MR05':
            facts = dict(operands=q.subscript_operands(i))
            declaration = next(e['binding'] for e in q.graph['edges'] if e['kind'] == 'SUBSCRIPT_BASE'
                               and e['source'] == i)
        elif mr == 'MR03':
            lhs = ast.peel(ast.children[i][0])
            check = aggregates.expression(lhs)
            facts = {k: check[k] for k in ('type', 'lvalue', 'complete')}
            resolver = aggregates.fields
        elif mr == 'MR07':
            bound = calls.call(i)
            argument = next(a for a in bound['arguments']
                            if a['signature']['levels'][0]['kind'] == 'RECORD')
            facts = dict(formal=argument['signature'], actual=argument['before'],
                         direct_prototype=bound['status'] == 'KNOWN')
            declaration = bound['target']
        else:
            field = BitFieldQueries(ex).field(i)
            facts = dict(expression=dict(form='literal', value=field['ice']['value']),
                         type_kind=field['type']['levels'][0]['kind'], named=field['named'],
                         max_width=width)
            declaration = field['identity']
        result.append(judge(mr, facts, record_fields=resolver, declaration=declaration,
                            source=dict(seed=seed['seed_id'], sha256=expected, path=str(path)),
                            uses=[at], root=dict(kind='ORIGINAL_DIRECT_SYNTAX', source_site=at)))
    return result


def main():
    native = examples()
    save(OUT / 'native_local_proofs.json', native)
    plan = load(OUT / 'frozen_plan.json')['cases']
    tested = {x['mr']: x for x in plan}
    observations = load(OUT / 'observations.json')
    status_counts = Counter()
    admission = load(BASE / 'stage9b_complete/admission_audit.json')
    group_map = {f'MR{n:02}': g for g, values in GROUPS.items() for n in values}
    assert len(group_map) == sum(map(len, GROUPS.values())) == 60
    with (DOCS / 'MR_SEMANTIC_CAPABILITY_MATRIX_V2.csv').open(encoding='utf-8-sig', newline='') as stream:
        baseline = list(csv.DictReader(stream))
    statuses = []
    for row in baseline:
        mr = row['原始编号']
        group = group_map[mr]
        linked = [x for x in observations if x['mr'] == mr and x['role'] == 'variant']
        demo = next((x for x in native if x['mr'] == mr), None)
        if linked:
            state = '受限适配与夹具验证'
        elif mr in RULES:
            state = '局部规则适配；没有本阶段诊断夹具'
        elif mr in {'MR14', 'MR23', 'MR34', 'MR41', 'MR45', 'MR46', 'MR55', 'MR56'}:
            state = '历史隔离；当前仍缺诊断合同或标准模式证据'
        else:
            state = '保留历史实现；无本阶段独立策略入口'
        status_counts[(group, state)] += 1
        audit = admission[mr]
        statuses.append({
            'MR': mr, '名称': row['原始名称'], '组': group, 'C11规则': row['C11条款'],
            '复用接口': row['实现位置'],
            '新增特定规则': RULES.get(mr, '没有新的规则实现'),
            '实现入口': 'semantic_adaptation.judge' if mr in RULES else row['实现位置'],
            '历史准入分类': '；'.join(audit[k] for k in ('B_independent_proof','C_implementation_restrictions',
                                                    'D_missing_evidence','E_assumption_for_review')),
            '本阶段适用范围': '固定合法夹具的局部约束' if linked else '受限类型事实/原始结构；未生成测试',
            '独立语义判定': 'ALLOWED/DISALLOWED/UNKNOWN，按规则分开' if mr in RULES else '没有新增规则级判定',
            '原生结构': row['已观察原始结构'],
            '实际适用结构': '原生编辑准入未执行；不是新增原生候选',
            '合法夹具验证': '两款编译器接受；冻结语义证据通过' if mr in tested else '没有新增实际编译夹具',
            '工程种子验证': f"本地语义 {demo['status']}；未编译变换" if demo else '未新增验证；见历史证据',
            '诊断观察': '；'.join(f"{r['compiler']}:{r['strict']['status']}" for r in linked) or '未新增观测',
            '历史状态': row['历史验证状态（工作簿）'],
            '当前状态': state, '剩余限制': row['证明边界'] + '；' + row['当前缺失的分析'],
            '后续建议': row['后续适配建议'],
            '证据': f'stage9c/frozen_plan.json#{mr}；stage9c/observations.json#{mr}' if linked
                    else f'stage9b_complete/admission_audit.json#{mr}；矩阵 V2',
        })
    with (DOCS / 'MR_SEMANTIC_IMPLEMENTATION_STATUS_V3.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, statuses[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(statuses)
    groups = {}
    for group, members in GROUPS.items():
        group_ids = {f'MR{x:02}' for x in members}
        adapters = group_ids & RULES.keys()
        diagnosis = group_ids & tested.keys()
        groups[group] = dict(total=len(members), adapters=sorted(adapters),
                            independent_verified=sorted(adapters),
                            actual_fixture_diagnostics=sorted(diagnosis), new_native_compiled=0,
                            native_local_examples=sorted({x['mr'] for x in native} & group_ids),
                            no_adapter=sorted(group_ids-adapters),
                            statuses={s: n for (g,s), n in status_counts.items() if g == group})
    save(OUT / 'group_status.json', groups)


if __name__ == '__main__':
    main()
