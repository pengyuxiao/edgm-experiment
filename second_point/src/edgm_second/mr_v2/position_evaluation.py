"""Exact diagnostic attribution over a sealed MR V2 semantic witness."""
import re

from ..diagnostic_evaluation import ERRORS
from ..source_edit import anchor, digest

SCHEMA = "mr-v2-exact-attribution-v1"
EXTENDED_SCHEMA = "mr-v3-exact-attribution-v1"
PARSED = {"LOCATED", "MISSING_COLUMN", "MISSING_LOCATION"}

# Rules bind concrete syntax inside a previously proved semantic target.
# Each rule states why its points can identify the violation. ISO C does
# not require a compiler to select any of these points.
RULES = {
    "V2-06": (
        "6.5.3.4p1", "DESIGNATES_BITFIELD",
        rb"(?P<operator>sizeof)\s*(?P<operand>\(\s*(?P<member_expr>[A-Za-z_]\w*)"
        rb"\s*\.\s*(?P<member_name>[A-Za-z_]\w*)\s*\))",
        "The sizeof operator applies the constraint. Its complete parenthesized operand, "
        "the member access, and the member name identify the bit-field designation.",
    ),
    "V2-09": (
        "6.5.2.2p2", "FIXED_ARITY_MISMATCH",
        rb"(?P<callee>[A-Za-z_]\w*)\s*\(\s*[0-9]+(?:\s*,\s*[0-9]+)*\s*(?P<list_end>\))",
        "The callee identifies the call checked against the prototype. The closing delimiter "
        "identifies where the supplied argument list ends when an argument is missing.",
    ),
    "V2-18": (
        "6.7.6.2p1", "NONPOSITIVE_CONSTANT_ARRAY_BOUND",
        rb"int\s+[A-Za-z_]\w*\s*\[\s*(?P<bound>[A-Za-z_]\w*)\s*\]",
        "The bound use supplies the offending integer constant expression. This policy selects "
        "the bound token as its one exact point, independent of the enumerator edit.",
    ),
}


def _mutation_locations(plan, p0, p1):
    edits, chunks = [], []
    cursor = shift = 0
    action = plan["action"]
    for edit in sorted(plan["edits"], key=lambda item: (item["start"], item["end"])):
        start, end = edit["start"], edit["end"]
        before, after = edit["before"].encode(), edit["after"].encode()
        if not cursor <= start <= end <= len(p0) or p0[start:end] != before:
            raise ValueError("UNBOUND_EDIT")
        mapped = start + shift
        edits.append({
            "p0": anchor(action["source"], p0, start, start, end, "edit_input"),
            "p1": anchor(plan["variant"], p1, mapped, mapped, mapped + len(after), "edit_output"),
        })
        chunks.extend((p0[cursor:start], after))
        cursor = end
        shift += len(after) - len(before)
    if b"".join([*chunks, p0[cursor:]]) != p1:
        raise ValueError("EDIT_REPLAY_MISMATCH")
    return edits


