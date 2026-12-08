"""Opt-in, exact-template factual review. The historical comparator is unchanged."""
import re
from .source_edit import digest


TEMPLATES = [
    (r"invalid type argument of unary '\*' \(have '([^']+)'\)|indirection requires pointer operand \('([^']+)' invalid\)",
     ('operand_type',)),
    (r"incompatible type for argument (\d+) of '([^']+)'", ('parameter_index', 'callee_name')),
    (r"passing '([^']+)' to parameter of incompatible type '[^']+' \(aka '([^']+)'\)",
     ('actual_type', 'formal_type')),
    (r"assignment of read-only variable '([^']+)'", ('object_name',)),
    (r"cannot assign to variable '([^']+)' with (?:nested )?const-qualified data member '([^']+)'",
     ('object_name', 'const_member_name')),
    (r"width of '([^']+)' exceeds its type", ('field_name',)),
    (r"width of bit-field '([^']+)' \((\d+) bits\) exceeds the width of its type \((\d+) bits\)",
     ('field_name', 'bitfield_width', 'base_width')),
    (r"'sizeof' applied to a bit-field|invalid application of 'sizeof' to bit-field", ()),
    (r"'_Generic' selector of type '([^']+)' is not compatible with any association|"
     r"controlling expression type '([^']+)' not compatible with any generic association type",
     ('control_type',)),
]
RULE_CLAIMS = {5: ('width_exceeds_base', True), 6: ('width_exceeds_base', True),
               7: ('sizeof_designates_bitfield', True)}
NUMERIC = {'parameter_index', 'bitfield_width', 'base_width'}


def review_content(message, evidence, source):
    """Evaluate only an attributed claim against separately supplied proven facts.

    Each fact supplies a JSON scalar or an exhaustive approved spelling list.
    The producer is responsible for scope and uniqueness of name attribution.
    UNKNOWN is also used for unrecognized wording, except that a recognized
    template's omitted fields are NOT_EXPRESSED.
    """
    facts = evidence.get('facts', {})
    status = {}
    if digest(source) != evidence.get('source_sha256'):
        return dict(schema='diagnostic-content-v1', status='UNKNOWN', reason='SOURCE_HASH_MISMATCH',
                    claims={}, positive_production_eligible=False)
    for i, (pattern, fields) in enumerate(TEMPLATES):
        match = re.fullmatch(pattern, message.strip())
        if match:
            groups = [value for value in match.groups() if value is not None]
            claims = {key: int(val) if key in NUMERIC else val for key, val in zip(fields, groups)}
            if i in RULE_CLAIMS:
                key, value = RULE_CLAIMS[i]
                claims[key] = value
            break
    else:
        return dict(schema='diagnostic-content-v1', status='UNKNOWN', reason='UNRECOGNIZED_WORDING',
                    claims={}, positive_production_eligible=False)
    for key in facts.keys() | claims.keys():
        supplied = facts.get(key, {})
        if key not in claims:
            verdict = 'NOT_EXPRESSED'
        elif supplied.get('proven') is not True or not supplied.get('reference'):
            verdict = 'UNKNOWN'
        else:
            expected = supplied.get('expected')
            accepted = expected if isinstance(expected, list) else [expected]
            verdict = ('CORRECT' if claims[key] in accepted else 'INCORRECT'
                       if supplied.get('exhaustive', True) else 'UNKNOWN')
        status[key] = dict(status=verdict, stated=claims.get(key), evidence=supplied)
    statuses = {x['status'] for x in status.values()}
    overall = next((s for s in ('INCORRECT','UNKNOWN','CORRECT') if s in statuses), 'NOT_EXPRESSED')
    return dict(schema='diagnostic-content-v1', status=overall, reason='RESTRICTED_MESSAGE_TEMPLATE',
                claims=status, positive_production_eligible=False)
