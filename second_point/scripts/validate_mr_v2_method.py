"""Bounded engineering audit and legal-only augmentation admission."""
import argparse
from collections import Counter
from pathlib import Path
from platform import platform
from types import SimpleNamespace
import json

from audit_mr_v2_native_eligibility import PARTITION, RUNTIME, structural_sites
from replay_mr_v2_eligibility_evidence import accepted
from edgm_second.active_enrichment import apply_edits
from edgm_second.environment import PROJECT, inspect_environment, load_config, run_process
from edgm_second.mr05_edit_validation import map_offset
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, assess
from edgm_second.mr_v2.integration import FLAGS, prepare, verify, verify_target_identity
from edgm_second.mr_v2.legal_augmentation import augment
from edgm_second.mr_v2.native import Snapshot, qualify
from edgm_second.mr_v2.position_attribution import sizeof_operand_model
from edgm_second.mr_v2.registry import LOCAL_RULES, SOURCE_RULES
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"
HISTORY = BASE / "stage9a5"
OLD = BASE / "mr_v2_native_eligibility"
RULES = ("V2-06", "V2-07", "V2-08")
HEADER = RUNTIME / "csmith.h"


def load(path, sha=None):
    data = path.read_bytes()
    if sha is not None and digest(data) != sha:
        raise ValueError(f"Changed artifact: {path}")
    return json.loads(data)


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")


def freeze(out):
    env = inspect_environment(load_config())
    if not env["ready"]:
        raise ValueError("EXPECTED_TOOLCHAIN_UNAVAILABLE")
    inputs = load(PARTITION)["groups"]["engineering"][:6]
    historic = load(HISTORY / "selection.json")
    # Use plan order; the selection itself occurred in the historical stage.
    review = historic["actions"][:3]
    prepared = []
    for rule in RULES:
        seed = inputs[0]
        case = augment(rule, seed["source"], RUNTIME, seed["sha256"])
        path = out / f"{rule}-legal-P0.c"
        with path.open("xb") as f:
            f.write(case.data)
        prepared.append({"artifact": str(path), **case.evidence})
    drivers = {k: {**v, "sha256": digest(Path(v["path"]).read_bytes())}
               for k, v in env["compilers"].items()}
    save(out / "plan.json", {"schema": "mr-v2-method-validation-v1", "mode": "BOUNDED_CONFORMANCE_AND_LEGAL_ONLY",
                            "flags": list(FLAGS), "partition_sha256": digest(PARTITION.read_bytes()),
                            "runtime": str(RUNTIME), "runtime_header_sha256": digest(HEADER.read_bytes()),
                            "libclang": env["libclang"], "drivers": drivers, "inputs": inputs,
                            "legal_augmentations": prepared, "historic_review_ids": [x["id"] for x in review]})


def header_probes(plan, out, model):
    result = []
    for seed in plan["inputs"]:
        source = Path(seed["source"])
        s = Snapshot(source, RUNTIME, runtime_header_sha256=plan["runtime_header_sha256"])
        if digest(s.data) != seed["sha256"]:
            raise ValueError("ENGINEERING_SOURCE_CHANGED")
        adapter = SimpleNamespace(ast=s.ast, graph=s.aggregates.queries.graph)
        candidates = structural_sites(adapter)
        groups = {}
        for rule in ("V2-02", "V2-03", "V2-04", "V2-05"):
            callback = SOURCE_RULES[rule][2]
            reasons, admitted = Counter(), []
            for node in sorted(candidates[rule]):
                try:
                    if rule == "V2-05":
                        edit = callback(s, node, model)
                    else:
                        edit = callback(s, node)
                    variant, payload = qualify(LOCAL_RULES[rule], s, edit, out / "unmaterialized.c")
                except ValueError as e:
                    # Destructure errors denote shapes that fail the conservative exact matcher.
                    reason = str(e)
                    if "unpack" in reason:
                        reason = "NODE_ARITY_OUTSIDE_SUBSET"
                    reasons[reason] += 1
                else:
                    admitted.append({"offset": s.ast.nodes[node].location.offset, "p1_sha256": digest(variant),
                                     "target_count": len(payload["view"]["targets"])})
            groups[rule] = {"sites_examined": len(candidates[rule]), "locally_qualified": admitted,
                            "refusals": reasons}
        result.append({"seed": seed["seed_id"], "source_sha256": seed["sha256"],
                       "preprocessing": s.preprocessing, "rules": groups})
    return result


