"""Independent C11 judgments over explicit local facts, with no compiler runner."""
from .aggregate_analysis import modifiability
from .bitfield_queries import address_constraint, sizeof_constraint, width_constraint
from .c11_type_queries import (
    ARITHMETIC_KINDS, FUNCTION_KINDS, UNKNOWN_KINDS, Decision, array_conversion,
    compatibility, kind, subscript_type,
)
from .function_call_analysis import fixed_argument_conversion
from .source_edit import ByteEdit, digest

RULES = {
    'MR04': '6.5.3.2p2', 'MR05': '6.5.2.1p1', 'MR03': '6.3.2.1p1;6.5.16p2',
    'MR07': '6.5.2.2p2;6.5.16.1p1', 'MR01': '6.5.3.2p1',
    'MR35': '6.7.2.1p4–5', 'MR36': '6.6p6;6.7.2.1p4', 'MR37': '6.5.3.4p1',
    'MR31': '6.6p6;6.7.10p2', 'MR22': '6.5.1.1p2',
}


def integer_expression(atom):
    """Limited ICE facts. An ordinary object read is excluded even if its value is known."""
    if atom.get('form') in {'literal', 'enumerator'} and type(atom.get('value')) is int:
        return dict(status='KNOWN', value=atom['value'], reason='INTEGER_CONSTANT_OPERAND')
    if atom.get('form') == 'object_read' and atom.get('direct_value_operand') is True:
        return dict(status='NOT_ICE', value=None, reason='ORDINARY_OBJECT_VALUE_OPERAND')
    return dict(status='UNKNOWN', value=None, reason='ICE_FORM_UNPROVED')


def generic_selection(control, associations, *, context_proven):
    """Match preconverted scalar control and complete non-VM associations."""
    if not context_proven or kind(control) not in ARITHMETIC_KINDS | {'POINTER'}:
        return Decision('UNKNOWN', 'GENERIC_CONTROL_CONTEXT_UNPROVED')
    defaults, matches, types = [], [], []
    for i, association in enumerate(associations):
        typ = association.get('type')
        if association.get('default') is True:
            defaults.append(i)
            continue
        if association.get('complete_non_vm') is not True or kind(typ) not in ARITHMETIC_KINDS | {'POINTER'}:
            return Decision('UNKNOWN', 'GENERIC_ASSOCIATION_CONTEXT_UNPROVED')
        for other in types:
            relation = compatibility(typ, other)
            if relation.status != 'INCOMPATIBLE':
                return Decision('UNKNOWN', 'GENERIC_ASSOCIATION_DISTINCTNESS_UNPROVED')
        types.append(typ)
        result = compatibility(control, typ)
        if result.status == 'UNKNOWN':
            return result
        if result.status == 'COMPATIBLE':
            matches.append(i)
    if len(defaults) > 1 or len(matches) > 1:
        return Decision('UNKNOWN', 'SEPARATE_GENERIC_CONSTRAINT')
    if not matches and not defaults:
        return Decision('DISALLOWED', 'NO_COMPATIBLE_ASSOCIATION_OR_DEFAULT')
    return Decision('ALLOWED', 'MATCHED_ASSOCIATION' if matches else 'DEFAULT_ASSOCIATION')


def _judge(mr, facts, record_fields):
    if mr == 'MR04':
        operand = array_conversion(facts.get('operand'))['after']
        tag = kind(operand)
        if tag == 'POINTER':
            return Decision('ALLOWED', 'POINTER_OPERAND')
        if tag in ARITHMETIC_KINDS | {'RECORD', 'VOID'}:
            return Decision('DISALLOWED', 'POINTER_OPERAND_REQUIRED')
        return Decision('UNKNOWN', 'INDIRECTION_OPERAND_UNPROVED')
    if mr == 'MR05':
        operands = facts.get('operands')
        if operands is None or len(operands) != 2:
            return Decision('UNKNOWN', 'SUBSCRIPT_OPERANDS_UNPROVED')
        result = subscript_type(*operands)
        return Decision({'VALID': 'ALLOWED', 'INVALID': 'DISALLOWED', 'UNKNOWN': 'UNKNOWN'}[
                        result['status']], result['reason'])
    if mr == 'MR03':
        result = modifiability(facts.get('type'), lvalue=facts.get('lvalue'),
                               complete=facts.get('complete'), record_fields=record_fields)
        return Decision({'MODIFIABLE': 'ALLOWED', 'NOT_MODIFIABLE': 'DISALLOWED',
                         'UNKNOWN': 'UNKNOWN'}[result['status']], result['reason'])
    if mr == 'MR07':
        if facts.get('direct_prototype') is not True:
            return Decision('UNKNOWN', 'DIRECT_PROTOTYPE_UNPROVED')
        return fixed_argument_conversion(facts.get('formal'), facts.get('actual'))
    if mr == 'MR01':
        return address_constraint(bitfield=facts.get('bitfield'), category=facts.get('category'),
                                  register=facts.get('register'), special_operand=facts.get('special_operand', False))
    if mr in {'MR35','MR36','MR31'}:
        ice = integer_expression(facts.get('expression', {}))
        if ice['status'] == 'NOT_ICE' and mr in {'MR36', 'MR31'}:
            return Decision('DISALLOWED', ice['reason'])
        if mr == 'MR31':
            if ice['status'] != 'KNOWN':
                return Decision('UNKNOWN', ice['reason'])
            if ice['value'] == 0:
                return Decision('DISALLOWED', 'STATIC_ASSERT_VALUE_ZERO')
            return Decision('ALLOWED', 'NONZERO_ICE')
        if type(facts.get('named')) is not bool or not facts.get('type_kind'):
            return Decision('UNKNOWN', 'BITFIELD_DECLARATION_FACTS_MISSING')
        return width_constraint(ice, named=facts['named'], type_kind=facts['type_kind'],
                                max_width=facts.get('max_width'))
    if mr == 'MR37':
        return sizeof_constraint(facts.get('type'), bitfield=facts.get('bitfield'),
                                 complete=facts.get('complete'))
    if mr == 'MR22':
        if facts.get('associations') is None:
            return Decision('UNKNOWN', 'GENERIC_ASSOCIATIONS_UNPROVED')
        return generic_selection(facts.get('control'), facts['associations'],
                                 context_proven=facts.get('context_proven'))
    return Decision('UNKNOWN', 'NO_STAGE9C_RULE_ADAPTER')


