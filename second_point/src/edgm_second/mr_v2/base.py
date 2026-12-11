"""Local rule evidence and paired judgments. No source edits or compiler calls."""
from dataclasses import dataclass, field
from typing import Callable

from ..c11_type_queries import Decision


@dataclass(frozen=True)
class Rule:
    rule_id: str
    legacy_id: str
    clause: str
    category: str
    decide: Callable[..., Decision]


@dataclass(frozen=True)
class LocalPair:
    rule_id: str
    clause: str
    status: str
    control: Decision
    variant: Decision
    expected_category: str | None
    scope: str = field(default="LOCAL_FACTS", init=False)
    execution_eligible: bool = field(default=False, init=False)


def compare_facts(rule, control, variant, *, control_records=None, variant_records=None):
    """Pair independently supplied facts without certifying their source or the edit."""
    before = rule.decide(control, record_fields=control_records)
    after = rule.decide(variant, record_fields=variant_records)
    if "UNKNOWN" in (before.status, after.status):
        status = "UNKNOWN"
    elif (before.status, after.status) == ("ALLOWED", "DISALLOWED"):
        status = "PROVED_LOCAL"
    else:
        status = "NO_CONSTRAINT_TRANSITION"
    return LocalPair(rule.rule_id, rule.clause, status, before, after,
                     rule.category if status == "PROVED_LOCAL" else None)
