"""Subscript operand transition, independently of array edit eligibility."""
from ..c11_type_queries import Decision, subscript_type
from .base import Rule


def decide(facts, *, record_fields=None):
    operands = facts.get("operands")
    if not isinstance(operands, (list, tuple)) or len(operands) != 2:
        return Decision("UNKNOWN", "SUBSCRIPT_OPERANDS_UNPROVED")
    result = subscript_type(*operands)
    status = {"VALID": "ALLOWED", "INVALID": "DISALLOWED", "UNKNOWN": "UNKNOWN"}
    return Decision(status[result["status"]], result["reason"])


RULE = Rule("V2-01", "MR05", "6.5.2.1p1", "invalid_subscript", decide)
