"""Record-valued fixed argument at an already resolved direct prototype."""
from ..c11_type_queries import Decision, kind
from ..function_call_analysis import fixed_argument_conversion
from .base import Rule


def decide(facts, *, record_fields=None):
    if facts.get("direct_prototype") is not True:
        return Decision("UNKNOWN", "DIRECT_PROTOTYPE_UNPROVED")
    formal, actual = facts.get("formal"), facts.get("actual")
    if kind(formal) != "RECORD" or kind(actual) != "RECORD":
        return Decision("UNKNOWN", "RECORD_ARGUMENT_SUBSET_ONLY")
    return fixed_argument_conversion(formal, actual)


RULE = Rule("V2-03", "MR07", "6.5.2.2p2;6.5.16.1p1", "incompatible_struct_argument", decide)
