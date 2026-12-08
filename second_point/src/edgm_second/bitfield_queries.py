"""Separate C11 bit-field, integer constant, address, and size constraints."""
import re

from .aggregate_analysis import K, record_key
from .c11_type_queries import FUNCTION_KINDS, UNKNOWN_KINDS, Decision, kind


def integer_constant(expr):
    """Conservative §6.6p6 sublanguage of already identified expression roles."""
    if expr and expr.get('kind') in {'INTEGER_LITERAL', 'ENUM_CONSTANT'}:
        value = expr.get('value')
        if type(value) is int:
            return dict(status='KNOWN', reason='INTEGER_CONSTANT_OPERAND', value=value)
    return dict(status='UNKNOWN', reason='ICE_OUTSIDE_SUBSET', value=None)


def width_constraint(ice, *, named, type_kind, max_width=None):
    """§6.7.2.1p4–5. A supplied limit must describe the target type's width."""
    if type_kind not in {'BOOL', 'INT', 'UINT'}:
        return Decision('UNKNOWN', 'IMPLEMENTATION_DEFINED_BITFIELD_TYPE')
    if ice['status'] != 'KNOWN':
        return Decision('UNKNOWN', ice['reason'])
    value = ice['value']
    if value < 0 or (named and value == 0):
        return Decision('DISALLOWED', 'NEGATIVE_OR_NAMED_ZERO_WIDTH')
    if max_width is None and value <= 1:
        return Decision('ALLOWED', 'WITHIN_MINIMUM_TYPE_WIDTH')
    if max_width is None:
        return Decision('UNKNOWN', 'BASE_WIDTH_UNPROVED')
    return (Decision('ALLOWED', 'WIDTH_WITHIN_BASE_TYPE') if value <= max_width
            else Decision('DISALLOWED', 'WIDTH_EXCEEDS_BASE_TYPE'))


def address_constraint(*, bitfield, category, register=None, special_operand=False):
    """§6.5.3.2p1. special_operand means the actual result of [] or unary *."""
    if bitfield is True:
        return Decision('DISALLOWED', 'DESIGNATES_BITFIELD')
    if special_operand or category == 'FUNCTION_DESIGNATOR':
        return Decision('ALLOWED', 'SUBSCRIPT_INDIRECTION_OR_FUNCTION')
    if category == 'NON_LVALUE' or register is True:
        return Decision('DISALLOWED', 'NON_LVALUE_OR_REGISTER_OBJECT')
    if bitfield is False and category == 'LVALUE' and register is False:
        return Decision('ALLOWED', 'ADDRESSABLE_OBJECT_LVALUE')
    return Decision('UNKNOWN', 'ADDRESSABILITY_UNPROVED')


def sizeof_constraint(fact, *, bitfield, complete=None):
    """Type and designation constraints common to the sizeof operand forms."""
    if bitfield is True:
        return Decision('DISALLOWED', 'DESIGNATES_BITFIELD')
    if kind(fact) in FUNCTION_KINDS | {'VOID', 'INCOMPLETEARRAY'} or complete is False:
        return Decision('DISALLOWED', 'FUNCTION_OR_INCOMPLETE_TYPE')
    if bitfield is False and complete is True and kind(fact) not in UNKNOWN_KINDS:
        return Decision('ALLOWED', 'COMPLETE_NON_BITFIELD_OBJECT_TYPE')
    return Decision('UNKNOWN', 'SIZEOF_OPERAND_UNPROVED')


class BitFieldQueries:
    def __init__(self, expressions):
        self.expr = expressions
        self.ast = expressions.ast

    def ice(self, i):
        ast = self.ast
        node = ast.nodes[ast.peel(i)]
        if node.kind == K.DECL_REF_EXPR and node.referenced and node.referenced.kind == K.ENUM_CONSTANT_DECL:
            return integer_constant(dict(kind='ENUM_CONSTANT', value=node.referenced.enum_value))
        if node.kind == K.INTEGER_LITERAL and not ast.location(i)['macro']:
            tokens = list(node.get_tokens())
            if len(tokens) == 1:
                match = re.fullmatch(r'(0[xX][0-9a-fA-F]+|0[0-7]*|[1-9][0-9]*)([uU]([lL]|ll|LL)?|([lL]|ll|LL)[uU]?)?',
                                     tokens[0].spelling)
                if match:
                    digits = match[1]
                    base = 16 if digits.lower().startswith('0x') else 8 if digits.startswith('0') else 10
                    return integer_constant(dict(kind='INTEGER_LITERAL', value=int(digits, base)))
        return integer_constant(None)

    def field(self, i):
        ast = self.ast
        node = ast.nodes[i]
        if node.kind != K.FIELD_DECL:
            return dict(status='UNKNOWN', reason='NOT_FIELD_DECL')
        identity = ast.binding(node)
        bitfield = node.is_bitfield()
        result = dict(status='KNOWN', identity=identity, site=ast.location(i),
                      owner=ast.binding(node.semantic_parent), type=ast.fact(node.type),
                      bitfield=bitfield, named=bool(node.spelling), name=node.spelling,
                      uses=self.expr.aggregate.references[record_key(identity)])
        if bitfield:
            candidates = [j for j in ast.children[i] if ast.nodes[j].kind.is_expression()]
            ice = self.ice(candidates[0]) if len(candidates) == 1 else integer_constant(None)
            width = node.get_bitfield_width()
            result.update(observed_width=width if width >= 0 else None,
                          width_expression=ast.location(candidates[0]) if len(candidates) == 1 else None,
                          ice=ice, constraint=width_constraint(ice, named=result['named'],
                                                               type_kind=kind(result['type']))._asdict())
        return result

    def operand(self, i):
        ast = self.ast
        info = self.expr.expression(i)
        node = ast.nodes[info['original']]
        target = node.referenced
        bitfield = (target.is_bitfield() if target and target.kind == K.FIELD_DECL else
                    None if node.kind in {K.MEMBER_REF_EXPR, K.GENERIC_SELECTION_EXPR, K.UNEXPOSED_EXPR}
                    else False)
        register = None
        if node.kind == K.DECL_REF_EXPR and target and target.kind in {K.VAR_DECL, K.PARM_DECL}:
            register = target.storage_class.name == 'REGISTER'
        if node.kind == K.MEMBER_REF_EXPR and bitfield is not None:
            member = self.expr.aggregate.member(info['original'])
            if member['status'] == 'KNOWN' and member['path'][-1]['access'] == 'arrow':
                register = False
            elif member['status'] == 'KNOWN':
                base = info['original']
                while ast.nodes[base].kind == K.MEMBER_REF_EXPR and len(ast.children[base]) == 1:
                    base = ast.peel(ast.children[base][0])
                owner = ast.nodes[base].referenced
                if ast.nodes[base].kind == K.DECL_REF_EXPR and owner and owner.kind in {K.VAR_DECL, K.PARM_DECL}:
                    register = owner.storage_class.name == 'REGISTER'
        special = node.kind == K.ARRAY_SUBSCRIPT_EXPR or (
            node.kind == K.UNARY_OPERATOR and self.expr.operands(info['original'])['operator'] == '*')
        complete = self.expr.aggregate.expression(i).get('complete')
        return dict(info, bitfield=bitfield,
                    address=address_constraint(bitfield=bitfield, category=info['category'],
                                               register=register, special_operand=special)._asdict(),
                    sizeof=sizeof_constraint(info['before'], bitfield=bitfield, complete=complete)._asdict())
