"""Single opt-in entry for existing bounded MR V2 and V3 source rules."""
from collections import Counter, defaultdict
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import MappingProxyType

from clang.cindex import LibclangError, TranslationUnitLoadError

from ..mr05_edit_validation import QualifiedSource
from ..mr_v2.integration import VERSION, canonical, prepare_rule
from ..mr_v2.native import Unavailable
from ..mr_v2.registry import ALL_RULES, ALL_SOURCE_RULES
from ..mr_v2 import v2_12_bitfield_address, v2_14_case_collision
from . import v2_call_arity_extension, v3_01_missing_label, v3_02_register_alignment, v3_03_typedef_redeclaration
from .source_analysis import PhysicalSnapshot

RULES = MappingProxyType({module.RULE.rule_id: module for module in (
    v3_01_missing_label, v3_02_register_alignment, v3_03_typedef_redeclaration,
)})
EXTENSIONS = MappingProxyType({"V2-09": v2_call_arity_extension})
SWITCH_CONTROL_TYPES = ("INT", "UINT")

UNPROVED = {
    "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED", "MAIN_FILE_PHYSICAL_RANGE_REQUIRED",
    "TOKEN_OUTSIDE_MAIN_FILE", "EDIT_OVERLAPS_MACRO", "RUNTIME_INCLUDE_RESOLUTION_MISMATCH",
    "RUNTIME_HEADER_IDENTITY_MISMATCH", "SOURCE_CHANGED_DURING_ANALYSIS", "LEGAL_AST_REQUIRED",
    "AST_POSITION_IDENTITY_UNPROVED", "REFERENCE_IDENTITY_UNPROVED", "REFERENCE_NOT_IN_MAIN_FILE",
    "DECLARATION_IDENTITY_UNPROVED", "PROTOTYPE_SNAPSHOT_MISMATCH", "BOUND_TARGET_MODEL_REQUIRED",
    "TARGET_IDENTITY_MISMATCH", "TARGET_FILE_IDENTITY_MISMATCH",
}


def adapter(rule_id):
    if rule_id == "V2-12":
        module = v2_12_bitfield_address
        return module.RULE, (*module.SOURCE[:2], partial(module.propose, equivalent_unsigned=True))
    if rule_id == "V2-14":
        module = v2_14_case_collision
        return (replace(module.RULE, decide=partial(module.decide, control_kinds=SWITCH_CONTROL_TYPES)),
                (*module.SOURCE[:2], partial(module.propose, control_kinds=SWITCH_CONTROL_TYPES)))
    module = RULES.get(rule_id) or EXTENSIONS.get(rule_id)
    if module:
        return module.RULE, module.SOURCE
    if rule_id in ALL_RULES:
        return ALL_RULES[rule_id], ALL_SOURCE_RULES[rule_id]
    return None


def failure_status(exc):
    if not isinstance(exc, Unavailable):
        return "UNKNOWN"
    reason = str(exc)
    return ("UNKNOWN" if reason in UNPROVED or reason.endswith("_UNPROVED")
            or reason.startswith("LOCAL_PAIR_UNKNOWN:") else "NOT_APPLICABLE")


def discover_positions(rule_id, source, runtime, *, runtime_header_sha256=None):
    """Report source admission and unresolved AST identities separately from positions."""
    selected = adapter(rule_id)
    if selected is None:
        return {"status": "UNKNOWN", "reason": "RULE_NOT_IMPLEMENTED", "offsets": [], "rejections": {}}
    try:
        if rule_id == "V2-01":
            array = QualifiedSource(source, runtime)
            if array.graph["status"] != "OK":
                raise Unavailable("LEGAL_AST_REQUIRED")
            ast = array.ast
        else:
            snapshot = PhysicalSnapshot(source, runtime, runtime_header_sha256=runtime_header_sha256)
            ast = snapshot.ast
    except (LibclangError, TranslationUnitLoadError) as exc:
        return {"status": "UNKNOWN", "reason": "AST_UNAVAILABLE", "detail": str(exc),
                "offsets": [], "rejections": {}}
    except (OSError, ValueError) as exc:
        return {"status": failure_status(exc), "reason": str(exc), "offsets": [], "rejections": {}}
    node_kind = selected[1][0]
    groups = defaultdict(list)
    for i, node in enumerate(ast.nodes):
        if node.kind == node_kind:
            groups[node.location.offset].append(i)
    accepted, rejected = [], Counter()
    for offset, matches in groups.items():
        if len(matches) != 1:
            rejected["AST_POSITION_IDENTITY_UNPROVED"] += 1
            continue
        if rule_id == "V2-01":
            if ast.location(matches[0])["macro"]:
                rejected["MAIN_FILE_PHYSICAL_RANGE_REQUIRED"] += 1
                continue
        else:
            try:
                snapshot.span(matches[0])
            except Unavailable as exc:
                rejected[str(exc)] += 1
                continue
        accepted.append(offset)
    status = "OK" if accepted else "UNKNOWN" if rejected else "NOT_APPLICABLE"
    return {"status": status, "offsets": sorted(accepted), "rejections": dict(rejected)}


def positions(rule_id, source, runtime, *, runtime_header_sha256=None):
    """Backwards-compatible offsets view for callers that do not need refusal details."""
    return discover_positions(rule_id, source, runtime,
                              runtime_header_sha256=runtime_header_sha256)["offsets"]


def prepare(rule_id, source, runtime, offset, output, *, runtime_header_sha256=None, target=None):
    selected = adapter(rule_id)
    if selected is None:
        return {"status": "UNKNOWN", "reason": "RULE_NOT_IMPLEMENTED"}, None
    return prepare_rule(*selected, source, runtime, offset, output, target=target,
                        runtime_header_sha256=runtime_header_sha256, snapshot_type=PhysicalSnapshot,
                        failure_status=failure_status)


def verify(plan, runtime, variant, *, target=None):
    """Rebuild through the same opt-in entry and verify the full pre-observation plan."""
    if plan.get("schema") != VERSION:
        return False
    try:
        action = plan["action"]
        source = Path(action["source"])
        rebuilt, data = prepare(action["rule_id"], source, runtime, action["offset"], plan["variant"],
                                target=target, runtime_header_sha256=plan.get("preprocessing", {}).get(
                                    "runtime_header_sha256"))
        return data is not None and data == variant and canonical(rebuilt) == canonical(plan)
    except (KeyError, TypeError, ValueError):
        return False
