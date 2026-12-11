"""Pure per-action acceptance policy. This module cannot execute or train."""
from dataclasses import dataclass
from enum import Enum

from .registry import LOCAL_RULES

VERSION = "mr-v2-per-action-eligibility-v1"


class Origin(str, Enum):
    NATIVE = "NATIVE"
    STRUCTURE_AUGMENTED = "STRUCTURE_AUGMENTED"
    FIXTURE = "FIXTURE"


class Review(str, Enum):
    NOT_RUN = "NOT_RUN"
    CATEGORY_LOCATION_MATCH = "CATEGORY_LOCATION_MATCH"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    UNKNOWN = "UNKNOWN"
    INDEPENDENTLY_REVIEWED = "INDEPENDENTLY_REVIEWED"


@dataclass(frozen=True)
class ActionEvidence:
    """Facts supplied by a named audit; approval fields require independent records."""
    rule_id: str
    action_id: str
    origin: Origin
    preconditions: bool = False
    ast_identity: bool = False
    source_edit: bool = False
    standard_constraint: bool = False
    impact_reviewed: bool = False
    frozen_before_observation: bool = False
    independently_replayed: bool = False
    legal_control_accepted: bool = False
    diagnostics: Review = Review.NOT_RUN
    protocol_approved: bool = False
    online_feedback_reviewed: bool = False
    substantive_feedback_confirmed: bool = False


def assess(evidence):
    """Report boundaries separately; static eligibility does not grant experiment access."""
    if evidence.rule_id not in LOCAL_RULES or not evidence.action_id:
        raise ValueError("UNBOUND_ACTION")
    if not isinstance(evidence.origin, Origin) or not isinstance(evidence.diagnostics, Review):
        raise ValueError("INVALID_EVIDENCE_ENUM")
    prerequisites = {
        "PRECONDITIONS_UNPROVED": evidence.preconditions,
        "AST_RELATION_UNBOUND": evidence.ast_identity,
        "EDIT_UNPROVED": evidence.source_edit,
        "C11_CONSTRAINT_UNPROVED": evidence.standard_constraint,
    }
    native = evidence.origin == Origin.NATIVE and all(v is True for v in prerequisites.values())
    oracle = all(v is True for v in (*prerequisites.values(),
                                    evidence.frozen_before_observation, evidence.independently_replayed))
    fixture = (evidence.origin == Origin.FIXTURE and oracle and evidence.legal_control_accepted is True
               and evidence.diagnostics != Review.NOT_RUN)
    gates = {
        "FIXTURE_ORIGIN": evidence.origin != Origin.FIXTURE,
        **prerequisites,
        "INDEPENDENT_IMPACT_REVIEW_MISSING": evidence.impact_reviewed,
        "PRECOMPILE_FREEZE_MISSING": evidence.frozen_before_observation,
        "INDEPENDENT_REPLAY_MISSING": evidence.independently_replayed,
        "LEGAL_CONTROL_NOT_ACCEPTED": evidence.legal_control_accepted,
        "DIAGNOSTIC_REVIEW_INCOMPLETE": evidence.diagnostics == Review.INDEPENDENTLY_REVIEWED,
        "FORMAL_PROTOCOL_NOT_APPROVED": evidence.protocol_approved,
    }
    blockers = [reason for reason, proven in gates.items() if proven is not True]
    formal = not blockers
    return {"version": VERSION, "rule_id": evidence.rule_id, "action_id": evidence.action_id,
            "origin": evidence.origin.value, "fixture_validation": fixture, "native_applicable": native,
            "oracle_replay_qualified": oracle, "diagnostic_review": evidence.diagnostics.value,
            "formal_experiment_eligible": formal,
            "learning_feedback_eligible": formal and evidence.online_feedback_reviewed is True,
            "positive_feedback_eligible": formal and evidence.online_feedback_reviewed is True
            and evidence.substantive_feedback_confirmed is True,
            "blockers": blockers}
