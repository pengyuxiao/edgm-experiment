"""C11 deductions over the public AST type-fact dictionaries."""
from typing import NamedTuple

ARRAY_KINDS = {'CONSTANTARRAY', 'INCOMPLETEARRAY', 'VARIABLEARRAY', 'DEPENDENTSIZEDARRAY'}
QUALIFIERS = ('const', 'volatile', 'restrict')
INTEGER_KINDS = {'BOOL', 'CHAR_U', 'CHAR_S', 'UCHAR', 'SCHAR', 'USHORT', 'SHORT',
                 'UINT', 'INT', 'ULONG', 'LONG', 'ULONGLONG', 'LONGLONG', 'ENUM'}
ARITHMETIC_KINDS = INTEGER_KINDS | {'FLOAT', 'DOUBLE', 'LONGDOUBLE'}
FUNCTION_KINDS = {'FUNCTIONPROTO', 'FUNCTIONNOPROTO'}
TAG_KINDS = {'RECORD', 'ENUM'}
UNKNOWN_KINDS = {'INVALID', 'UNEXPOSED', 'DEPENDENT'}
DECAY_EXCEPTIONS = {'sizeof', 'alignof', 'address', 'string_initializer'}


class Decision(NamedTuple):
    status: str
    reason: str


def kind(fact):
    return fact['levels'][0]['kind'] if fact and fact.get('levels') else 'INVALID'


def qualifiers(level):
    return frozenset(q for q in QUALIFIERS if level.get(q, False))


def _derived(levels, origin=None):
    # A deduced type has no independent source spelling. Its canonical shape
    # is in the same levels field as an observed type.
    rank = 0
    for level in levels:
        if level['kind'] not in ARRAY_KINDS:
            break
        rank += 1
    return dict(written=None, canonical=None, levels=levels, rank=rank,
                array_related=any(level['kind'] in ARRAY_KINDS for level in levels), translation_unit=origin)


def array_element(fact):
    return _derived(fact['levels'][1:], fact.get('translation_unit')) if kind(fact) in ARRAY_KINDS else None


def pointee(fact):
    return _derived(fact['levels'][1:], fact.get('translation_unit')) if kind(fact) == 'POINTER' else None


def array_bounds(fact):
    bounds = []
    for level in fact.get('levels', ()):
        if level['kind'] not in ARRAY_KINDS:
            break
        bounds.append(dict(kind=level['kind'], value=level.get('bound')))
    return bounds


def base_type(fact):
    return fact['levels'][-1] if fact and fact.get('levels') else None


def _pointer(element, qualified=()):
    level = dict(kind='POINTER', next='POINTER_POINTEE_TYPE',
                 **{q: q in qualified for q in QUALIFIERS})
    return _derived([level, *element['levels']], element.get('translation_unit'))


def array_conversion(fact, context='value', *, register=False):
    """§6.3.2.1p3. Context describes the immediate operand."""
    if context != 'value' and context not in DECAY_EXCEPTIONS:
        raise ValueError(f'Unsupported array conversion context: {context}')
    if kind(fact) in UNKNOWN_KINDS:
        return dict(status='UNKNOWN', before=fact, after=None, reason='UNKNOWN_OPERAND_TYPE')
    element = array_element(fact)
    if element is None or context in DECAY_EXCEPTIONS:
        return dict(status='UNCHANGED', before=fact, after=fact, reason=context)
    return dict(status='UNDEFINED' if register else 'CONVERTED', before=fact, after=_pointer(element),
                reason='REGISTER_ARRAY' if register else 'ARRAY_TO_FIRST_ELEMENT_POINTER')


def _complete_object(fact):
    tag = kind(fact)
    if tag in FUNCTION_KINDS or tag in {'VOID', 'INCOMPLETEARRAY'}:
        return False
    if tag in {'CONSTANTARRAY', 'VARIABLEARRAY'}:
        # A VLA is complete even when its evaluated bound is unavailable.
        return _complete_object(array_element(fact))
    if tag in TAG_KINDS:
        return fact['levels'][0].get('complete')
    if tag == 'POINTER' or tag in ARITHMETIC_KINDS:
        return True
    return None


