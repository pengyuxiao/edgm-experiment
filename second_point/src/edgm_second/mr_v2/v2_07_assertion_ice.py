"""Loss of the integer constant expression property in a static assertion."""
from ..c11_type_queries import Decision
from ..semantic_adaptation import integer_expression
from .base import Rule


def decide(facts, *, record_fields=None):
    ice = integer_expression(facts.get("expression", {}))
    if ice["status"] == "NOT_ICE":
        return Decision("DISALLOWED", ice["reason"])
    if ice["status"] == "KNOWN" and ice["value"] != 0:
        return Decision("ALLOWED", "NONZERO_ICE")
    if ice["status"] == "KNOWN":
        return Decision("UNKNOWN", "FALSE_ASSERTION_OUTSIDE_ICE_LOSS_SUBSET")
    return Decision("UNKNOWN", ice["reason"])


RULE = Rule("V2-07", "MR31", "6.6p6;6.7.10p2", "nonconstant_static_assert", decide)
