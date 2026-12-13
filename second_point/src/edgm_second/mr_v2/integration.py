"""Deterministic bounded V2 planning, replay and diagnostics for conformance tests."""
from collections import Counter
import json
from pathlib import Path

from clang.cindex import LibclangError, TranslationUnitLoadError

from ..diagnostic_comparison import compare
from ..diagnostic_content_v2 import review_bound
from ..diagnostic_evaluation import evaluate
from ..diagnostic_parser import VERSIONS, parse
from ..mr05_edit_validation import QualifiedSource
from ..source_edit import digest
from .native import Snapshot, qualify, require
from .v2_01_subscript import array_witness as _array

VERSION = "c11-mr-v2-conformance-v1"
FLAGS = ("-std=c11", "-fsyntax-only", "-w")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def positions(rule_id, source, runtime, *, runtime_header_sha256=None):
    """Enumerate AST offsets of the requested role; each still requires prepare()."""
    from .registry import ALL_SOURCE_RULES

    node_kind, role, _ = ALL_SOURCE_RULES[rule_id]
    if rule_id == "V2-01":
        ast = QualifiedSource(source, runtime).ast
    else:
        ast = Snapshot(source, runtime, runtime_header_sha256=runtime_header_sha256).ast
    return [{"offset": n.location.offset, "role": role} for n in ast.nodes if n.kind == node_kind]


def prepare(rule_id, source, runtime, offset, output, *, target=None, runtime_header_sha256=None):
    """Qualify one explicit source position and derive a pre-observation Oracle."""
    from .registry import ALL_RULES, ALL_SOURCE_RULES

    if rule_id not in ALL_SOURCE_RULES:
        return {"status": "UNKNOWN", "reason": "RULE_NOT_IMPLEMENTED"}, None
    return prepare_rule(ALL_RULES[rule_id], ALL_SOURCE_RULES[rule_id], source, runtime, offset, output,
                        target=target, runtime_header_sha256=runtime_header_sha256)


def prepare_rule(rule, source_rule, source, runtime, offset, output, *, target=None,
                 runtime_header_sha256=None, snapshot_type=Snapshot, failure_status=None):
    """Plan one explicitly chosen node using a rule module's own source entry."""
    rule_id = rule.rule_id
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output:
        return {"status": "UNKNOWN", "reason": "OUTPUT_MUST_BE_SEPARATE"}, None
    node_kind, role, strategy = source_rule
    try:
        if rule_id == "V2-01":
            control, variant, details = _array(source, runtime, offset, output)
        else:
            snapshot = snapshot_type(source, runtime, runtime_header_sha256=runtime_header_sha256)
            matches = snapshot.site_matches(node_kind, offset)
            require(len(matches) == 1, "AST_POSITION_IDENTITY_UNPROVED")
            if rule_id == "V2-05":
                verify_target_identity(target, runtime)
                local = strategy(snapshot, matches[0], target)
            else:
                local = strategy(snapshot, matches[0])
            variant, details = qualify(rule, snapshot, local, output)
            if snapshot.preprocessing is not None:
                details["preprocessing"] = snapshot.preprocessing
            control = snapshot.data
    except (LibclangError, TranslationUnitLoadError) as exc:
        if failure_status is None:
            raise
        return {"status": "UNKNOWN", "reason": "AST_UNAVAILABLE", "detail": str(exc)}, None
    except (OSError, ValueError) as exc:
        return {"status": failure_status(exc) if failure_status else "UNKNOWN", "reason": str(exc)}, None

    identity = {"source_sha256": digest(control), "source": str(source), "rule_id": rule_id,
                "offset": offset, "role": role}
    diagnostic_unknown = rule_id == "V2-10"
    standard = {"constraint": rule.clause, "diagnostic_obligation": "N1570 5.1.1.3",
                "translation_unit_minimum": "at least one diagnostic for a constraint violation"}
    if diagnostic_unknown:
        standard = {"constraint": None, "related_rules": rule.clause,
                    "diagnostic_obligation": "UNKNOWN",
                    "reason": details["local"]["variant"].reason}
    return {"schema": VERSION, "status": ("SEMANTIC_TRANSITION_DIAGNOSTIC_UNKNOWN" if diagnostic_unknown
                                           else "QUALIFIED_BOUNDED_CONFORMANCE"),
            "action": identity, "action_id": digest(canonical(identity)), "variant": str(output),
            "variant_sha256": digest(variant), "standard": standard,
            "project": {"severities": ["error", "fatal error"], "exact_locations": True,
                           "content": "separate", "confirmation": "independent_review_required"},
            "formal_execution_eligible": False, "reward_eligible": False, **details}, variant


def verify_target_identity(model, runtime):
    """Bind target-dependent local facts to the actual driver and runtime files."""
    require(model is not None, "BOUND_TARGET_MODEL_REQUIRED")
    current = model["current_identity"]
    require(current == model["bound_identity"] and current.get("flags") == list(FLAGS)
            and Path(current["runtime"]).resolve() == Path(runtime).resolve()
            and bool(current.get("files")), "TARGET_IDENTITY_MISMATCH")
    for name, expected in current["files"].items():
        path = Path(name)
        require(path.is_file() and digest(path.read_bytes()) == expected, "TARGET_FILE_IDENTITY_MISMATCH")