def prepare_position_oracle(plan, p0, p1):
    """Build a receipt-independent policy from source bytes and a verified plan."""
    action = plan["action"]
    if digest(p0) != action["source_sha256"] or digest(p1) != plan["variant_sha256"]:
        raise ValueError("UNBOUND_POSITION_SOURCE")
    clause = plan["standard"].get("constraint")
    proved = bool(clause and plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")
    targets = plan["view"]["targets"]
    result = {
        "schema": SCHEMA, "action_id": plan["action_id"], "source_sha256": digest(p1),
        "mutation_locations": _mutation_locations(plan, p0, p1),
        "violation_locations": [{
            "target_id": target["target_id"], "category": target["category"], "clause": clause,
            "witness_range": anchor(plan["variant"], p1, target["expression"]["start_offset"],
                                    target["expression"]["start_offset"],
                                    target["expression"]["end_offset"], target["target_id"]),
        } for target in targets] if proved else [],
        "mandatory_diagnostic_proved": proved,
        "expected_category": plan["view"]["category"] if proved else None,
        "diagnostic_expectation": {"kind": "UNKNOWN", "points": [],
                                   "basis": "NO_ATTRIBUTION_POLICY" if proved else "UNPROVED_CONSTRAINT"},
    }
    rule = RULES.get(action["rule_id"])
    if not proved or rule is None or len(targets) != 1:
        return result
    rule_clause, reason, pattern, basis = rule
    target, = targets
    start, end = (target["expression"][key] for key in ("start_offset", "end_offset"))
    matched = re.fullmatch(pattern, p1[start:end])
    if clause != rule_clause or matched is None or tuple(plan["local"]["variant"]) != ("DISALLOWED", reason):
        result["diagnostic_expectation"]["basis"] = "WITNESS_OUTSIDE_POLICY"
        return result
    if action["rule_id"] == "V2-09":
        facts = plan["after"]
        if not facts["fixed_prototype"] or not facts["arguments"] < facts["parameters"]:
            result["diagnostic_expectation"]["basis"] = "MISSING_ARGUMENTS_UNPROVED"
            return result
    points = [anchor(plan["variant"], p1, start + matched.start(role), start, end, role)
              for role in matched.groupdict()]
    result["diagnostic_expectation"] = {
        "kind": "UNIQUE_EXACT" if len(points) == 1 else "MULTIPLE_EXACT",
        "points": points, "basis": basis, "authority": "PROJECT_ATTRIBUTION_POLICY",
        "clause": clause, "target_id": target["target_id"],
    }
    return result


def _attested_empty_capture(capture, observation, model):
    """Require a complete, unsuppressed C11 capture bound to this variant."""
    if not capture or not capture.get("reference") or capture.get("unsuppressed") is not True:
        return False
    files = {item["witness_range"]["file"] for item in model["violation_locations"]}
    command = capture.get("command")
    return (capture.get("stdout") == capture.get("stderr") == ""
            and capture.get("returncode") == observation["returncode"] == 0
            and capture.get("source_sha256") == model["source_sha256"]
            and isinstance(command, (list, tuple)) and len(command) >= 3
            and all(isinstance(arg, str) for arg in command)
            and files == {command[-1]}
            and [arg for arg in command if arg.startswith("-std=")] == ["-std=c11"]
            and not {"-w", "-Wno-everything"}.intersection(command))


def evaluate_attribution(model, variant, observation, content=(), *, complete_capture=None):
    """Evaluate independent outcomes. Absence counts only with a proven complete capture."""
    if model["schema"] not in {SCHEMA, EXTENDED_SCHEMA} or model["source_sha256"] != digest(variant):
        raise ValueError("UNBOUND_ATTRIBUTION_MODEL")
    diagnostics = observation["diagnostics"]
    complete_run = (observation["process_status"] in {"ok", "nonzero"}
                    and isinstance(observation["returncode"], int) and observation["returncode"] >= 0
                    and not observation["driver_ice"])
    errors = [d for d in diagnostics if d["severity"] in ERRORS]
    candidates = [d for d in errors if d["diagnostic_category"] == model["expected_category"]]
    expectation = model["diagnostic_expectation"]
    ats = {(p["file"], p["offset"]) for p in expectation["points"]}
    ranges = [item["witness_range"] for item in model["violation_locations"]
              if item["target_id"] == expectation.get("target_id")]
    positions = []
    for d in errors:
        point = (d["file"], d["byte_offset"])
        target_bound = type(point[1]) is int and any(
            point[0] == span["file"] and span["start_offset"] <= point[1] < span["end_offset"] for span in ranges)
        if (not complete_run or expectation["kind"] == "UNKNOWN" or d not in candidates
                or not target_bound or d["parse_status"] != "LOCATED" or d["coordinate_status"] != "EXACT"):
            status = "UNKNOWN"
        else:
            status = "MATCH" if point in ats else "POSITION_CONTRACT_DIFFERENCE"
        positions.append({"diagnostic_id": d["diagnostic_id"], "file": d["file"],
                          "line": d["line"], "column": d["column"], "byte_offset": d["byte_offset"],
                          "coordinate_kind": d.get("coordinate_kind"), "status": status})
    states = {item["status"] for item in positions}
    if not complete_run or expectation["kind"] == "UNKNOWN":
        position = "UNKNOWN"
    elif not errors:
        position = "NOT_OBSERVED"
    else:
        position = next(s for s in ("POSITION_CONTRACT_DIFFERENCE", "UNKNOWN", "MATCH") if s in states)

    standard = "UNKNOWN"
    if complete_run and model["mandatory_diagnostic_proved"]:
        if any(d["severity"] in ERRORS | {"warning"} and d["parse_status"] in PARSED for d in diagnostics):
            standard = "MINIMUM_DIAGNOSTIC_OBSERVED"
        elif not diagnostics and not observation["preamble"] and _attested_empty_capture(complete_capture, observation, model):
            standard = "STANDARD_DIAGNOSTIC_OBLIGATION_VIOLATION"

    semantic = "UNKNOWN"
    if complete_run and model["mandatory_diagnostic_proved"]:
        target_ids = {witness["target_id"] for witness in model["violation_locations"]}
        reviewed = {review["diagnostic_id"]: review for review in content}
        facts = [reviewed[d["diagnostic_id"]] for d in errors if d["diagnostic_id"] in reviewed
                 and reviewed[d["diagnostic_id"]].get("target") in target_ids]
        if any(review["status"] == "INCORRECT" and any(
                claim["status"] == "INCORRECT" and claim["evidence"].get("proven") is True
                and claim["evidence"].get("reference") for claim in review.get("claims", {}).values())
               for review in facts):
            semantic = "PROVED_SEMANTIC_CONTRADICTION"
        elif errors and len(facts) == len(errors) and all(
                r["status"] == "CORRECT" and r.get("claims")
                and all(c["status"] == "CORRECT" for c in r["claims"].values()) for r in facts):
            semantic = "CHECKED_FACTS_CONSISTENT"

    quality = []
    if complete_run and model["mandatory_diagnostic_proved"]:
        if not errors and observation["returncode"] == 0:
            quality.append("EXPECTED_ERROR_FATAL_NOT_OBSERVED")
        elif any(d["diagnostic_category"] not in {"unknown", model["expected_category"]} for d in errors):
            quality.append("DIAGNOSTIC_CATEGORY_EXPECTATION_DIFFERENCE")

    findings = quality.copy()
    if standard == "STANDARD_DIAGNOSTIC_OBLIGATION_VIOLATION":
        findings.append(standard)
    if semantic == "PROVED_SEMANTIC_CONTRADICTION":
        findings.append(semantic)
    if position == "POSITION_CONTRACT_DIFFERENCE":
        findings.append(position)
    if "UNKNOWN" in {standard, semantic, position} or "UNKNOWN" in states:
        findings.append("INSUFFICIENT_EVIDENCE")
    return {
        "schema": model["schema"], "diagnostic_locations": positions, "position_outcome": position,
        "standard_outcome": standard, "standard_capture_reference": (complete_capture or {}).get("reference"),
        "semantic_outcome": semantic, "quality_expectation_differences": quality, "findings": findings,
        "defect_confirmation": "NOT_EVALUATED",
    }
