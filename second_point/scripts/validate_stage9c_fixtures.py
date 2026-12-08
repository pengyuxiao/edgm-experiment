"""Freeze and observe only the named standalone C11 fixture pairs."""
import json
from collections import Counter
from pathlib import Path

from edgm_second import diagnostic_comparison, diagnostic_parser
from edgm_second.aggregate_analysis import AggregateQueries, K, record_key
from edgm_second.bitfield_validation import collect_integer_profile
from edgm_second.c11_type_queries import array_element
from edgm_second.environment import PROJECT, inspect_environment, load_config, run_process
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.native_array_analysis import operator
from edgm_second.semantic_adaptation import checked_fixture_edit, judge, unsigned_int_width
from edgm_second.source_edit import ByteEdit, anchor, digest

BASE = PROJECT / 'evidence/stage9c'
FLAGS = ['-std=c11', '-fsyntax-only', '-w']
VERSIONS = {'gcc': '15.1.0', 'clang': '22.1.0'}


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')


def environment_identity(env):
    paths = [env['runtime']['header'], env['libclang']['binding_path'],
             *env['libclang']['loaded_library_paths'],
             *(compiler['path'] for compiler in env['compilers'].values())]
    return dict(flags=FLAGS, runtime=env['runtime']['path'], platform=env['platform'],
                files={p: digest(Path(p).read_bytes()) for p in paths})


def fixtures(width):
    return [
        ('MR04', 1, 'int f(void){int x=1; int *p=&x; return *p;}\n',
         'int *p=&x', 'int p=x', '*p', ('*',), 'invalid_indirection'),
        ('MR05', 1, 'int f(void){int a[2][2]={{1,2},{3,4}}; return a[0][1];}\n',
         'a[2][2]={{1,2},{3,4}}', 'a[4]={1,2,3,4}', 'a[0][1]', ('a', '[1]'), 'invalid_subscript'),
        ('MR03', 2, 'struct I {int x;}; struct R {struct I i;};\n'
         'int f(void){struct R a={{1}}, b={{2}}; a=b; return a.i.x;}\n',
         'int x', 'const int x', 'a=b', ('=', 'a'), 'not_modifiable_lvalue'),
        ('MR07', 2, 'struct A {int x;}; struct B {int x;}; typedef struct A Param;\n'
         'static int f(Param p){return p.x;} int g(void){struct A a={1}; struct B keep={2}; return f(a)+keep.x;}\n',
         'struct A Param', 'struct B Param', 'f(a)', ('a', 'f'), 'incompatible_struct_argument'),
        ('MR35', 3, f'struct R {{unsigned int field:{width};}};\n',
         f'field:{width}', f'field:{width+1}', f'field:{width+1}', ('field', str(width+1)), 'invalid_bitfield_width'),
        ('MR37', 3, 'struct R {unsigned int m;};\n'
         'int f(void){struct R r={0}; return sizeof(r.m);}\n',
         'unsigned int m', 'unsigned int m:1', 'sizeof(r.m)', ('sizeof', 'm'), 'sizeof_bitfield'),
        ('MR31', 4, 'enum { value=1 };\n_Static_assert(value,"nonzero");\n',
         'enum { value=1 }', 'static int value=1', '_Static_assert(value', ('value', '_Static_assert'),
         'nonconstant_static_assert'),
        ('MR22', 5, 'int f(void){return _Generic((int)0, int:1);}\n',
         '(int)0', '(long)0', '_Generic((long)0, int:1)', ('_Generic', '(long)', 'long'),
         'generic_no_match'),
    ]


def unique_offset(data, text):
    needle = text.encode()
    index = data.find(needle)
    if index < 0 or data.find(needle, index + 1) >= 0:
        raise ValueError(f'Expected unique fixture text {text!r}')
    return index


def locate(ast, predicate, text=None):
    indices = [i for i, n in enumerate(ast.nodes) if predicate(n)
               and (text is None or ast.data[slice(*ast.extent(i))] == text.encode())]
    if len(indices) != 1:
        raise ValueError(f'Ambiguous fixture AST role {text}: {indices}')
    return indices[0]


def builtin(name):
    return dict(levels=[dict(kind=name)])


