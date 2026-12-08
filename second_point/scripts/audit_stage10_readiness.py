"""Audit Stage 10 with saved source, frozen witnesses and raw diagnostics only."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.diagnostic_parser import byte_location
from edgm_second.environment import PROJECT
from edgm_second.execution_readiness import (
    FLAGS, capabilities, qualify_for_execution, replay_observation, verify_historical_action,
)
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.mr05_edit_validation import replay as native_witness_replay
from edgm_second.semantic_adaptation import RULES, judge
from edgm_second.source_edit import ByteEdit, digest
from edgm_second.stage7b_registry import Stage7BRegistry

E = PROJECT / 'evidence'
OUT = E / 'stage10'


def load(path):
    return json.loads(path.read_bytes())


def save(name, payload):
    with (OUT / name).open('x', encoding='utf-8') as file:
        json.dump(payload, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write('\n')


def require(value, reason):
    if not value:
        raise ValueError(reason)


def checked(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, f'EVIDENCE_HASH_MISMATCH:{path.name}')
    return raw


def replay_9c():
    base = E / 'stage9c'
    barrier = load(base / 'pre_execution.json')
    raw = checked(base / 'frozen_plan.json', barrier['plan_sha256'])
    plan = json.loads(raw)
    summary = load(base / 'summary.json')
    require(summary['frozen_plan_sha256'] == digest(raw)
            and summary['verified_environment'] == plan['environment'], '9C_PLAN_BINDING')
    obs = load(base / 'observations.json')
    index = {(x['mr'], x['role'], x['compiler']):x for x in obs}
    require(len(obs) == len(index) == 4 * len(plan['cases']), '9C_RECEIPT_COVERAGE')
    results = []
    for case in plan['cases']:
        for side in ('control', 'variant'):
            item = case[side]
            path = Path(item['path'])
            checked(path, item['sha256'])
            require(barrier['verified_sources'][str(path)] == item['sha256'], '9C_SOURCE_BARRIER')
            prediction = item['prediction']
            dependencies = {tuple(v['identity'].get(k) for k in ('kind','file','offset','usr')): v['fields']
                            for v in prediction['record_dependencies']}

            def resolver(identity):
                return dependencies.get(tuple(identity.get(k) for k in ('kind','file','offset','usr')))

            ruling = judge(case['mr'], prediction['facts'], record_fields=resolver)
            require((ruling['status'], ruling['reason']) == (prediction['status'], prediction['reason']),
                    '9C_SEMANTIC_REPLAY_MISMATCH')
            for compiler in ('gcc', 'clang'):
                stored = index[(case['mr'], side, compiler)]
                view = case['expected_diagnostics'] if side == 'variant' else dict(category=None, targets=[])
                executable = next(p for p in plan['environment']['files'] if Path(p).name == compiler or Path(p).name.startswith(compiler + '-'))
                result = replay_observation(source_path=path, source_sha256=item['sha256'], oracle=view,
                          process=stored['process'], compiler=compiler, executable=executable,
                          reference=stored['observed']['raw_output_reference'])
                require(result['strict'] == stored['strict'] and result['parsed'] == stored['observed'],
                        '9C_COMPARISON_REPLAY_MISMATCH')
                results.append(dict(mr=case['mr'], role=side, compiler=compiler,
                                    source_sha256=item['sha256'], raw_receipt_sha256=digest(
                                    json.dumps(stored['process'], sort_keys=True).encode()),
                                    status=result['strict']['status'],
                                    reasons=result['strict']['anomaly_types'],
                                    positive_production_eligible=False))
    return plan, index, results


def replay_native(engineering):
    base = E / 'stage9a5'
    pre = load(base / 'precompile_manifest.json')
    selection = json.loads(checked(base / 'selection.json', pre['selection_sha256']))
    selected = {x['id']:x for x in selection['actions']}
    require(len(selected)==len(pre['actions'])==24,'NATIVE_SELECTION_IDENTITY')
    env = load(base / 'environment.json')
    runtime = env['runtime']['path']
    results = []
    for item in pre['actions']:
        action = selected[item['id']]
        folder = base / 'actions' / item['id']
        barrier_hash = item['barrier_sha256']
        barrier = json.loads(checked(folder / 'barrier.json', barrier_hash))
        require(item['admitted'] and barrier['admitted'] and tuple(barrier['flags']) == FLAGS,
                'NATIVE_BARRIER_INVALID')
        witness = json.loads(checked(folder / 'Oracle.json', barrier['oracle_sha256']))
        admission = json.loads(checked(folder / 'admission.json', barrier['admission_sha256']))
        path, p0 = folder / 'P1.c', folder / 'P0.c'
        mutated = checked(path, barrier['p1_sha256'])
        checked(p0, barrier['p0_sha256'])
        seed = engineering[action['seed']]
        require((action['source'], action['sha256']) == (seed['source'], seed['sha256'])
                and witness['source_sha256'] == barrier['p0_sha256'] == seed['sha256']
                and witness['p1_sha256'] == action['p1_sha256'], 'NATIVE_SOURCE_IDENTITY')
        checked(Path(seed['source']), seed['sha256'])
        require(native_witness_replay(seed['source'], runtime, witness, path, mutated),
                'NATIVE_ORACLE_REPLAY_MISMATCH')
        require(len(witness['controls']) == 2, 'NATIVE_CONTROL_COVERAGE')
        for name, control in witness['controls'].items():
            checked(folder / (name+'.c'), control['sha256'])
        require(admission, 'NATIVE_ADMISSION_MISSING')
        receipts = load(folder / 'receipts.json')
        require(receipts['barrier_sha256'] == barrier_hash, 'NATIVE_RECEIPT_BINDING')
        for compiler, process in receipts['processes'].items():
            result = replay_observation(source_path=path, source_sha256=barrier['p1_sha256'],
                      oracle=witness, process=process, compiler=compiler,
                      executable=env['compilers'][compiler]['path'], runtime=runtime,
                      reference='receipts.json')
            require(result['strict'] == receipts['comparisons'][compiler]
                    and result['parsed'] == receipts['views'][compiler], 'NATIVE_COMPARISON_MISMATCH')
            results.append(dict(action=item['id'], seed=action['seed'], compiler=compiler,
                                status=result['strict']['status'], barrier_sha256=barrier_hash,
                                receipt_sha256=digest((folder/'receipts.json').read_bytes()),
                                target_count=len(witness['targets']), positive_production_eligible=False))
    return results


def replay_legacy(registry, engineering):
    base = E / 'stage8b'
    env = load(base / 'environment_snapshot.json')['environment']
    if 'compilers' not in env:
        env = load(E / 'stage7b/environment.json')
    counts = Counter()
    known = set()
    samples, verified_actions = [], []
    for line in (base / 'full_pool_observation_index.jsonl').read_text().splitlines():
        row = json.loads(line)
        require(row['action_id'] not in known, 'LEGACY_DUPLICATE_ACTION')
        known.add(row['action_id'])
        require(row['seed_id'] in engineering, 'LEGACY_OUTSIDE_ENGINEERING')
        if row['oracle_valid'] and row['execution_valid'] and row['status'] == 'NORMAL':
            counts[row['mr']] += 1
        if row['mr'] not in {'MR01','MR05','MR07','MR37','MR59'} or any(x['mr']==row['mr'] for x in samples):
            continue
        folder = PROJECT / row['path']
        oracle_bytes = checked(folder / 'Oracle.json', row['oracle_sha256'])
        witness = json.loads(oracle_bytes)
        feedback = json.loads(checked(folder / 'TestFeedback.json', row['feedback_sha256']))
        barrier = load(folder / 'oracle_before_compilation.json')
        require(barrier['oracle_sha256']==row['oracle_sha256'] and barrier['persisted_before_P1_compilation']
                and barrier['replay'] and feedback['action_id']==row['action_id']
                and feedback['seed_id']==row['seed_id']
                and witness['mr_id']==feedback['mr_id']
                and witness['s_sha256']==engineering[row['seed_id']]['sha256']
                and witness['p1_sha256']==row['p1_sha256'], 'LEGACY_LINKAGE')
        path = Path(witness['p1_file'])
        checked(path, row['p1_sha256'])
        checked(Path(witness['s_file']), witness['s_sha256'])
        checked(Path(witness['p0_file']), witness['p0_sha256'])
        admission = load(folder/'P0_validation.json')
        verified = verify_historical_action(row, witness, oracle_bytes, barrier, admission,
                                            engineering[row['seed_id']], registry)
        verified_actions.append(verified)
        view = registry.view(witness)
        processes = load(folder / 'compilation.json')
        observed = {}
        for compiler, process in processes.items():
            result = replay_observation(source_path=path, source_sha256=row['p1_sha256'], oracle=view,
                      process=process, compiler=compiler, executable=env['compilers'][compiler]['path'],
                      runtime=env['runtime']['path'], reference=str(folder / f'{compiler}.stderr.txt'),
                      rule_set=view.get('diagnostic_rule_set'), semantic_context=view.get('diagnostic_contexts'),
                      identifiers=view.get('identifiers'))
            require(result['strict']==feedback['compiler_observations'][compiler]['comparison'],
                    'LEGACY_COMPARISON_MISMATCH')
            observed[compiler] = result['strict']['status']
        samples.append(dict(mr=row['mr'], action=row['action_id'], seed=row['seed_id'],
                            statuses=observed, oracle_sha256=row['oracle_sha256'],
                            p1_sha256=row['p1_sha256'], locally_replayed=True,
                            positive_production_eligible=False))
    require(len(samples)==5 and len(known)==10325,'LEGACY_INDEX_INCOMPLETE')
    return counts, samples, verified_actions


def mr37(plan, receipts):
    case = next(x for x in plan['cases'] if x['mr']=='MR37')
    p0, p1 = [Path(case[k]['path']) for k in ('control','variant')]
    source = checked(p1, case['variant']['sha256'])
    original = checked(p0, case['control']['sha256'])
    ast_queries = AggregateQueries(p0, plan['environment']['runtime'])
    ast = ast_queries.ast
    expressions = ExpressionQueries(ast_queries)
    use, = [i for i,n in enumerate(ast.nodes) if n.kind == K.CXX_UNARY_EXPR]
    operand = expressions.operands(use)['operands'][0]
    field = ast.nodes[operand['binding']['node']]
    altered = AggregateQueries(p1, plan['environment']['runtime']).ast
    negative_field, = [n for n in altered.nodes if n.kind == K.FIELD_DECL and n.spelling == field.spelling]
    require(negative_field.is_bitfield(), 'MR37_NEGATIVE_FIELD_NOT_FOUND')
    e = case['edit']
    edit = ByteEdit(e['start'], e['end'], e['original'].encode(), e['replacement'].encode())
    require(edit.apply(original) == source, 'MR37_EDIT_MAP')
    point, start, end = [edit.map_offset(x) for x in
                         [operand['original_site']['offset'], *operand['original_site']['range']]]
    records = {}
    for compiler in ('gcc','clang'):
        stored = receipts[('MR37','variant',compiler)]
        error, = [d for d in stored['observed']['diagnostics'] if d['severity'] in ('error','fatal error')]
        display = byte_location(source,error['line'],error['column'],'display-column')
        byte = byte_location(source,error['line'],error['column'],'utf8-byte-column')
        require(display == byte == (error['byte_offset'],'EXACT'), 'MR37_COORDINATE_TRANSPORT')
        records[compiler] = dict(error=error, char=chr(source[byte[0]]),
                                 coordinate_agreement=True, strict=stored['strict'])
    line = source.splitlines()[1].decode()
    return dict(rule='6.5.3.4p1', control_member=ast_queries.member(operand['original']),
                control_operand=operand, variant_operand=dict(start=start,end=end,member_offset=point,
                    parenthesized_range=[edit.map_offset(x) for x in operand['site']['range']],
                    text=source[start:end].decode(), line=line,
                    field=altered.binding(negative_field), width=negative_field.get_bitfield_width()),
                original_oracle=case['expected_diagnostics'], compilers=records,
                disposition='EXACT_ANCHOR_SET_OMITS_ACTUAL_OPERAND_PARENTHESIS',
                confirmed_compiler_defect=False)


def public_cases():
    folder = E / 'stage8a'
    cases = [json.loads(l) for l in (folder / 'historical_bug_catalog.jsonl').read_text().splitlines()]
    observations = defaultdict(list)
    for line in (folder/'diagnostic_evidence.jsonl').read_text().splitlines():
        x = json.loads(line)
        observations[x['record_id']].append(x)
    eligibility = {x['record_id']:x for x in load(folder/'historical_positive_eligibility.json')}
    return [dict(record_id=x['record_id'], official_confirmation=x['developer_confirmation_status'],
                 confirmation_reference=x['confirmation_evidence'], reported_phenomenon=x['diagnostic_defect_category'],
                 reported_expected=x['expected_diagnostic'], affected_versions=x['affected_versions'],
                 fixed_versions=x['fixed_versions'], version_binding=[dict(tool=o['tool'], role=o['role'],
                     mode=o['mode'], verified=o['version_binding_verified'], result=o['result'],
                     artifact=o['artifact']) for o in observations[x['record_id']]],
                 positive_gate=eligibility[x['record_id']], current_contract='C11 exact error/fatal; local modes may differ',
                 new_defect=False) for x in cases]


def feature_map():
    schema = load(E / 'stage7b/feature_schema.json')
    meanings = {
        'mr_number':('复用','已知历史 MR one-hot；新版模式、资格及版本域缺失'),
        'core_flow':('部分复用','历史配方流类别；与 wrapper 有语义交叠，未证明统计冗余'),
        'wrapper':('部分复用','历史载体类别；不能替代真实声明路径'),
        'input_kind':('部分复用','输入基础 kind；不编码派生层、界或限定位置'),
        'expression_kind':('复用','AST 表达式种类；不含 C11 规则结果和操作数角色'),
        'operator_group':('部分复用','粗粒度运算组；不包含每个操作数类型或转换'),
        'function_role':('复用','main/ordinary；不保存真实函数声明或多个调用绑定'),
        'call_type_depth':('部分复用','深度；无法恢复原型参数列表或调整链'),
        'record_depth':('部分复用','包含深度；不区分成员 const 层和指针来源'),
        'related_declarations':('部分复用','邻接数量；不含 canonical 身份及闭合'),
        'related_reference_edges':('部分复用','数量；不含重声明同一实体或根因'),
        'target_count':('部分复用','证据目标基数，不等于独立根因；禁止用事后统计回填'),
        'in_call_argument':('复用','语法参数角色；不含形参兼容与赋值转换'),
    }
    for field in ('original_ast_depth','original_scope_depth','parameter_references','function_count',
                  'in_if_condition','control_dependency'):
        meanings[field]=('复用','历史结构计数或标志；无直接语义闭合或 UNKNOWN 原因')
    return dict(historical_dimension=schema['dimension'], dimensions=[dict(name=d['name'], field=d['field'],
                status=meanings[d['field']][0], mapping=meanings[d['field']][1]) for d in schema['dimensions']],
                missing=['真实声明端点及引用角色','数组与指针各层限定和形参调整',
                         '独立规则置信及 UNKNOWN 原因','共享根因与目标集合','源码资格及绑定环境'],
                not_reliably_encodable=['未知别名闭合','跨翻译单元影响','事后诊断和确认缺陷'],
                unchanged=True)


def main():
    OUT.mkdir(exist_ok=True)
    partition_path = E/'stage7b/seed_pool_partition.json'
    partition = load(partition_path)
    engineering = {x['seed_id']:x for x in partition['groups']['engineering']}
    require(len(engineering)==100,'ENGINEERING_COUNT')
    config = load(E/'stage7b/enabled_mr_registry.json')
    plan, receipts, fixtures = replay_9c()
    native = replay_native(engineering)
    historical_counts, legacy, verified_actions = replay_legacy(Stage7BRegistry(config), engineering)
    with (PROJECT/'docs/MR_SEMANTIC_IMPLEMENTATION_STATUS_V3.csv').open(encoding='utf-8-sig',newline='') as stream:
        rows = {x['MR']:x for x in csv.DictReader(stream)}
    catalog = capabilities(config, historical_counts, rows, RULES,
                          {x['mr'] for x in plan['cases']}, len(native)//2)
    for sample, action in zip(legacy, verified_actions):
        sample['executability_under_historical_profile'] = qualify_for_execution(
            catalog[action.mr], 'historical_v1', verified_action=action)
    history = public_cases()
    save('capabilities.json', catalog)
    save('offline_replay.json', dict(fixtures=fixtures, native=native, legacy=legacy,
         partition_sha256=digest(partition_path.read_bytes()), processed_engineering_pool_only=True))
    save('mr37_location.json', mr37(plan, receipts))
    save('historical_cases.json', history)
    save('feature_mapping.json', feature_map())


if __name__ == '__main__':
    main()
