"""Expression and operation facts over a single fresh public AST snapshot."""
from clang.cindex import TokenKind

from .aggregate_analysis import AggregateQueries, K
from .c11_type_queries import ARRAY_KINDS, FUNCTION_KINDS, kind
from .native_array_analysis import operator


class ExpressionQueries:
    def __init__(self, aggregates: AggregateQueries):
        self.aggregate = aggregates
        self.ast = aggregates.ast

    def special_operator(self, i):
        """libclang exposes the unary type-trait node but not its trait opcode."""
        ast = self.ast
        if ast.nodes[i].kind != K.CXX_UNARY_EXPR or ast.location(i)['macro']:
            return None
        first = next((token for token in ast.nodes[i].get_tokens() if token.kind != TokenKind.COMMENT), None)
        return first.spelling if first and first.spelling in {'sizeof', '_Alignof'} else None

    def sizeof_expression(self, i):
        """Accept a child only when it spans the whole written operand."""
        if self.special_operator(i) != 'sizeof':
            return None
        ast = self.ast
        children = ast.children[i]
        if len(children) != 1 or not ast.nodes[children[0]].kind.is_expression():
            return None
        tokens = [token for token in ast.nodes[i].get_tokens() if token.kind != TokenKind.COMMENT]
        if len(tokens) > 1 and ast.extent(children[0]) == [
                tokens[1].extent.start.offset, tokens[-1].extent.end.offset]:
            return children[0]
        return None

    def operands(self, i):
        ast = self.ast
        node, children = ast.nodes[i], ast.children[i]
        k = node.kind
        op = None
        if k == K.UNARY_OPERATOR and len(children) == 1:
            op, roles = operator(node, 'Unary'), ['operand']
        elif k in {K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR} and len(children) == 2:
            op, roles = operator(node, 'Binary'), ['left', 'right']
        elif k == K.ARRAY_SUBSCRIPT_EXPR and len(children) == 2:
            op = 'subscript'
            base, _ = ast.base_operands(i)
            roles = [('base' if x == base else 'index') if base is not None else 'unknown'
                     for x in children]
        elif k == K.CALL_EXPR and children:
            op = 'call'
            children = [children[0], *(ast.index.get(x) for x in node.get_arguments())]
            roles = ['callee', *('argument' for _ in children[1:])]
        elif k == K.MEMBER_REF_EXPR and len(children) == 1:
            op, roles = 'member', ['receiver']
        elif k == K.CSTYLE_CAST_EXPR:
            expressions = [x for x in children if ast.nodes[x].kind.is_expression()]
            if len(expressions) != 1:
                return dict(operator='cast', status='UNKNOWN', reason='CAST_OPERAND_UNPROVED', operands=[])
            op, roles, children = 'cast', ['source'], expressions
        elif k == K.CONDITIONAL_OPERATOR and len(children) == 3:
            op, roles = 'conditional', ['condition', 'true_value', 'false_value']
        elif k == K.CXX_UNARY_EXPR:
            op = self.special_operator(i)
            operand = self.sizeof_expression(i)
            if operand is None:
                return dict(operator=op, status='UNKNOWN', reason='TYPE_TRAIT_OPERAND_UNPROVED',
                            operands=[], auxiliary=[ast.location(x) for x in children])
            children, roles = [operand], ['operand']
        else:
            return dict(operator=None, status='UNKNOWN', reason='UNSUPPORTED_OPERATION_SHAPE', operands=[])
        operands = [dict(role=role, **self.expression(child)) for child, role in zip(children, roles)
                    if child is not None]
        status = 'KNOWN' if op and len(operands) == len(roles) and 'unknown' not in roles else 'UNKNOWN'
        return dict(operator=op, status=status,
                    reason='OPERANDS_BOUND' if status == 'KNOWN' else 'OPERAND_ROLE_UNPROVED',
                    operands=operands)

    def expression(self, i):
        ast = self.ast
        original = ast.peel(i)
        node = ast.nodes[original]
        before, after = ast.fact(node.type), ast.fact(ast.nodes[i].type)
        if kind(before) in FUNCTION_KINDS:
            category = 'FUNCTION_DESIGNATOR'
        else:
            lvalue = self.aggregate.lvalue(original)
            category = {True: 'LVALUE', False: 'NON_LVALUE', None: 'UNKNOWN'}[lvalue]
        wrappers = []
        inner = i
        while inner != original:
            cursor = ast.nodes[inner]
            wrappers.append(dict(node=inner, kind=cursor.kind.name, type=ast.fact(cursor.type)))
            inner = ast.children[inner][0]
        context = self.context(i)
        return dict(node=i, original=original, site=ast.location(i), original_site=ast.location(original),
                    binding=ast.binding(node.referenced), before=before, after=after, wrappers=wrappers,
                    category=category, evaluation=context)

    def context(self, i):
        """Identify syntactically unevaluated C11 sizeof expression operands."""
        ast = self.ast
        current = ast.parents[i]
        result = 'POTENTIALLY_EVALUATED'
        while current is not None:
            node = ast.nodes[current]
            if node.kind == K.CXX_UNARY_EXPR:
                op = self.special_operator(current)
                if not op:
                    return 'UNKNOWN_TYPE_TRAIT'
                if op == 'sizeof':
                    operand = self.sizeof_expression(current)
                    if operand is None:
                        return 'UNKNOWN_TYPE_TRAIT_OPERAND'
                    typ = ast.nodes[operand].type.get_canonical()
                    while typ.kind.name == 'CONSTANTARRAY':
                        typ = typ.get_array_element_type().get_canonical()
                    if typ.kind.name in ARRAY_KINDS - {'CONSTANTARRAY', 'INCOMPLETEARRAY'}:
                        result = 'VLA_EVALUATION_DEPENDENT'
                    else:
                        return 'UNEVALUATED_SIZEOF'
            if node.kind == K.GENERIC_SELECTION_EXPR:
                result = 'UNKNOWN_GENERIC_SELECTION_ROLE'
            current = ast.parents[current]
        return result
