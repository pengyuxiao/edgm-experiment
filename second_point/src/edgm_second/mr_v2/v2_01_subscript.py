"""Subscript operand transition, independently of array edit eligibility."""
from clang.cindex import CursorKind

from ..c11_type_queries import Decision, subscript_type
from ..mr05_edit_validation import QualifiedSource
from .base import Rule
from .native import require


def decide(facts, *, record_fields=None):
    operands = facts.get("operands")
    if not isinstance(operands, (list, tuple)) or len(operands) != 2:
        return Decision("UNKNOWN", "SUBSCRIPT_OPERANDS_UNPROVED")
    result = subscript_type(*operands)
    status = {"VALID": "ALLOWED", "INVALID": "DISALLOWED", "UNKNOWN": "UNKNOWN"}
    return Decision(status[result["status"]], result["reason"])


RULE = Rule("V2-01", "MR05", "6.5.2.1p1", "invalid_subscript", decide)


SOURCE = (CursorKind.VAR_DECL, "array_declaration", None)


def array_witness(source, runtime, offset, output):
    old = QualifiedSource(source, runtime)
    candidates = [i for i, node in enumerate(old.ast.nodes)
                  if node.kind == SOURCE[0] and node.location.offset == offset]
    require(len(candidates) == 1, "ARRAY_DECLARATION_IDENTITY_UNPROVED")
    proof, variant = old.witness(candidates[0], 0, output)
    view = {"category": proof["category"], "targets": proof["targets"]}
    return old.data, variant, {"edits": proof["edits"], "mapping": proof["mapping"],
                              "bindings": proof["root"], "before": proof["proof"]["before"],
                              "after": proof["proof"]["hypothetical"], "local": proof["proof"],
                              "view": view, "legal_neighbors": proof["controls"],
                              "content_facts": {"subscript_base_not_pointer_or_array": True}}


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
