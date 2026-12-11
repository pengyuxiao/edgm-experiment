"""Automatic triage over the existing bound diagnostic comparison and content checks."""

from .diagnostic_comparison import compare

SCHEMA = "c11-automatic-diagnostic-evaluation-v1"
ERRORS = frozenset({"error", "fatal error"})
UNCERTAIN = frozenset({"UNPARSED_DIAGNOSTIC", "AMBIGUOUS_TARGET_ASSIGNMENT"})


def evaluate(view, observation, content=(), *, oracle_valid=True):
    """Return project and standard observations without requiring an expert label."""
    comparison = compare(view, observation, oracle_valid=oracle_valid)
    errors = [d for d in observation["diagnostics"] if d["severity"] in ERRORS]
    by_id = {review["diagnostic_id"]: review for review in content}
    rows = [{
        "id": d["diagnostic_id"], "severity": d["severity"], "category": d["diagnostic_category"],
        "file": d["file"], "line": d["line"], "column": d["column"], "message": d["raw_message"],
        "byte_offset": d["byte_offset"], "coordinate_status": d["coordinate_status"],
        "facts": by_id.get(d["diagnostic_id"], {}).get("claims", {}),
    } for d in errors]
    issues = set(comparison["anomaly_types"])
    status = "UNKNOWN"
    reason = "INVALID_EXECUTION_OR_ORACLE"
    content_states = [by_id[d["diagnostic_id"]]["status"] for d in errors if d["diagnostic_id"] in by_id]
    if comparison["execution_valid"]:
        if "INCORRECT" in content_states:
            status, reason = "MISMATCH", "ATTRIBUTED_FACT_CONTRADICTS_ORACLE"
        elif comparison["unknown_categories"] or issues & UNCERTAIN:
            reason = "CATEGORY_COORDINATE_OR_ASSIGNMENT_UNRESOLVED"
        elif not errors and observation["returncode"] != 0:
            reason = "UNEXPLAINED_NONZERO_RECEIPT"
        elif issues:
            status, reason = "MISMATCH", "STRICT_CONTRACT_DIFFERS"
        elif "UNKNOWN" in content_states:
            reason = "EXPLICIT_CONTENT_UNRESOLVED"
        else:
            status, reason = "MATCH", "STRICT_CONTRACT_SATISFIED"

    observed = any(d["severity"] in ERRORS | {"warning"}
                   and d["parse_status"] in {"LOCATED", "MISSING_COLUMN", "MISSING_LOCATION"}
                   for d in observation["diagnostics"])
    # The captured flags may suppress warnings, so absence cannot establish
    # violation of 5.1.1.3. Invalid runs/Oracles establish no standard result.
    standard = "UNKNOWN"
    if comparison["execution_valid"]:
        if not view["targets"]:
            standard = "NO_CONSTRAINT_OBLIGATION_IN_ORACLE"
        elif observed:
            standard = "MINIMUM_DIAGNOSTIC_OBSERVED"
    return {
        "schema": SCHEMA, "status": status, "reason": reason,
        "standard_diagnostic_obligation": standard, "diagnostics": rows,
        "strict_status": comparison["status"], "strict_reasons": sorted(issues),
        "content_states": content_states,
        "triage": {"MATCH": "RECORD_AUTOMATICALLY", "MISMATCH": "SUSPECT_ONLY",
                   "UNKNOWN": "RECORD_UNRESOLVED"}[status],
        "manual_review_required_for_result": False,
        "defect_confirmation": "NOT_EVALUATED", "positive_feedback_eligible": False,
    }
