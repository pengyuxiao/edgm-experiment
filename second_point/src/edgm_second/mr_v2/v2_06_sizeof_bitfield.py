"""sizeof expression that designates an actual field whose bit-field status changes."""
from ..bitfield_queries import sizeof_constraint
from ..c11_type_queries import Decision
from .base import Rule


def decide(facts, *, record_fields=None):
    bitfield = facts.get("bitfield")
    if type(bitfield) is not bool or facts.get("complete") is not True:
        return Decision("UNKNOWN", "FIELD_DESIGNATION_OR_TYPE_UNPROVED")
    result = sizeof_constraint(facts.get("type"), bitfield=bitfield, complete=True)
    if result.status == "DISALLOWED" and result.reason != "DESIGNATES_BITFIELD":
        return Decision("UNKNOWN", "INDEPENDENT_SIZEOF_TYPE_CONSTRAINT")
    return result


RULE = Rule("V2-06", "MR37", "6.5.3.4p1", "sizeof_bitfield", decide)
