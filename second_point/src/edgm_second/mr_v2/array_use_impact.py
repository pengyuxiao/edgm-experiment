"""Describe immediate consumers of a proved V2-01 change from the legal AST."""
from ..c11_type_queries import array_bounds, kind
from ..native_array_analysis import K, operator
from .native import require

BINARY_TYPES = {
    **dict.fromkeys(("*", "/", "%"), "6.5.5p2"),
    **dict.fromkeys(("+", "-"), "6.5.6p2–3"),
    **dict.fromkeys(("<<", ">>"), "6.5.7p2"),
    **dict.fromkeys(("<", ">", "<=", ">="), "6.5.8p2"),
    **dict.fromkeys(("==", "!="), "6.5.9p2"),
    "&": "6.5.10p2", "^": "6.5.11p2", "|": "6.5.12p2",
    "&&": "6.5.13p2", "||": "6.5.14p2", "=": "6.5.16p2;6.5.16.1p1",
}
UNARY_TYPES = {"+": "6.5.3.3p1", "-": "6.5.3.3p1", "~": "6.5.3.3p1", "!": "6.5.3.3p1"}
FIXED_INT_RESULT = frozenset(("<", ">", "<=", ">=", "==", "!=", "&&", "||"))


def parent_dependency(fact):
    """Describe the legal parent's rule and normal result-type dependency separately."""
    state = fact["status"]
    role, op, side = (fact.get(key) for key in ("role", "operator", "operand_side"))
    result = "UNKNOWN"
    obligation = "UNKNOWN"
    if state == "VALUE_DISCARDED":
        result, obligation = "OTHER_OPERAND_TYPE", "DISCARDED_VALUE_STILL_REQUIRES_VALID_EXPRESSION"
    elif state == "TYPE_DEPENDENT":
        obligation = "TYPE_OR_CONVERSION_RULE"
        if role == "CALL_EXPR":
            result = "DECLARED_FUNCTION_RETURN_TYPE"
        elif role in {"IF_STMT", "RETURN_STMT"}:
            result = "STATEMENT_NO_RESULT_TYPE"
        elif ((role == "BINARY_OPERATOR" and op in FIXED_INT_RESULT)
              or (role == "UNARY_OPERATOR" and op == "!")):
            result = "FIXED_INT"
        elif role == "COMPOUND_ASSIGNMENT_OPERATOR" or (role == "BINARY_OPERATOR" and op == "="):
            result = "LEFT_OPERAND_TYPE" if side == "left" else "OTHER_OPERAND_TYPE"
        elif op in {"<<", ">>"} and side == "right":
            result = "OTHER_OPERAND_TYPE"
        elif op == ",":
            result, obligation = "RIGHT_OPERAND_TYPE", "VALID_EXPRESSION_USED_FOR_RESULT"
        elif role in {"UNARY_OPERATOR", "BINARY_OPERATOR"}:
            result = "OPERAND_TYPE_CAN_CONTRIBUTE"
    return {"normal_result_type": result, "operand_obligation": obligation,
            "separate_violation_after_invalid_child": "UNKNOWN",
            "post_edit_runtime_effect": "UNKNOWN"}


