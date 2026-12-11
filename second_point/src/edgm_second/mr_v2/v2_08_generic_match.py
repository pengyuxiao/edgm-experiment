"""Loss of compatible association in a generic selection without a default."""
from ..c11_type_queries import Decision
from ..semantic_adaptation import generic_selection
from .base import Rule


def decide(facts, *, record_fields=None):
    associations = facts.get("associations")
    if associations is None:
        return Decision("UNKNOWN", "GENERIC_ASSOCIATIONS_UNPROVED")
    if any(item.get("default") is True for item in associations):
        return Decision("UNKNOWN", "DEFAULT_OUTSIDE_MATCH_LOSS_SUBSET")
    return generic_selection(facts.get("control"), associations,
                             context_proven=facts.get("context_proven"))


RULE = Rule("V2-08", "MR22", "6.5.1.1p2", "generic_no_match", decide)