def derive(mr, q, width):
    ast = q.ast
    expr = ExpressionQueries(q)
    field_resolver = q.fields
    negative_fields = field_resolver
    if mr == 'MR04':
        use = locate(ast, lambda n: n.kind == K.UNARY_OPERATOR, '*p')
        operand = expr.operands(use)['operands'][0]
        good = dict(operand=operand['before'])
        bad = dict(operand=operand['before'] | {'levels': operand['before']['levels'][1:]})
        decl = operand['binding']
    elif mr == 'MR05':
        use = locate(ast, lambda n: n.kind == K.ARRAY_SUBSCRIPT_EXPR, 'a[0][1]')
        operands = q.queries.subscript_operands(use)
        first = q.queries.subscript_operands(ast.peel(expr.operands(use)['operands'][0]['node']))
        original_array = first[0]
        good = dict(operands=operands)
        bad = dict(operands=[array_element(array_element(original_array)), operands[1]])
        decl = expr.operands(ast.peel(expr.operands(use)['operands'][0]['node']))['operands'][0]['binding']
    elif mr == 'MR03':
        use = locate(ast, lambda n: n.kind == K.BINARY_OPERATOR and operator(n, 'Binary') == '=', 'a=b')
        left = ast.peel(ast.children[use][0])
        result = q.expression(left)
        good = bad = {key: result[key] for key in ('type','lvalue','complete')}
        decl = ast.binding(ast.nodes[left].referenced)
        leaf = locate(ast, lambda n: n.kind == K.FIELD_DECL and n.spelling == 'x', 'int x')
        key = record_key(ast.binding(ast.nodes[leaf].semantic_parent))

        def negative_fields(identity):
            fields = field_resolver(identity)
            if fields is None or record_key(identity) != key:
                return fields
            return [dict(f, type=dict(f['type'], levels=[dict(f['type']['levels'][0], const=True)]))
                    if f['identity']['node'] == leaf else f for f in fields]
    elif mr == 'MR07':
        use = locate(ast, lambda n: n.kind == K.CALL_EXPR, 'f(a)')
        _, target = ast.call_target(use, ast.children[use][0])
        decl = ast.binding(target)
        edge, = [e for e in q.queries.graph['edges'] if e['kind'] == 'ARGUMENT_TO_PARAMETER'
                 and e['call'] == use and e['position'] == 0]
        other = locate(ast, lambda n: n.kind == K.STRUCT_DECL and n.spelling == 'B')
        good = dict(formal=edge['adjusted'], actual=edge['before'], direct_prototype=True)
        bad = dict(good, formal=ast.fact(ast.nodes[other].type))
    elif mr == 'MR35':
        use = locate(ast, lambda n: n.kind == K.FIELD_DECL and n.spelling == 'field')
        decl = ast.binding(ast.nodes[use])
        if ast.nodes[use].get_bitfield_width() != width:
            raise ValueError('AST width inconsistent with the verified fixture width')
        good = dict(expression=dict(form='literal', value=width), named=True,
                    type_kind=ast.nodes[use].type.get_canonical().kind.name, max_width=width)
        bad = dict(good, expression=dict(form='literal', value=width+1))
    elif mr == 'MR37':
        use = locate(ast, lambda n: n.kind == K.CXX_UNARY_EXPR, 'sizeof(r.m)')
        operand = expr.operands(use)['operands'][0]
        decl = operand['binding']
        field = ast.nodes[decl['node']]
        good = dict(type=operand['before'], bitfield=field.is_bitfield(), complete=field.type.get_size() >= 0)
        bad = dict(good, bitfield=True)
    elif mr == 'MR31':
        use = locate(ast, lambda n: n.kind == K.STATIC_ASSERT)
        enum = locate(ast, lambda n: n.kind == K.ENUM_CONSTANT_DECL)
        decl = ast.binding(ast.nodes[enum])
        good = dict(expression=dict(form='enumerator', value=ast.nodes[enum].enum_value))
        bad = dict(expression=dict(form='object_read', direct_value_operand=True))
    elif mr == 'MR22':
        use = locate(ast, lambda n: n.kind == K.GENERIC_SELECTION_EXPR)
        control = locate(ast, lambda n: n.kind == K.CSTYLE_CAST_EXPR, '(int)0')
        decl = None
        typ = ast.fact(ast.nodes[control].type)
        good = dict(control=typ, associations=[dict(type=builtin('INT'), complete_non_vm=True)],
                    context_proven=True)
        bad = dict(good, control=builtin('LONG'))
    else:
        raise ValueError(mr)
    site = ast.location(use)
    root = dict(seed_kind='STANDALONE_FIXTURE', original_site=site)
    source = dict(path=str(ast.path), sha256=ast.source_sha256)
    def witness(facts, fields):
        return judge(mr, facts, record_fields=fields, source=source, uses=[site],
                     declaration=decl, root=root)
    return witness(good, field_resolver), witness(bad, negative_fields)


