"""Positive ICE width versus an independently established target limit."""
from ..bitfield_queries import width_constraint
from ..c11_type_queries import Decision
from ..semantic_adaptation import integer_expression
from .base import Rule


def decide(facts, *, record_fields=None):
    limit = facts.get("max_width")
    if type(limit) is not int or limit < 1:
        return Decision("UNKNOWN", "BASE_WIDTH_UNPROVED")
    if type(facts.get("named")) is not bool:
        return Decision("UNKNOWN", "BITFIELD_DECLARATION_FACTS_MISSING")
    ice = integer_expression(facts.get("expression", {}))
    if ice["status"] == "KNOWN" and ice["value"] <= 0:
        return Decision("UNKNOWN", "NONPOSITIVE_WIDTH_OUTSIDE_SUBSET")
    return width_constraint(ice, named=facts["named"], type_kind=facts.get("type_kind"), max_width=limit)


RULE = Rule("V2-05", "MR35", "6.7.2.1p4", "invalid_bitfield_width", decide)
