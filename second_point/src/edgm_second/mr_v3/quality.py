"""Extended diagnostic evidence. Source facts and wording rules have separate inputs."""
from collections import Counter
import re

from ..diagnostic_content_v2 import review_bound
from ..diagnostic_evaluation import ERRORS, evaluate
from ..mr_v2.integration import content_evidence, parse_receipt
from ..mr_v2.position_evaluation import EXTENDED_SCHEMA, evaluate_attribution, prepare_position_oracle
from ..source_edit import anchor

from .additional_claims import extract as extract_additional_claims, extract_current, infer as infer_additional_facts
from .attribution_policies import ROLE_POLICIES

LABEL = r"(?:label '([^']+)' (?:used but not defined|referenced but not defined)|use of undeclared label '([^']+)')"
ALIGNMENT = r"(?:alignment specified for 'register' (?:object|variable) '([^']+)'|'register' variable cannot be aligned)"
TYPEDEF = r"typedef redefinition with different types \('([^']+)' vs '([^']+)'\)"
CONFLICT = r"conflicting types for '([^']+)'; have '([^']+)'"
ARRAY_TYPES = r"redeclaration of '[^']+' with a different type: 'int\[(\d+)\]' vs 'int\[(\d+)\]'"
ADDRESS = r"address of bit-field requested(?: for '[^']+')?|cannot take address of bit-field(?: '[^']+')?"

# These extractors interpret explicit claims; they never supply expected facts.
def extract_claims(message, *, archived=False):
    if match := re.fullmatch(LABEL, message):
        return {"missing_function_label": True, "label_name": match[1] or match[2]}
    if match := re.fullmatch(ALIGNMENT, message):
        result = {"register_alignment_conflict": True}
        if match[1] is not None:
            result["object_name"] = match[1]
        return result
    if match := re.fullmatch(TYPEDEF, message):
        return {"typedef_types_conflict": True, "current_typedef_type": match[1], "previous_typedef_type": match[2]}
    if match := re.fullmatch(ARRAY_TYPES, message):
        return {"current_array_bound": int(match[1]), "previous_array_bound": int(match[2])}
    if match := re.fullmatch(CONFLICT, message):
        if array := re.fullmatch(r"int\[(\d+)\]", match[2]):
            return {"current_array_bound": int(array[1])}
        return {"redeclared_name": match[1], "current_typedef_type": match[2]}
    if re.fullmatch(ADDRESS, message):
        return {"address_applies_to_bitfield": True}
    return extract_additional_claims(message) if archived else extract_current(message)


def archived_claims(message):
    return extract_claims(message, archived=True)


def _additional_facts(plan):
    if plan["status"] != "QUALIFIED_BOUNDED_CONFORMANCE" or "variant" not in plan["local"]:
        return {}
    rid = plan["action"]["rule_id"]
    verdict = tuple(plan["local"]["variant"])
    after = plan["after"]
    if rid == "V2-11" and verdict == ("DISALLOWED", "SAME_SCOPE_ARRAY_TYPES_CONFLICT"):
        first, second = (after[k]["levels"][0] for k in ("first", "second"))
        if all(item["kind"] == "CONSTANTARRAY" and type(item["bound"]) is int for item in (first, second)):
            return {"current_array_bound": second["bound"], "previous_array_bound": first["bound"]}
    if rid == "V2-12" and verdict == ("DISALLOWED", "DESIGNATES_BITFIELD"):
        return {"address_applies_to_bitfield": True}
    if rid == "V3-01" and verdict == ("DISALLOWED", "MISSING_FUNCTION_LABEL"):
        return {"missing_function_label": True, "label_name": after["label_name"]}
    if rid == "V3-02" and verdict == ("DISALLOWED", "REGISTER_OBJECT_ALIGNMENT"):
        return {"register_alignment_conflict": True, "object_name": after["object_name"]}
    if rid == "V3-03" and verdict == ("DISALLOWED", "INCOMPATIBLE_TYPEDEF_REDECLARATION"):
        return {"redeclared_name": after["typedef_name"], "typedef_types_conflict": True,
                "current_typedef_type": "long", "previous_typedef_type": "int"}
    return infer_additional_facts(rid, verdict, after)


