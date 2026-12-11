"""Pure per-action acceptance policy. This module cannot execute or train."""
from dataclasses import dataclass
from enum import Enum

from ..diagnostic_evaluation import SCHEMA as AUTOMATIC_SCHEMA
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


PHASE_VERSION = "mr-v2-per-action-phases-v2"


class Purpose(str, Enum):
    HISTORICAL_REPLAY = "HISTORICAL_REPLAY"
    PROSPECTIVE = "PROSPECTIVE"
    FIXTURE_VALIDATION = "FIXTURE_VALIDATION"


def assess_phases(evidence, *, purpose, impact_scope_verified=False):
    """Separate a prospective admission decision from observation and feedback.

    The caller supplies audited evidence. A historical or fixture record
    cannot become a prospective action by satisfying retrospective checks.
    """
    if not isinstance(purpose, Purpose):
        raise ValueError("UNBOUND_ACTION_PURPOSE")
    previous = assess(evidence)
    static = all(value is True for value in (evidence.preconditions, evidence.ast_identity,
                                              evidence.source_edit, evidence.standard_constraint))
    bounded_impact = impact_scope_verified is True
    entry_gates = {
        "NONPROSPECTIVE_ACTION": purpose == Purpose.PROSPECTIVE and evidence.origin != Origin.FIXTURE,
        "STATIC_RELATION_UNPROVED": static,
        "BOUNDED_IMPACT_UNPROVED": bounded_impact,
        "SEALED_ORACLE_UNPROVED": previous["oracle_replay_qualified"],
        "LEGAL_CONTROL_NOT_ACCEPTED": evidence.legal_control_accepted,
        "FORMAL_PROTOCOL_NOT_APPROVED": evidence.protocol_approved,
        "PROSPECTIVE_ACTION_ALREADY_OBSERVED": evidence.diagnostics == Review.NOT_RUN,
    }
    blockers = [code for code, passed in entry_gates.items() if passed is not True]
    feedback_gates = {key: val for key, val in entry_gates.items()
                      if key != "PROSPECTIVE_ACTION_ALREADY_OBSERVED"}
    feedback_gates.update({"INDEPENDENT_DIAGNOSTIC_REVIEW_MISSING":
                           evidence.diagnostics == Review.INDEPENDENTLY_REVIEWED,
                           "ONLINE_FEEDBACK_REVIEW_MISSING": evidence.online_feedback_reviewed})
    feedback_blockers = [code for code, passed in feedback_gates.items() if passed is not True]
    return {"version": PHASE_VERSION, "action_id": evidence.action_id, "rule_id": evidence.rule_id,
            "origin": evidence.origin.value, "purpose": purpose.value,
            "static_relation_verified": static, "sealed_oracle_replayed": previous["oracle_replay_qualified"],
            "bounded_impact_verified": bounded_impact, "diagnostic_contract_state": evidence.diagnostics.value,
            "formal_entry_ready": not blockers, "entry_blockers": blockers,
            "learning_feedback_ready": not feedback_blockers, "feedback_blockers": feedback_blockers,
            "positive_feedback_ready": not feedback_blockers and evidence.substantive_feedback_confirmed is True}


def assess_automatic(evidence, *, purpose, impact_scope_verified=False, result=None):
    """Use pre-run safeguards only for entry; record post-run triage without a signature."""
    if result is not None:
        if (evidence.rule_id not in LOCAL_RULES or not evidence.action_id
                or result.get("schema") != AUTOMATIC_SCHEMA or result.get("action_id") != evidence.action_id):
            raise ValueError("AUTOMATIC_DIAGNOSTIC_ACTION_UNBOUND")
        return {"action_id": evidence.action_id, "entry_ready": False, "entry_blockers": [],
                "automatic_disposition": result["triage"], "positive_feedback_ready": False}
    phases = assess_phases(evidence, purpose=purpose, impact_scope_verified=impact_scope_verified)
    return {
        "action_id": evidence.action_id,
        "entry_ready": phases["formal_entry_ready"], "entry_blockers": phases["entry_blockers"],
        "automatic_disposition": None, "positive_feedback_ready": False,
    }
