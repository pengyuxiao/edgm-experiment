"""Automatic triage over the existing bound diagnostic comparison and content checks."""

from .diagnostic_comparison import compare

SCHEMA = "c11-automatic-diagnostic-evaluation-v2"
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
    reason = "ORACLE_UNAVAILABLE" if not oracle_valid or view is None else "INVALID_EXECUTION"
    content_states = [by_id[d["diagnostic_id"]]["status"] for d in errors if d["diagnostic_id"] in by_id]
    content_status = next((state for state in ("INCORRECT", "UNKNOWN", "CORRECT",
                                               "NOT_EXPRESSED", "NOT_MODELED")
                           if state in content_states), "NOT_EVALUATED" if errors else "NOT_APPLICABLE")
    strict_status = "UNKNOWN"
    if comparison["execution_valid"]:
        if comparison["unknown_categories"] or issues & UNCERTAIN:
            reason = "CATEGORY_COORDINATE_OR_ASSIGNMENT_UNRESOLVED"
        elif not errors and observation["returncode"] != 0:
            reason = "UNEXPLAINED_NONZERO_RECEIPT"
        elif issues:
            strict_status, reason = "MISMATCH", "STRICT_CONTRACT_DIFFERS"
        else:
            strict_status, reason = "MATCH", "STRICT_CONTRACT_SATISFIED"
        status = strict_status
        if content_status == "INCORRECT":
            status, reason = "MISMATCH", "ATTRIBUTED_FACT_CONTRADICTS_ORACLE"
        elif strict_status == "MATCH" and content_status == "UNKNOWN":
            status, reason = "UNKNOWN", "MODELED_CONTENT_UNRESOLVED"
        elif strict_status == "MATCH" and content_status == "NOT_MODELED":
            reason = "STRICT_CONTRACT_SATISFIED_CONTENT_NOT_MODELED"

    category = position = "UNKNOWN"
    if comparison["execution_valid"]:
        targets = view["targets"]
        expected_categories = {target["category"] for target in targets}
        if not targets:
            category = position = "NOT_APPLICABLE"
        elif not errors:
            category = position = "NOT_OBSERVED"
        else:
            categories = {d["diagnostic_category"] for d in errors}
            if categories - expected_categories - {"unknown"}:
                category = "MISMATCH"
            elif "unknown" not in categories:
                category = "MATCH"
            if all(d["parse_status"] == "LOCATED" and d["coordinate_status"] == "EXACT" for d in errors):
                position = ("MATCH" if all(edge["location_targets"] for edge in comparison["edges"])
                            else "MISMATCH")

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
        "dimensions": {"error_fatal_presence": "OBSERVED" if errors else "NOT_OBSERVED",
                       "category": category, "exact_position": position,
                       "category_and_position_contract": strict_status, "content": content_status},
        "content_states": content_states,
        "triage": {"MATCH": "RECORD_AUTOMATICALLY", "MISMATCH": "SUSPECT_ONLY",
                   "UNKNOWN": "RECORD_UNRESOLVED"}[status],
        "manual_review_required_for_result": False,
        "defect_confirmation": "NOT_EVALUATED", "positive_feedback_eligible": False,
    }
