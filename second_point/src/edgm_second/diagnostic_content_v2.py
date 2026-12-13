"""Scope-bound review of explicitly stated diagnostic facts."""
import re
from pathlib import Path

from .diagnostic_content import review_content
from .source_edit import digest


EXACT_RULES = {
    'subscripted value is neither array nor pointer nor vector': 'subscript_base_not_pointer_or_array',
    'subscripted value is not an array, pointer, or vector': 'subscript_base_not_pointer_or_array',
    'expression in static assertion is not constant': 'assertion_not_ice',
    'static assertion expression is not an integral constant expression': 'assertion_not_ice',
    'jump into scope of identifier with variably modified type': 'goto_enters_vm_scope',
}
QUALIFIERS = {'const', 'volatile', 'restrict'}


def canonical_type(text, aliases, *, unordered_specifiers=False):
    """Small scalar/pointer/one-dimensional constant-array spelling subset."""
    text = aliases.get(text, text)
    match = re.fullmatch(r'([\w\s]+?)\s*((?:\*\s*(?:\w+\s*)*)*|\[\d+\])', text.strip())
    if match is None:
        return None
    words = match[1].split()
    if any(w in QUALIFIERS - {'const','volatile'} for w in words):
        return None
    base = tuple(w for w in words if w not in QUALIFIERS)
    builtin = {('int',):'int', ('signed',):'int', ('signed','int'):'int',
               ('long',):'long', ('long','int'):'long',
               ('signed','long'):'long', ('signed','long','int'):'long'}
    if unordered_specifiers:
        builtin = {tuple(sorted(k)): v for k, v in builtin.items()}
        base = tuple(sorted(base))
    if base not in builtin:
        return None
    levels = [('base', builtin[base], sorted(QUALIFIERS.intersection(words)))]
    suffix = match[2]
    if suffix.startswith('['):
        levels.append(('array', int(suffix[1:-1])))
    elif suffix:
        for layer in suffix.split('*')[1:]:
            quals = set(layer.split())
            if not quals <= QUALIFIERS:
                return None
            levels.append(('pointer', sorted(quals)))
    return levels


def _explicit_claims(message, distinguish_unmodeled):
    claims = {}
    if distinguish_unmodeled and (match := re.fullmatch(
            r"too (few|many) arguments to (?:function call|function '[^']+')"
            r"(?:[,;] expected (\d+), have (\d+))?", message)):
        claims = {'argument_count_relation': match[1]}
        if match[2] is not None:
            claims.update(required_parameter_count=int(match[2]), supplied_argument_count=int(match[3]))
    elif distinguish_unmodeled and (match := re.fullmatch(r"duplicate case value(?: '(-?\d+)')?", message)):
        claims = {'duplicate_case_value': True}
        if match[1] is not None:
            claims['repeated_case_value'] = int(match[1])
    elif message in EXACT_RULES:
        claims[EXACT_RULES[message]]=True
    elif match := re.fullmatch(r"(?:operand type is|the operand has type) '([^']+)'",message):
        claims['operand_type']=match[1]
    elif match := re.fullmatch(r"declaration is '([^']+)'",message):
        claims['callee_name']=match[1]
    elif match := re.fullmatch(r"parameter position is (\d+)",message):
        claims['parameter_index']=int(match[1])
    return claims


def review_bound(diagnostic, evidence, source, *, distinguish_unmodeled=False, claim_reader=None):
    """Require one matching target range, exact source identity, and scoped facts."""
    result = dict(schema='diagnostic-content-v2', status='UNKNOWN', claims={},
                  positive_production_eligible=False)
    if digest(source) != evidence.get('source_sha256'):
        return dict(result, reason='SOURCE_HASH_MISMATCH')
    facts = evidence.get('facts', {})
    if distinguish_unmodeled and not facts:
        return dict(result, status='NOT_MODELED', reason='NO_PREOBSERVATION_CONTENT_FACTS')
    offset = diagnostic.get('byte_offset')
    filename = diagnostic.get('file')
    path = evidence.get('path')
    if (diagnostic.get('coordinate_status') != 'EXACT' or type(offset) is not int
            or not 0<=offset<len(source) or not filename or not path
            or Path(filename).resolve() != Path(path).resolve()):
        return dict(result, reason='SOURCE_LOCATION_UNBOUND')
    targets = []
    for target in evidence.get('targets', ()):
        span = target['expression']
        start, end = span['start_offset'], span['end_offset']
        if (0<=start<=offset<end<=len(source)
                and any(a.get('file')==path for a in target['anchors'])):
            targets.append(target['target_id'])
    if len(targets)!=1:
        return dict(result, reason='TARGET_IDENTITY_UNPROVED')
    message = diagnostic['raw_message'].strip()
    claims = claim_reader(message) if claim_reader else {}
    if not claims:
        claims = _explicit_claims(message, distinguish_unmodeled)
    if not claims:
        prior = review_content(message, evidence, source)
        return dict(prior, schema=result['schema'], target=targets[0])
    details={}
    for key in sorted(claims.keys()|facts.keys()):
        fact=facts.get(key,{})
        stated=claims.get(key)
        if key not in claims:
            verdict='NOT_EXPRESSED'
        elif fact.get('proven') is not True or not fact.get('reference'):
            verdict='UNKNOWN'
        elif key=='operand_type' or (claim_reader and key in {'current_typedef_type', 'previous_typedef_type', 'control_type'}):
            aliases=evidence.get('aliases',{})
            unordered = bool(claim_reader and key in {'current_typedef_type', 'previous_typedef_type', 'control_type'})
            left=canonical_type(stated,aliases,unordered_specifiers=unordered)
            right=(canonical_type(fact['expected'],aliases,unordered_specifiers=unordered)
                   if isinstance(fact['expected'],str) else None)
            verdict=('UNKNOWN' if left is None or right is None else
                     'CORRECT' if left==right else
                     'UNKNOWN' if not fact.get('exhaustive', True) else 'INCORRECT')
        else:
            verdict=('CORRECT' if stated==fact['expected'] else
                     'UNKNOWN' if distinguish_unmodeled and not fact.get('exhaustive', True)
                     else 'INCORRECT')
        details[key]=dict(status=verdict,stated=stated,evidence=fact)
    states={d['status'] for d in details.values()}
    status=next((s for s in ('INCORRECT','UNKNOWN','CORRECT') if s in states),'NOT_EXPRESSED')
    return dict(result,status=status,claims=details,target=targets[0],reason='EXPLICIT_BOUND_CLAIMS')
