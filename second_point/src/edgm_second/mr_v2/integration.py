"""Deterministic bounded V2 planning, replay and diagnostics for conformance tests."""
import json
from pathlib import Path

from ..diagnostic_comparison import compare
from ..diagnostic_content_v2 import review_bound
from ..diagnostic_evaluation import evaluate
from ..diagnostic_parser import VERSIONS, parse
from ..mr05_edit_validation import QualifiedSource
from ..source_edit import digest
from .native import Snapshot, qualify, require
from .registry import LOCAL_RULES, SOURCE_RULES

VERSION = "c11-mr-v2-conformance-v1"
FLAGS = ("-std=c11", "-fsyntax-only", "-w")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def _array(source, runtime, offset, output):
    old = QualifiedSource(source, runtime)
    candidates = [i for i, node in enumerate(old.ast.nodes)
                  if node.kind == SOURCE_RULES["V2-01"][0] and node.location.offset == offset]
    require(len(candidates) == 1, "ARRAY_DECLARATION_IDENTITY_UNPROVED")
    proof, variant = old.witness(candidates[0], 0, output)
    view = {"category": proof["category"], "targets": proof["targets"]}
    return old.data, variant, {"edits": proof["edits"], "mapping": proof["mapping"],
                               "bindings": proof["root"], "before": proof["proof"]["before"],
                               "after": proof["proof"]["hypothetical"], "local": proof["proof"],
                               "view": view, "legal_neighbors": proof["controls"],
                               "content_facts": {"subscript_base_not_pointer_or_array": True}}


def positions(rule_id, source, runtime, *, runtime_header_sha256=None):
    """Enumerate AST offsets of the requested role; each still requires prepare()."""
    node_kind, role, _ = SOURCE_RULES[rule_id]
    if rule_id == "V2-01":
        ast = QualifiedSource(source, runtime).ast
    else:
        ast = Snapshot(source, runtime, runtime_header_sha256=runtime_header_sha256).ast
    return [{"offset": n.location.offset, "role": role} for n in ast.nodes if n.kind == node_kind]


def prepare(rule_id, source, runtime, offset, output, *, target=None, runtime_header_sha256=None):
    """Qualify one explicit source position and derive a pre-observation Oracle."""
    if rule_id not in SOURCE_RULES:
        return {"status": "UNKNOWN", "reason": "RULE_NOT_IMPLEMENTED"}, None
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output:
        return {"status": "UNKNOWN", "reason": "OUTPUT_MUST_BE_SEPARATE"}, None
    node_kind, role, strategy = SOURCE_RULES[rule_id]
    try:
        if rule_id == "V2-01":
            control, variant, details = _array(source, runtime, offset, output)
        else:
            snapshot = Snapshot(source, runtime, runtime_header_sha256=runtime_header_sha256)
            matches = [i for i, n in enumerate(snapshot.ast.nodes)
                       if n.kind == node_kind and n.location.offset == offset]
            require(len(matches) == 1, "AST_POSITION_IDENTITY_UNPROVED")
            if rule_id == "V2-05":
                verify_target_identity(target, runtime)
                local = strategy(snapshot, matches[0], target)
            else:
                local = strategy(snapshot, matches[0])
            variant, details = qualify(LOCAL_RULES[rule_id], snapshot, local, output)
            if snapshot.preprocessing is not None:
                details["preprocessing"] = snapshot.preprocessing
            control = snapshot.data
    except (OSError, ValueError) as exc:
        return {"status": "UNKNOWN", "reason": str(exc)}, None

    rule = LOCAL_RULES[rule_id]
    identity = {"source_sha256": digest(control), "source": str(source), "rule_id": rule_id,
                "offset": offset, "role": role}
    return {"schema": VERSION, "status": "QUALIFIED_BOUNDED_CONFORMANCE",
            "action": identity, "action_id": digest(canonical(identity)), "variant": str(output),
            "variant_sha256": digest(variant), "standard": {
                "constraint": rule.clause, "diagnostic_obligation": "N1570 5.1.1.3",
                "translation_unit_minimum": "at least one diagnostic for a constraint violation",
            }, "project": {"severities": ["error", "fatal error"], "exact_locations": True,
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


def inspect_observation(plan, runtime, variant, process, compiler, driver, *, target=None):
    """Apply the existing strict comparator to one explicitly supplied receipt."""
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
    observation = parse(process, compiler, version, plan["action_id"],
                        sources={plan["variant"]: variant}, rule_set="stage7a-c11-v1")
    comparison = compare(plan["view"], observation)
    require(not (comparison.get("unknown_categories") and comparison["status"] == "NORMAL"),
            "UNKNOWN_CANNOT_MATCH")
    facts = {key: {"expected": value, "proven": True,
                   "exhaustive": key not in {"actual_type", "formal_type", "control_type"},
                   "reference": plan["action_id"]}
             for key, value in plan["content_facts"].items()}
    content_input = {"path": plan["variant"], "source_sha256": plan["variant_sha256"],
                     "targets": plan["view"]["targets"], "facts": facts}
    content = [{"diagnostic_id": d["diagnostic_id"], **review_bound(d, content_input, variant)}
               for d in observation["diagnostics"] if d["severity"] in {"error", "fatal error"}]
    return {"observation": observation, "comparison": comparison,
            "content": content,
            "defect_confirmation": "NOT_REVIEWED", "reward_eligible": False}


def evaluate_observation(plan, runtime, variant, process, compiler, driver, *, target=None):
    """Replay once, then automatically classify a new or archived MR V2 receipt."""
    inspected = inspect_observation(plan, runtime, variant, process, compiler, driver, target=target)
    return {"action_id": plan["action_id"], "compiler": compiler,
            **evaluate(plan["view"], inspected["observation"], inspected["content"])}