def freeze(env, identity, profile):
    plan = []
    # Cross-check the profile against a libclang-parsed unsigned-int object.
    width_path = BASE / 'target_model.c'
    with width_path.open('x') as stream:
        stream.write('unsigned int stage9c_width_witness;\n')
    target = AggregateQueries(width_path, env['runtime']['path'])
    var = locate(target.ast, lambda n: n.kind == K.VAR_DECL)
    clang_size = target.ast.nodes[var].type.get_size()
    decision, width = unsigned_int_width(profile, identity, environment_identity(env), clang_size=clang_size)
    save(BASE / 'target_profile.json', dict(identity=identity, profile=profile, clang_size=clang_size,
                                            decision=decision._asdict(), width=width))
    # A target-bound width pair is optional. Other groups remain independent.
    for mr, group, text, before, after, expression, tokens, category in fixtures(width or 1):
        if mr == 'MR35' and width is None:
            continue
        directory = BASE / mr
        directory.mkdir()
        control = directory / 'control.c'
        variant = directory / 'constraint.c'
        data = text.encode()
        with control.open('xb') as output:
            output.write(data)
        q = AggregateQueries(control, env['runtime']['path'])
        if q.queries.graph['status'] != 'OK':
            raise ValueError(f'Legal fixture AST failed for {mr}: {q.ast.diagnostics}')
        positive, negative = derive(mr, q, width)
        if (positive['status'], negative['status']) != ('ALLOWED', 'DISALLOWED'):
            raise ValueError(f'Independent fixture expectations not proved: {mr}')
        offset = unique_offset(data, before)
        edit = ByteEdit(offset, offset + len(before), before.encode(), after.encode())
        covering = [q.ast.location(i) for i, n in enumerate(q.ast.nodes) if n.kind != K.TRANSLATION_UNIT
                    and q.ast.extent(i)[0] <= edit.start and edit.end <= q.ast.extent(i)[1]]
        site = min(covering, key=lambda item: item['range'][1] - item['range'][0])
        altered = checked_fixture_edit(control, q.ast.source_sha256, edit, site)
        with variant.open('xb') as output:
            output.write(altered)
        where = unique_offset(altered, expression)
        end = where + len(expression)
        anchors = []
        for token in tokens:
            loc = where + unique_offset(expression.encode(), token)
            point = anchor(variant, altered, loc, where, end, mr)
            anchors.append(dict(point, role='PREDECLARED_TOKEN:' + token))
        view = dict(category=category, targets=[dict(target_id=mr + ':0', category=category,
                    anchors=anchors, expression=dict(start_offset=where, end_offset=end))])
        plan.append(dict(mr=mr, group=group, origin='INDEPENDENT_STANDALONE_FIXTURE',
                         selection='One local constraint and a byte-related legal control',
                         control=dict(path=str(control), sha256=digest(data), prediction=positive),
                         variant=dict(path=str(variant), sha256=digest(altered), prediction=negative),
                         edit=dict(start=edit.start, end=edit.end, original=before, replacement=after,
                                   site=site, original_suffix_start=edit.end,
                                   variant_suffix_start=edit.start + len(edit.after)),
                         expected_diagnostics=view))
    save(BASE / 'frozen_plan.json', dict(cases=plan, environment=identity,
                                        standard_diagnostic='At least one diagnostic per violated TU'))
    return digest((BASE / 'frozen_plan.json').read_bytes())


def execute(env, identity, expected_plan_sha256):
    frozen_path = BASE / 'frozen_plan.json'
    frozen = frozen_path.read_bytes()
    if digest(frozen) != expected_plan_sha256:
        raise ValueError('FROZEN_PLAN_CHANGED_BEFORE_EXECUTION')
    plan = json.loads(frozen)
    if plan['environment'] != identity or environment_identity(env) != identity:
        raise ValueError('ENVIRONMENT_IDENTITY_CHANGED')
    verified = {}
    for case in plan['cases']:
        for label in ('control', 'variant'):
            file = case[label]
            data = Path(file['path']).read_bytes()
            if digest(data) != file['sha256']:
                raise ValueError('FROZEN_SOURCE_CHANGED')
            verified[file['path']] = data
    save(BASE / 'pre_execution.json', dict(plan_sha256=digest(frozen),
         verified_sources={p: digest(data) for p, data in verified.items()}, roles=['control', 'variant']))
    results = []
    for case in plan['cases']:
        for label in ('control', 'variant'):
            file = case[label]
            path = file['path']
            for compiler, version in VERSIONS.items():
                if digest(Path(path).read_bytes()) != file['sha256']:
                    raise ValueError('SOURCE_CHANGED_AT_EXECUTION')
                process = run_process([env['compilers'][compiler]['path'], *FLAGS, path], 20)
                observation = diagnostic_parser.parse(process, compiler, version, f'{case["mr"]}:{label}',
                    sources={path: verified[path]}, rule_set='stage7a-c11-v1')
                expected = case['expected_diagnostics'] if label == 'variant' else dict(category=None, targets=[])
                comparison = diagnostic_comparison.compare(expected, observation)
                results.append(dict(mr=case['mr'], role=label, compiler=compiler, process=process,
                                    observed=observation, strict=comparison))
    if frozen_path.read_bytes() != frozen:
        raise ValueError('FROZEN_EXPECTATION_CHANGED')
    save(BASE / 'observations.json', results)
    save(BASE / 'summary.json', dict(cases=len(plan['cases']), runs=len(results), native_cases=0,
         results=dict(Counter(f'{r["role"]}:{r["strict"]["status"]}' for r in results)),
         exit_codes=dict(Counter(f'{r["role"]}:{r["process"]["returncode"]}' for r in results)),
         verified_environment=identity, frozen_plan_sha256=digest(frozen)))


def main():
    env = inspect_environment(load_config())
    if not env['ready'] or '18.1.3' not in env['libclang']['version']:
        raise ValueError('PINNED_ENVIRONMENT_UNAVAILABLE')
    BASE.mkdir(exist_ok=False)
    identity = environment_identity(env)
    profile = collect_integer_profile(env)
    plan_hash = freeze(env, identity, profile)
    execute(env, identity, plan_hash)


if __name__ == '__main__':
    main()