def review_native(plan):
    """Recheck source parts relevant to impact, without reopening the old batch."""
    assessment = load(OLD / "action_assessments.json")
    prior = {a["action_id"]: a for a in assessment["actions"] if a["origin"] == "NATIVE"}
    chosen = set(plan["historic_review_ids"])
    selection = {a["id"]: a for a in load(HISTORY / "selection.json")["actions"] if a["id"] in chosen}
    rows = []
    for ident in plan["historic_review_ids"]:
        action = selection[ident]
        archive = HISTORY / "actions" / ident
        seal = load(archive / "barrier.json")
        proof = load(archive / "Oracle.json", seal["oracle_sha256"])
        p0 = Path(action["source"]).read_bytes()
        p1 = (archive / "P1.c").read_bytes()
        reproduced, mapping = apply_edits(p0, proof["edits"])
        if not (digest(p0) == seal["p0_sha256"] and digest(p1) == seal["p1_sha256"]
                and reproduced == p1 and mapping == proof["mapping"]):
            raise ValueError("HISTORIC_SOURCE_MAPPING_DRIFT")
        declaration = action["declaration_range"]
        if not all(declaration[0] <= p["start"] < p["end"] <= declaration[1] for p in proof["edits"]):
            raise ValueError("NONDECLARATION_EDIT")
        spans = []
        for path, target in zip(proof["proof"]["paths"], proof["targets"], strict=True):
            atom = path[-1]
            a, b = atom["site"]["range"]
            x, y = map_offset(mapping, a), map_offset(mapping, b-1) + 1
            if p0[a:b] != p1[x:y] or target["expression"] != {"start_offset": x, "end_offset": y} \
                    or atom["hypothetical"]["status"] != "INVALID":
                raise ValueError("HISTORIC_TARGET_TRANSITION_DRIFT")
            spans.append({"legal_use": [a, b], "variant_use": [x, y], "consumer": atom["context"],
                          "rule": target["clause"], "anchor_roles": [t["role"] for t in target["anchors"]]})
        rows.append({"id": ident, "source": action["source"], "source_sha256": action["sha256"],
                     "archive": str(archive.relative_to(PROJECT.parent)), "declaration": declaration,
                     "edits": proof["edits"], "local_checks": "PASSED",
                     "targets": spans, "formal_gate": prior[ident],
                     "awaiting": ["independent impact review of parent and external constraints",
                                  "independent diagnostic judgement", "formal protocol approval"]})
    return rows