def _position_policy(plan, p1, positions):
    if not positions["mandatory_diagnostic_proved"] or len(plan["view"]["targets"]) != 1:
        return None
    rid = plan["action"]["rule_id"]
    policy = ROLE_POLICIES.get(rid)
    target, = plan["view"]["targets"]
    span = target["expression"]
    start, end = span["start_offset"], span["end_offset"]
    if rid == "V2-09" and plan["after"] == {"fixed_prototype": True, "parameters": 1, "arguments": 0}:
        match = re.fullmatch(rb"(?P<callee>[A-Za-z_]\w*)\s*\(\s*(?P<list_end>\))", p1[start:end])
        if match and tuple(plan["local"]["variant"]) == ("DISALLOWED", "FIXED_ARITY_MISMATCH"):
            return ([(role, start + match.start(role)) for role in match.groupdict()],
                    "The callee and empty argument-list end identify the missing sole argument.")
    if rid == "V2-02":
        match = re.fullmatch(rb"(?P<operator>\*)\s*(?P<operand>[A-Za-z_]\w*)", p1[start:end])
        if match and tuple(plan["local"]["variant"]) == ("DISALLOWED", "POINTER_OPERAND_REQUIRED"):
            return ([(role, start + match.start(role)) for role in match.groupdict()],
                    "Both the dereference operator and its operand identify the pointer requirement.")
    if policy:
        reason, roles, basis = policy
        local = plan["local"]
        proved_reason = local.get("reason") if rid == "V2-01" else (
            local["variant"][1] if local["variant"][0] == "DISALLOWED" else None)
        if proved_reason == reason:
            selected = [(a["role"], a["offset"]) for a in target["anchors"]
                        if a["role"] in roles and start <= a["offset"] < end]
            if (Counter(role for role, _ in selected) == Counter(roles)
                    and len({offset for _, offset in selected}) == len(selected)
                    and all(not chr(p1[offset]).isspace() for _, offset in selected)):
                return selected, basis
    return None


def prepare_quality(plan, p0, p1):
    """Freeze exact positions and independently established facts before any receipt."""
    positions = prepare_position_oracle(plan, p0, p1)
    positions["schema"] = EXTENDED_SCHEMA
    policy = _position_policy(plan, p1, positions)
    if policy is not None:
        selected, basis = policy
        target, = plan["view"]["targets"]
        span = target["expression"]
        points = [anchor(plan["variant"], p1, offset, span["start_offset"], span["end_offset"], role)
                  for role, offset in selected]
        positions["diagnostic_expectation"] = {
            "kind": "UNIQUE_EXACT" if len(points) == 1 else "MULTIPLE_EXACT",
            "points": points, "basis": basis, "authority": "PROJECT_ATTRIBUTION_POLICY",
            "clause": target["clause"], "target_id": target["target_id"],
        }
    evidence = content_evidence(plan)
    for k, value in _additional_facts(plan).items():
        evidence["facts"][k] = {"expected": value, "proven": True,
                                "exhaustive": not isinstance(value, list),
                                "reference": f'{plan["action_id"]} / {plan["standard"]["constraint"]} / after'}
    return {"positions": positions, "content": evidence}


def _normalize_categories(observation, p1, evidence):
    for diagnostic in observation["diagnostics"]:
        if diagnostic["severity"] not in ERRORS:
            continue
        text = diagnostic["raw_message"]
        if re.fullmatch(LABEL, text):
            category = "undefined_goto_label"
        elif re.fullmatch(ALIGNMENT, text):
            category = "alignment_register_conflict"
        elif re.fullmatch(TYPEDEF, text):
            category = "incompatible_typedef_redeclaration"
        elif re.fullmatch(CONFLICT, text) and diagnostic["coordinate_status"] == "EXACT":
            offset = diagnostic["byte_offset"]
            # The qualified declaration's span starts at its own specifiers,
            # even if earlier statements share the physical line.
            if not any(re.match(rb"typedef\b", p1[span["start_offset"]:span["end_offset"]])
                       and span["file"] == diagnostic["file"]
                       and span["start_offset"] <= offset < span["end_offset"]
                       for span in (item["witness_range"] for item in evidence["violation_locations"])):
                continue
            category = "incompatible_typedef_redeclaration"
        else:
            continue
        diagnostic.update(diagnostic_category=category, category_rule_version=EXTENDED_SCHEMA)


def judge(plan, quality, p1, receipt, compiler, version, *, claim_reader=extract_claims):
    """Read a receipt only after the versioned position/content contract is frozen."""
    if (quality["positions"]["action_id"] != plan["action_id"]
            or quality["content"]["source_sha256"] != plan["variant_sha256"]
            or quality["content"]["targets"] != plan["view"]["targets"]):
        raise ValueError("QUALITY_EVIDENCE_NOT_BOUND")
    observation, _ = parse_receipt(plan, p1, receipt, compiler, version)
    _normalize_categories(observation, p1, quality["positions"])
    errors = [d for d in observation["diagnostics"] if d["severity"] in ERRORS]
    reviews = [{"diagnostic_id": d["diagnostic_id"], **review_bound(
        d, quality["content"], p1, distinguish_unmodeled=True, claim_reader=claim_reader)} for d in errors]
    old = evaluate(plan["view"], observation, reviews,
                   oracle_valid=quality["positions"]["mandatory_diagnostic_proved"])
    result = evaluate_attribution(quality["positions"], p1, observation, reviews)
    dims = old["dimensions"]
    result.update(category=dims["category"], content=dims["content"],
                  modeled_field_results=[{key: review["claims"].get(key, {}).get("status", "UNRESOLVED")
                                          for key in quality["content"]["facts"]} for review in reviews],
                  content_reviews=reviews,
                  actual_errors=[{"category": d["diagnostic_category"], "message": d["raw_message"],
                                  "line": d["line"], "column": d["column"]} for d in errors])
    return result