def consumer_fact(ast, terminal):
    child, parent = ast.above(terminal)
    if parent is None:
        return {"status": "UNKNOWN", "reason": "PARENT_MISSING"}
    cursor = ast.nodes[parent]
    children = ast.children[parent]
    role = cursor.kind.name
    base = {"node": ast.location(parent), "role": role,
            "legal_type": kind(ast.fact(ast.nodes[child].type))}
    if ast.location(parent)["macro"]:
        return {**base, "status": "UNKNOWN", "reason": "PARENT_OVERLAPS_MACRO"}
    status = "TYPE_DEPENDENT"
    if cursor.kind in {K.BINARY_OPERATOR, K.COMPOUND_ASSIGNMENT_OPERATOR} and child in children:
        op = operator(cursor, "Binary")
        base.update(operator=op, operand_side=("left" if child == children[0] else "right"))
        if op == "," and child == children[0]:
            return {**base, "status": "VALUE_DISCARDED", "clause": "6.5.17p2",
                    "reason": "LEFT_OPERAND_DOES_NOT_SUPPLY_RESULT_TYPE"}
        if op == ",":
            clause = "6.5.17p2"
        elif cursor.kind == K.COMPOUND_ASSIGNMENT_OPERATOR and op and op.endswith("="):
            clause = "6.5.16p2;6.5.16.2p1"
        else:
            clause = BINARY_TYPES.get(op)
        if clause:
            return {**base, "status": status, "clause": clause}
    if cursor.kind == K.IF_STMT and children and child == children[0]:
        return {**base, "status": status, "clause": "6.8.4.1p1", "operand": "condition"}
    if cursor.kind == K.RETURN_STMT and children == [child]:
        return {**base, "status": status, "clause": "6.8.6.4p3", "operand": "return_value"}
    if cursor.kind == K.UNARY_OPERATOR and children == [child]:
        op = operator(cursor, "Unary")
        base["operator"] = op
        if op in UNARY_TYPES:
            return {**base, "status": status, "clause": UNARY_TYPES[op]}
        if op in {"++", "--"}:
            lexical = [t.spelling for t in cursor.get_tokens()]
            if lexical and lexical[0] == op:
                return {**base, "status": status, "clause": "6.5.3.1p1", "operand": "prefix"}
            if lexical and lexical[-1] == op:
                return {**base, "status": status, "clause": "6.5.2.4p1", "operand": "postfix"}
    if cursor.kind == K.CALL_EXPR:
        matches = [index for index, arg in enumerate(cursor.get_arguments())
                   if ast.index.get(arg) == child]
        callee = cursor.referenced
        if len(matches) == 1 and callee is not None and callee.kind == K.FUNCTION_DECL:
            params = tuple(callee.get_arguments())
            if matches[0] < len(params) and callee.type.get_canonical().kind.name == "FUNCTIONPROTO":
                return {**base, "status": status, "clause": "6.5.2.2p2",
                        "callee": ast.binding(callee), "argument_index": matches[0],
                        "parameter_type": params[matches[0]].type.get_canonical().spelling}
    return {**base, "status": "UNKNOWN", "reason": "CONSUMER_ROLE_OR_TYPE_RULE_UNPROVED"}


def analyze(qualified, witness):
    """Bind all directly referenced uses to their terminal and immediate consumer."""
    ast = qualified.ast
    proof = witness["proof"]
    declaration = witness["root"]["declaration"]
    decl_id = declaration["canonical_node"]
    require(ast.binding(ast.nodes[decl_id]) == declaration, "IMPACT_DECLARATION_CHANGED")
    current = qualified.static.mode_a(decl_id, axis=witness["axis"])
    require(current == proof, "IMPACT_LOCAL_PROOF_DRIFT")
    refs = qualified.static.queries.direct_uses(decl_id)["relations"]["REFERENCES_DECLARATION"]
    rows = []
    for reference, path in zip(refs, proof["paths"], strict=True):
        edge = reference["edge"]
        ref_id = edge["source"]
        terminal = path[-1]
        a, b = reference["site"]["range"]
        x, y = path[0]["site"]["range"]
        require(ast.nodes[ref_id].referenced.canonical == ast.nodes[decl_id].canonical
                and x <= a < b <= y and terminal["hypothetical"]["status"] == "INVALID",
                "IMPACT_REFERENCE_OR_TERMINAL_UNPROVED")
        fact = consumer_fact(ast, terminal["node_id"])
        require(fact.get("role") == terminal["context"].split(":", 1)[0], "IMPACT_CONSUMER_ROLE_DRIFT")
        rows.append({"reference": reference["site"]["range"], "terminal": terminal["site"]["range"],
                     "ranks": [[v["original"]["result"]["rank"],
                                None if v["hypothetical"]["result"] is None
                                else v["hypothetical"]["result"]["rank"]] for v in path],
                     "root_constraint": witness["proof"]["rule"], "parent": fact,
                     "separate_parent_violation": "UNPROVED_AFTER_INVALID_CHILD"})
    return {
        "declaration": declaration,
        "linkage": proof["declaration"]["linkage"],
        "bounds_before": array_bounds(proof["before"]),
        "bounds_after": array_bounds(proof["hypothetical"]),
        "direct_reference_enumeration": "CLOSED_FOR_FROZEN_MAIN_FILE_STATIC_RELATION",
        "runtime_or_abi_closure": "UNKNOWN",
        "sites": rows,
    }