def validate(out):
    plan_bytes = (out / "plan.json").read_bytes()
    plan = json.loads(plan_bytes)
    if plan["flags"] != list(FLAGS) or plan["partition_sha256"] != digest(PARTITION.read_bytes()) \
            or plan["runtime_header_sha256"] != digest(HEADER.read_bytes()):
        raise ValueError("METHOD_PLAN_IDENTITY_MISMATCH")
    drives = plan["drivers"]
    if any(digest(Path(v["path"]).read_bytes()) != v["sha256"] for v in drives.values()):
        raise ValueError("FROZEN_DRIVER_DRIFT")
    raw_model = load(BASE / "stage9c/target_profile.json")
    identity = raw_model["identity"]
    model = {"profile": raw_model["profile"], "bound_identity": identity,
             "current_identity": {**identity, "platform": platform()}}
    verify_target_identity(model, RUNTIME)
    native = header_probes(plan, out, model)
    reviews = review_native(plan)
    save(out / "native_header_probes.json", {"source_origin": "NATIVE", "seeds": len(native), "per_seed": native,
                                            "historic_impact_review": reviews, "new_compiler_calls": 0})
    admission = []
    for case in plan["legal_augmentations"]:
        p0 = Path(case["artifact"])
        data = p0.read_bytes()
        prefix = Path(case["source"]).read_bytes()
        if digest(prefix) != case["source_sha256"] or data[:len(prefix)] != prefix \
                or digest(data) != case["p0_sha256"]:
            raise ValueError("AUGMENTED_SOURCE_IDENTITY_MISMATCH")
        receipts = {k: run_process([v["path"], *FLAGS, "-I", RUNTIME, p0], 20) for k, v in drives.items()}
        admission.append({"case": case, "receipts": receipts, "passed": accepted(receipts)})
    save(out / "legal_admission.json", {"plan_sha256": digest(plan_bytes), "observations": admission})
    results = []
    for row in admission:
        case = row["case"]
        rule, offset = case["rule_id"], case["new_relation_offset"]
        p1 = out / (rule + "-unmaterialized-P1.c")
        if not row["passed"]:
            results.append({"case": case, "status": "LEGAL_ADMISSION_FAILED"})
            continue
        oracle, variant = prepare(rule, case["artifact"], RUNTIME, offset, p1,
                                  runtime_header_sha256=plan["runtime_header_sha256"])
        if variant is None:
            results.append({"case": case, "status": "UNKNOWN", "reason": oracle["reason"]})
            continue
        if not verify(oracle, RUNTIME, variant):
            raise ValueError("LOCAL_AUGMENTED_ORACLE_REPLAY_FAILED")
        result = {"case": case, "status": "STATIC_ORACLE_REPLAYED", "oracle": oracle,
                  "qualification": assess(ActionEvidence(rule, oracle["action_id"], Origin.STRUCTURE_AUGMENTED,
                      preconditions=True, ast_identity=True, source_edit=True, standard_constraint=True,
                      independently_replayed=True, legal_control_accepted=True))}
        if rule == "V2-06":
            result["position_shadow"] = sizeof_operand_model(oracle, RUNTIME, variant)
        results.append(result)
    if (out / "plan.json").read_bytes() != plan_bytes:
        raise ValueError("FROZEN_PLAN_CHANGED")
    save(out / "augmentation_results.json", {
        "source_origin": "STRUCTURE_AUGMENTED", "P0_compiler_calls": sum(len(x["receipts"]) for x in admission),
        "P1_compiler_calls": 0, "zero_new_confirmed_defects": True, "results": results,
    })


def seal(out):
    """Replay the persisted legal admission and independent P1 plan only."""
    frozen = out / "plan.json"
    planned = load(frozen)
    admission_path = out / "legal_admission.json"
    admission = load(admission_path)
    if admission["plan_sha256"] != digest(frozen.read_bytes()):
        raise ValueError("LEGAL_ADMISSION_PLAN_MISMATCH")
    results_path = out / "augmentation_results.json"
    results = load(results_path)
    rows = []
    for result, admitted, expected in zip(results["results"], admission["observations"],
                                          planned["legal_augmentations"], strict=True):
        case = result["case"]
        if case != admitted["case"] or case != expected or not accepted(admitted["receipts"]):
            raise ValueError("LEGAL_ADMISSION_EVIDENCE_MISMATCH")
        p0 = Path(case["artifact"])
        if digest(p0.read_bytes()) != case["p0_sha256"]:
            raise ValueError("LEGAL_ARTIFACT_DRIFT")
        oracle = result["oracle"]
        current, variant = prepare(case["rule_id"], p0, RUNTIME, case["new_relation_offset"], oracle["variant"],
                                   runtime_header_sha256=planned["runtime_header_sha256"])
        if (current.get("variant_sha256") != oracle["variant_sha256"]
                or not verify(oracle, RUNTIME, variant) or Path(oracle["variant"]).exists()):
            raise ValueError("INDEPENDENT_ORACLE_SEAL_FAILED")
        rows.append({"rule_id": case["rule_id"], "p0_sha256": case["p0_sha256"],
                     "predicted_p1_sha256": oracle["variant_sha256"], "oracle_replayed": True})
    save(out / "oracle_seal.json", {"plan_sha256": digest(frozen.read_bytes()),
                                   "legal_admission_sha256": digest(admission_path.read_bytes()),
                                   "augmented_oracles_sha256": digest(results_path.read_bytes()),
                                   "P1_materialized_or_observed": False, "sealed_actions": rows})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "validate", "seal"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    {"freeze": freeze, "validate": validate, "seal": seal}[args.stage](args.directory.resolve())