def subscript_type(left, right):
    """§6.5.2.1. Consume one derived level; the result remains an lvalue."""
    after = [array_conversion(t)['after'] for t in (left, right)]
    for base, index in ((0, 1), (1, 0)):
        if kind(after[base]) == 'POINTER' and kind(after[index]) in INTEGER_KINDS:
            result = pointee(after[base])
            complete = _complete_object(result)
            if complete is True:
                return dict(status='VALID', reason='POINTER_AND_INTEGER', base_operand=base,
                            operands=after, result=result, lvalue=True,
                            result_is_array=kind(result) in ARRAY_KINDS)
            return dict(status='UNKNOWN' if complete is None else 'INVALID',
                        reason='COMPLETENESS_UNPROVED' if complete is None else 'POINTEE_NOT_COMPLETE_OBJECT',
                        operands=after, result=None)
    known = ARITHMETIC_KINDS | {'POINTER', 'RECORD', 'VOID'} | FUNCTION_KINDS
    return dict(status='INVALID' if all(kind(t) in known for t in after) else 'UNKNOWN',
                reason='POINTER_AND_INTEGER_REQUIRED', operands=after, result=None)


def parameter_types(written, *, bracket_qualifiers=(), static_minimum=False):
    """§6.7.6.3p7,p8,p15. Separate the parameter object from its signature."""
    if kind(written) in UNKNOWN_KINDS:
        return dict(status='UNKNOWN', reason='UNKNOWN_PARAMETER_TYPE', written=written,
                    adjusted=None, signature=None, access_requirement=None)
    if kind(written) in ARRAY_KINDS:
        if bracket_qualifiers is None:
            adjusted = None
        else:
            if not set(bracket_qualifiers) <= set(QUALIFIERS):
                raise ValueError('Unsupported bracket qualifier')
            adjusted = _pointer(array_element(written), bracket_qualifiers)
        signature = _pointer(array_element(written))
        access = None if static_minimum is False else dict(
            status='UNKNOWN' if static_minimum is None else 'REQUIRED',
            minimum=written['levels'][0].get('bound'))
        return dict(status='UNKNOWN' if adjusted is None else 'KNOWN',
                    reason='UNKNOWN_BRACKET_MODIFIERS' if adjusted is None else 'ARRAY_PARAMETER_ADJUSTMENT',
                    written=written, adjusted=adjusted, signature=signature, access_requirement=access)
    adjusted = _pointer(written) if kind(written) in FUNCTION_KINDS else written
    levels = [dict(adjusted['levels'][0], **dict.fromkeys(QUALIFIERS, False)), *adjusted['levels'][1:]]
    return dict(status='KNOWN', reason='PARAMETER_SIGNATURE', written=written, adjusted=adjusted,
                signature=_derived(levels, adjusted.get('translation_unit')), access_requirement=None)


def _compare(left, right, structural, same_translation_unit):
    origins = [t.get('translation_unit') for t in (left, right) if t and t.get('translation_unit')]
    if not same_translation_unit or len(origins) == 2 and origins[0] != origins[1]:
        return Decision('UNKNOWN', 'CROSS_TRANSLATION_UNIT')
    a, b = kind(left), kind(right)
    if a in UNKNOWN_KINDS or b in UNKNOWN_KINDS:
        return Decision('UNKNOWN', 'UNKNOWN_TYPE')
    x, y = left['levels'][0], right['levels'][0]
    yes, no = ('EQUAL', 'DIFFERENT') if structural else ('COMPATIBLE', 'INCOMPATIBLE')
    if qualifiers(x) != qualifiers(y):
        return Decision(no, 'QUALIFIER_MISMATCH')
    if a in ARRAY_KINDS and b in ARRAY_KINDS:
        if a in {'VARIABLEARRAY', 'DEPENDENTSIZEDARRAY'} or b in {'VARIABLEARRAY', 'DEPENDENTSIZEDARRAY'}:
            return Decision('UNKNOWN', 'VARIABLE_OR_DEPENDENT_BOUND')
        if structural and a != b:
            return Decision(no, 'ARRAY_KIND_MISMATCH')
        if a == b == 'CONSTANTARRAY':
            if x.get('bound') is None or y.get('bound') is None:
                return Decision('UNKNOWN', 'UNKNOWN_CONSTANT_BOUND')
            if x['bound'] != y['bound']:
                return Decision(no, 'CONSTANT_BOUND_MISMATCH')
        return _compare(array_element(left), array_element(right), structural, True)
    if a == b == 'POINTER':
        return _compare(pointee(left), pointee(right), structural, True)
    if a in FUNCTION_KINDS or b in FUNCTION_KINDS:
        return Decision('UNKNOWN', 'FUNCTION_REQUIRES_PROTOTYPE_FACTS')
    known = ARITHMETIC_KINDS | TAG_KINDS | ARRAY_KINDS | {'POINTER', 'VOID'}
    if a not in known or b not in known:
        return Decision('UNKNOWN', 'UNSUPPORTED_TYPE_KIND')
    # CHAR_S and CHAR_U are libclang's target-dependent spelling of plain char.
    if a in {'CHAR_U', 'CHAR_S'} and b in {'CHAR_U', 'CHAR_S'}:
        return Decision(yes, 'PLAIN_CHAR')
    if a != b:
        if not structural and (a == 'ENUM' and b in INTEGER_KINDS or b == 'ENUM' and a in INTEGER_KINDS):
            return Decision('UNKNOWN', 'ENUM_COMPATIBLE_INTEGER_NOT_PROVIDED')
        return Decision(no, 'TYPE_KIND_MISMATCH')
    if a in TAG_KINDS:
        left_id, right_id = x.get('declaration_identity'), y.get('declaration_identity')
        if not left_id or not right_id:
            return Decision('UNKNOWN', 'TAG_IDENTITY_MISSING')
        return Decision(yes if left_id == right_id else no, 'TAG_DECLARATION_IDENTITY')
    return Decision(yes, 'SAME_BASIC_TYPE')


