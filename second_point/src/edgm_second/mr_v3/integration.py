"""Use the existing source qualification and plan format, with a separate registry."""
from types import MappingProxyType

from ..mr_v2.integration import prepare_rule
from ..mr_v2.native import Snapshot, Unavailable
from . import v2_call_arity_extension, v3_01_missing_label, v3_02_register_alignment, v3_03_typedef_redeclaration

RULES = MappingProxyType({module.RULE.rule_id: module for module in (
    v3_01_missing_label, v3_02_register_alignment, v3_03_typedef_redeclaration,
)})
EXTENSIONS = MappingProxyType({"V2-09": v2_call_arity_extension})


def positions(rule_id, source, runtime):
    """Return syntactic positions only. Qualification is a separate step."""
    module = RULES.get(rule_id) or EXTENSIONS.get(rule_id)
    if module is None:
        return []
    try:
        snapshot = Snapshot(source, runtime)
    except (OSError, Unavailable):
        return []
    return [node.location.offset for node in snapshot.ast.nodes if node.kind == module.SOURCE[0]]


def prepare(rule_id, source, runtime, offset, output):
    module = RULES.get(rule_id) or EXTENSIONS.get(rule_id)
    if module is None:
        return {"status": "UNKNOWN", "reason": "RULE_NOT_IMPLEMENTED"}, None
    plan, variant = prepare_rule(module.RULE, module.SOURCE, source, runtime, offset, output)
    if variant is None and plan["reason"] != "OUTPUT_MUST_BE_SEPARATE":
        return {**plan, "status": "NOT_APPLICABLE"}, None
    return plan, variant
