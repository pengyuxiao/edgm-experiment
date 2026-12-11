"""A prospective V2-06 operand-start policy, separate from the strict view."""
from ..aggregate_analysis import K
from ..source_edit import anchor
from .native import Snapshot, offset_after, require

SCHEMA = "v2-06-physical-operand-ranges-v2-shadow"


def sizeof_operand_model(plan, runtime, variant):
    """Derive the full operand start from P0 AST and transport it to P1."""
    action = plan["action"]
    require(action["rule_id"] == "V2-06", "SIZEOF_RULE_REQUIRED")
    header = plan.get("preprocessing", {}).get("runtime_header_sha256")
    s = Snapshot(action["source"], runtime, runtime_header_sha256=header)
    choices = [i for i, node in enumerate(s.ast.nodes)
               if node.kind == K.CXX_UNARY_EXPR and node.location.offset == action["offset"]]
    require(len(choices) == 1, "SIZEOF_NODE_UNPROVED")
    operand = s.expressions.sizeof_expression(choices[0])
    require(operand is not None, "SIZEOF_OPERAND_UNPROVED")
    start, end = s.span(operand)
    a, b = [offset_after(plan["edits"], p) for p in (start, end)]
    require(s.data[start:end] == variant[a:b], "OPERAND_BYTES_CHANGED")
    point = anchor(plan["variant"], variant, a, a, b, "sizeof_full_operand")
    return {"version": SCHEMA, "applies_to": "BOUND_UNCHANGED_SIZEOF_EXPRESSION_OPERAND",
            "point": point, "strict_view_changed": False,
            "role": "full-expression operand start including directly written parentheses"}