def structural_equality(left, right, *, same_translation_unit=True):
    """Compare represented canonical shape, ignoring source spelling."""
    return _compare(left, right, True, same_translation_unit)


def compatibility(left, right, *, same_translation_unit=True):
    """§6.2.7, §6.7.6.1p2 and §6.7.6.2p6, in one TU or abstract context."""
    return _compare(left, right, False, same_translation_unit)


def function_compatibility(left_return, right_return, left_params, right_params, *,
                           left_variadic=False, right_variadic=False, same_translation_unit=True):
    """§6.7.6.3p15. None parameter list denotes no proven prototype."""
    if not same_translation_unit:
        return Decision('UNKNOWN', 'CROSS_TRANSLATION_UNIT')
    if left_params is None or right_params is None:
        return Decision('UNKNOWN', 'NO_PROVEN_PROTOTYPE')
    if len(left_params) != len(right_params) or left_variadic != right_variadic:
        return Decision('INCOMPATIBLE', 'PROTOTYPE_ARITY_OR_VARIADIC_MISMATCH')
    decisions = [compatibility(left_return, right_return)]
    for left, right in zip(left_params, right_params):
        decisions.append(compatibility(parameter_types(left)['signature'],
                                       parameter_types(right)['signature']))
    for status in ('INCOMPATIBLE', 'UNKNOWN'):
        for result in decisions:
            if result.status == status:
                return result
    return Decision('COMPATIBLE', 'COMPATIBLE_PROTOTYPES')


def assignment_conversion(destination, source, *, null_pointer_constant=False):
    """§6.5.16.1p1 type conversion subset. Does not decide lvalue modifiability or UB."""
    source = array_conversion(source)['after']
    dest, src = kind(destination), kind(source)
    if dest in UNKNOWN_KINDS or src in UNKNOWN_KINDS:
        return Decision('UNKNOWN', 'UNKNOWN_TYPE')
    if dest in ARITHMETIC_KINDS and src in ARITHMETIC_KINDS:
        return Decision('ALLOWED', 'ARITHMETIC_CONVERSION')
    if dest == 'BOOL' and src == 'POINTER':
        return Decision('ALLOWED', 'POINTER_TO_BOOL')
    if dest == 'POINTER' and src in INTEGER_KINDS:
        return (Decision('ALLOWED', 'NULL_POINTER_CONSTANT') if null_pointer_constant else
                Decision('UNKNOWN', 'INTEGER_VALUE_NEEDED_FOR_NULL_POINTER_CONSTANT'))
    if dest == src == 'POINTER':
        left, right = pointee(destination), pointee(source)
        if not qualifiers(left['levels'][0]) >= qualifiers(right['levels'][0]):
            return Decision('DISALLOWED', 'DROPPED_POINTEE_QUALIFIER')
        lk, rk = kind(left), kind(right)
        if 'VOID' in (lk, rk) and lk != rk:
            other = rk if lk == 'VOID' else lk
            if other in ARITHMETIC_KINDS | ARRAY_KINDS | {'RECORD', 'POINTER'}:
                return Decision('ALLOWED', 'VOID_AND_OBJECT_POINTER')
            if other in FUNCTION_KINDS:
                return Decision('DISALLOWED', 'VOID_AND_FUNCTION_POINTER')
        def unqualified(fact):
            return _derived([dict(fact['levels'][0], **dict.fromkeys(QUALIFIERS, False)), *fact['levels'][1:]], fact.get('translation_unit'))
        result = compatibility(unqualified(left), unqualified(right))
        return Decision({'COMPATIBLE':'ALLOWED','INCOMPATIBLE':'DISALLOWED','UNKNOWN':'UNKNOWN'}[result.status],
                        result.reason)
    return Decision('UNKNOWN', 'ASSIGNMENT_RULE_OUTSIDE_SUBSET')