def verify(plan, runtime, variant, *, target=None):
    """Fresh independent replay, without reading any compiler result."""
    if plan.get("schema") != VERSION:
        return False
    try:
        action = plan["action"]
        rebuilt, data = prepare(action["rule_id"], action["source"], runtime, action["offset"],
                                plan["variant"], target=target,
                                runtime_header_sha256=plan.get("preprocessing", {}).get("runtime_header_sha256"))
        return data is not None and data == variant and canonical(rebuilt) == canonical(plan)
    except (KeyError, TypeError, ValueError):
        return False


def _bound_observation(plan, runtime, variant, process, compiler, driver, target, *, current=False):
    """Validate and parse a single supplied receipt, then attribute its claims."""
    require(verify(plan, runtime, variant, target=target), "ORACLE_REPLAY_MISMATCH")
    compiled_path = Path(plan["variant"])
    require(compiled_path.is_file() and compiled_path.read_bytes() == variant,
            "OBSERVATION_SOURCE_BYTES_MISMATCH")
    version = driver["version"]
    require(compiler in VERSIONS and VERSIONS[compiler] == version, "UNCALIBRATED_DRIVER")
    command = process["command"]
    paths = [str(Path(runtime).resolve()), plan["variant"]]
    require(command[1:] == [*FLAGS, "-I", *paths], "UNFROZEN_OBSERVATION_COMMAND")
    executable = Path(command[0]).resolve()
    require(str(executable) == driver["path"] and digest(executable.read_bytes()) == driver["sha256"],
            "OBSERVATION_DRIVER_IDENTITY_MISMATCH")
    if plan["action"]["rule_id"] == "V2-05":
        recorded = target["bound_identity"]["files"]
        require(str(Path(command[0]).resolve()) in recorded, "UNBOUND_WIDTH_OBSERVATION_DRIVER")
    return parse_receipt(plan, variant, process, compiler, version, current=current)


def parse_receipt(plan, variant, process, compiler, version, *, current=True):
    """Interpret a source-bound receipt after the caller verifies its provenance."""
    require(digest(variant) == plan["variant_sha256"], "OBSERVATION_SOURCE_BYTES_MISMATCH")
    contexts = [{"file": plan["variant"], "role": a["role"], "exact_offsets": [a["offset"]]}
                for t in plan["view"]["targets"] for a in t["anchors"] if a["role"] == "case_label"]
    observation = parse(process, compiler, version, plan["action_id"],
                        sources={plan["variant"]: variant},
                        rule_set="c11-diagnostic-quality-v2" if current else "stage7a-c11-v1",
                        semantic_context=contexts)
    content_input = content_evidence(plan, current=current)
    content = [{"diagnostic_id": d["diagnostic_id"],
                **review_bound(d, content_input, variant, distinguish_unmodeled=current)}
               for d in observation["diagnostics"] if d["severity"] in {"error", "fatal error"}]
    return observation, content


def content_evidence(plan, *, current=True):
    """Derive optional content facts from sealed source evidence, without message keywords."""
    facts = {key: {"expected": value, "proven": True,
                   "exhaustive": key not in {"actual_type", "formal_type", "control_type"},
                   "reference": plan["action_id"]}
             for key, value in plan["content_facts"].items()}
    if current and plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE":
        clause = plan["standard"]["constraint"]
        proof = f'{plan["action_id"]} / {clause} / after'
        for key, value in _derived_content_facts(plan, clause).items():
            facts[key] = {"expected": value, "proven": True, "reference": proof}
    return {"path": plan["variant"], "source_sha256": plan["variant_sha256"],
            "targets": plan["view"]["targets"], "facts": facts}


def _derived_content_facts(plan, clause):
    rule_id = plan["action"]["rule_id"]
    if rule_id not in {"V2-09", "V2-14"}:
        return {}
    reason = plan["local"]["variant"][1]
    after = plan["after"]
    if (rule_id, clause, reason) == ("V2-09", "6.5.2.2p2", "FIXED_ARITY_MISMATCH"):
        required, supplied = after["parameters"], after["arguments"]
        if after["fixed_prototype"] is True and type(required) is int and type(supplied) is int and 0 <= supplied < required:
            return {"required_parameter_count": required, "supplied_argument_count": supplied,
                    "argument_count_relation": "few"}
    if (rule_id, clause, reason) == ("V2-14", "6.8.4.2p3,p5", "DUPLICATE_CONVERTED_CASE"):
        values = after["converted_values"]
        if after["control_kind"] == "INT" and all(type(value) is int for value in values):
            duplicated = {value for value, count in Counter(values).items() if count > 1}
            if len(duplicated) == 1:
                return {"duplicate_case_value": True, "repeated_case_value": duplicated.pop()}
    return {}


def inspect_observation(plan, runtime, variant, process, compiler, driver, *, target=None):
    """Return the legacy result shape required by frozen experiments."""
    observation, content = _bound_observation(plan, runtime, variant, process, compiler, driver, target)
    comparison = compare(plan["view"], observation,
                         oracle_valid=plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")
    require(not (comparison.get("unknown_categories") and comparison["status"] == "NORMAL"),
            "UNKNOWN_CANNOT_MATCH")
    return {"observation": observation, "comparison": comparison,
            "content": content,
            "defect_confirmation": "NOT_REVIEWED", "reward_eligible": False}


def evaluate_observation(plan, runtime, variant, process, compiler, driver, *, target=None):
    """Replay once, then automatically classify a new or archived MR V2 receipt."""
    observation, content = _bound_observation(plan, runtime, variant, process, compiler, driver, target, current=True)
    return {"action_id": plan["action_id"], "compiler": compiler,
            **evaluate(plan["view"], observation, content,
                       oracle_valid=plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")}