def judge(mr, facts, *, record_fields=None, source=None, uses=(), declaration=None, root=None):
    """Only serialize local conclusions, explicitly separate from edit and execution."""
    snapshots = {}

    def resolve(identity):
        fields = record_fields(identity) if record_fields else None
        key = tuple(identity.get(k) for k in ('kind', 'file', 'offset', 'usr'))
        snapshots[key] = dict(identity=identity, fields=fields)
        return fields

    verdict = _judge(mr, facts, resolve)
    return dict(schema='stage9c-local-rule-v1', mr=mr, clause=RULES.get(mr), facts=facts,
                status=verdict.status, reason=verdict.reason, declaration=declaration, root=root,
                uses=list(uses), source=source, record_dependencies=list(snapshots.values()),
                scope='LOCAL_C11_RULE', edit_eligible=False, runtime_impact='NOT_PROVED')


def checked_fixture_edit(path, expected_sha256, edit: ByteEdit, site):
    """Validate a fixed literal edit inside a source-bound eligible fixture site."""
    data = path.read_bytes()
    if digest(data) != expected_sha256:
        raise ValueError('SOURCE_SHA256_MISMATCH')
    if not site or site.get('macro') is not False or not site.get('range'):
        raise ValueError('EDIT_SITE_UNPROVED')
    start, end = site['range']
    if not 0 <= start <= edit.start < edit.end <= end <= len(data):
        raise ValueError('EDIT_RANGE_OUTSIDE_SITE')
    return edit.apply(data)


def unsigned_int_width(profile, bound_identity, current_identity, *, clang_size):
    """Use the verified default-target integer model only under exact identity."""
    if not bound_identity or bound_identity != current_identity:
        return Decision('UNKNOWN', 'TARGET_IDENTITY_MISMATCH'), None
    facts = profile.get('facts', {})
    if profile.get('status') != 'VERIFIED':
        return Decision('UNKNOWN', 'INTEGER_MODEL_UNVERIFIED'), None
    width = facts.get('int_width')
    if (not isinstance(width, int) or not 2 <= width <= 1024
            or facts.get('sizeof_int') != clang_size or not isinstance(facts.get('char_bit'), int)
            or width != clang_size * facts['char_bit']
            or facts.get('int_max') != (1 << (width - 1)) - 1):
        return Decision('UNKNOWN', 'INTEGER_MODEL_OUTSIDE_SUBSET'), None
    return Decision('KNOWN', 'VERIFIED_LOCAL_UNSIGNED_INT_OBJECT_WIDTH'), width


def sizeof_type_name(typ, *, complete=None):
    """Independent type-name operand rule for callers with proven type facts."""
    if kind(typ) in UNKNOWN_KINDS:
        return Decision('UNKNOWN', 'TYPE_NAME_UNPROVED')
    return sizeof_constraint(typ, bitfield=False, complete=complete)


def scalar_type_name_operand(expressions, node_id):
    """Recognize only an exact unqualified builtin type name under a type trait."""
    op = expressions.special_operator(node_id)
    if op not in {'sizeof', '_Alignof'}:
        return dict(status='UNKNOWN', reason='TYPE_TRAIT_OPCODE_UNPROVED')
    ast = expressions.ast
    if ast.children[node_id]:
        return dict(status='UNKNOWN', reason='TYPE_NAME_OR_EXPRESSION_ROLE_UNPROVED')
    vocabulary = {'int': 'INT', 'long': 'LONG', 'short': 'SHORT', 'unsigned': 'UINT',
                  'float': 'FLOAT', 'double': 'DOUBLE', '_Bool': 'BOOL', 'void': 'VOID'}
    tokens = list(ast.nodes[node_id].get_tokens())
    words = [t.spelling for t in tokens]
    if len(words) != 4 or words[1] != '(' or words[-1] != ')' or words[2] not in vocabulary:
        return dict(status='UNKNOWN', reason='TYPE_NAME_OUTSIDE_SCALAR_SUBSET')
    tag = vocabulary[words[2]]
    fact = dict(written=words[2], levels=[dict(kind=tag)])
    decision = sizeof_type_name(fact, complete=tag != 'VOID')
    return dict(status=decision.status, reason=decision.reason, operator=op, type=fact,
                site=ast.location(node_id), rule='6.5.3.4p1',
                result_value=None)


def declaration_scope(queries, node_id):
    """Return graph-scoped declaration identity and its observed scope/linkage."""
    item = queries.declaration(node_id)
    if item is None:
        return dict(status='UNKNOWN', reason='MAIN_FILE_DECLARATION_UNAVAILABLE')
    identity = item['identity']
    if identity['canonical_node'] is None:
        return dict(status='UNKNOWN', reason='CANONICAL_DECLARATION_OUTSIDE_GRAPH',
                    identity=identity, linkage=item['linkage'])
    return dict(status='KNOWN', identity=identity, linkage=item['linkage'],
                lexical_parent=item['lexical_parent'], semantic_parent=item['semantic_parent'],
                declaration=queries.canonical_declaration(node_id))
