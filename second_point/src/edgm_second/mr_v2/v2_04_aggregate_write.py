"""Whole-record assignment and recursive const subobject."""
from ..aggregate_analysis import modifiability
from ..c11_type_queries import Decision, kind
from .base import Rule


def decide(facts, *, record_fields=None):
    typ = facts.get("type")
    if kind(typ) != "RECORD" or facts.get("complete") is not True or facts.get("lvalue") is not True:
        return Decision("UNKNOWN", "COMPLETE_RECORD_LVALUE_UNPROVED")
    if record_fields is None:
        return Decision("UNKNOWN", "RECORD_FIELDS_UNPROVED")
    result = modifiability(typ, lvalue=True, complete=True, record_fields=record_fields)
    if result["status"] == "MODIFIABLE":
        return Decision("ALLOWED", result["reason"])
    if result["reason"] == "CONST_MEMBER":
        return Decision("DISALLOWED", result["reason"])
    return Decision("UNKNOWN", result["reason"])


RULE = Rule("V2-04", "MR03", "6.3.2.1p1;6.5.16p2", "not_modifiable_lvalue", decide)
