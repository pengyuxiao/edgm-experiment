"""Explicit unary indirection after value conversion."""
from ..c11_type_queries import ARITHMETIC_KINDS, Decision, array_conversion, kind
from .base import Rule


def decide(facts, *, record_fields=None):
    operand = array_conversion(facts.get("operand"))["after"]
    tag = kind(operand)
    if tag == "POINTER":
        return Decision("ALLOWED", "POINTER_OPERAND")
    if tag in ARITHMETIC_KINDS | {"RECORD", "VOID"}:
        return Decision("DISALLOWED", "POINTER_OPERAND_REQUIRED")
    return Decision("UNKNOWN", "INDIRECTION_OPERAND_UNPROVED")


RULE = Rule("V2-02", "MR04", "6.5.3.2p2", "invalid_indirection", decide)
