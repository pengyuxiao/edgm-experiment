"""Prepare bounded MR V2 research evidence. Compile only three legal controls."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import runpy
from statistics import mean
from types import SimpleNamespace

from audit_mr_v2_native_eligibility import PARTITION, RUNTIME, structural_sites
from replay_mr_v2_eligibility_evidence import accepted
from validate_mr_v2_method import load, review_native, save

from edgm_second.aggregate_analysis import K
from edgm_second.environment import PROJECT, inspect_environment, load_config, run_process
from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Purpose, Review, assess_phases
from edgm_second.mr_v2.frozen_features import FIELDS, SCHEMA, encode_archive
from edgm_second.mr_v2.integration import FLAGS, canonical, prepare, verify
from edgm_second.mr_v2.legal_augmentation import augment_bound_assertion
from edgm_second.mr_v2.native import Snapshot, require
from edgm_second.mr_v2.simulation import POLICIES, hidden_outcomes, pool, run
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"
ARCHIVE = BASE / "stage9a5"
METHOD = BASE / "mr_v2_method"
ELIGIBILITY = BASE / "mr_v2_native_eligibility"
HEADER = RUNTIME / "csmith.h"
SEEDS = (1101, 1102, 1103, 1104, 1105)
SCENARIOS = ("reversed_prior", "interaction_only")


def freeze(out):
    partition = load(PARTITION)["groups"]["engineering"]
    env = inspect_environment(load_config())
    require(env["ready"], "EXPECTED_TOOLCHAIN_UNAVAILABLE")
    drivers = {k: {"path": v["path"], "version": v["expected_version"],
                  "sha256": digest(Path(v["path"]).read_bytes()), "version_receipt": v["version_check"]}
               for k, v in env["compilers"].items()}
    out.mkdir()
    cases = []
    for entry in partition[:3]:
        item = augment_bound_assertion(entry["source"], RUNTIME, entry["sha256"])
        path = out / f'{entry["seed_id"]}-legal-P0.c'
        with path.open("xb") as stream:
            stream.write(item.data)
        cases.append({**item.evidence, "seed_id": entry["seed_id"], "p0": str(path)})
    plan = {"schema": "mr-v2-finalization-v1", "flags": list(FLAGS), "drivers": drivers,
            "partition_sha256": digest(PARTITION.read_bytes()), "runtime_header_sha256": digest(HEADER.read_bytes()),
            "libclang": env["libclang"], "cases": cases, "negative_compiler_calls_authorized": False}
    save(out / "plan.json", plan)


def admit(out):
    frozen = out / "plan.json"
    plan = load(frozen)
    require(plan["partition_sha256"] == digest(PARTITION.read_bytes()) and
            plan["runtime_header_sha256"] == digest(HEADER.read_bytes()) and plan["flags"] == list(FLAGS),
            "PLAN_IDENTITY_CHANGED")
    entries = load(PARTITION)["groups"]["engineering"][:3]
    drivers = plan["drivers"]
    require(set(drivers) == {"gcc", "clang"} and
            all(digest(Path(v["path"]).read_bytes()) == v["sha256"] for v in drivers.values()),
            "FROZEN_DRIVERS_CHANGED")
    rows = []
    for c, e in zip(plan["cases"], entries, strict=True):
        p0 = Path(c["p0"])
        data = p0.read_bytes()
        original = Path(e["source"]).read_bytes()
        require(c["rule_id"] == "V2-07" and c["seed_id"] == e["seed_id"] and c["source"] == e["source"]
                and p0 == out / f'{e["seed_id"]}-legal-P0.c'
                and digest(original) == c["source_sha256"] == e["sha256"]
                and data.startswith(original) and digest(data) == c["p0_sha256"], "LEGAL_SOURCE_DRIFT")
        receipts = {k: run_process([v["path"], *FLAGS, "-I", RUNTIME, p0], 20)
                    for k, v in drivers.items()}
        rows.append({"case": c, "observations": receipts, "accepted": accepted(receipts)})
    receipt_path = out / "legal_admission.json"
    save(receipt_path, {"plan_sha256": digest(frozen.read_bytes()), "calls": len(rows)*len(drivers), "rows": rows})
    require(all(r["accepted"] for r in rows), "ONE_OR_MORE_LEGAL_CONTROLS_REJECTED")
    oracles = []
    for r in rows:
        c = r["case"]
        source = Path(c["source"])
        original = source.read_bytes()
        p1 = out / f'{c["seed_id"]}-unmaterialized.c'
        oracle, variant = prepare("V2-07", c["p0"], RUNTIME, c["new_relation_offset"], p1,
                                 runtime_header_sha256=plan["runtime_header_sha256"])
        require(variant is not None and verify(oracle, RUNTIME, variant), "INDEPENDENT_REPLAY_FAILED")
        identity = oracle["bindings"]["sizeof_operand_declaration"]
        original_fact = c["source_declaration"]
        require(identity["offset"] == original_fact["offset"] and variant.startswith(original)
                and all(edit["start"] >= len(original) for edit in oracle["edits"])
                and not p1.exists(), "SEED_BINDING_OR_IMPACT_SCOPE_UNPROVED")
        oracles.append({"seed_id": c["seed_id"], "oracle": oracle,
                        "bounded_impact": "ORIGINAL_PREFIX_BYTE_IDENTICAL_AND_SOLE_ASSERTION_USE",
                        "original_declaration": original_fact})
    proofs = out / "pre_observation_oracles.json"
    save(proofs, {"admission_sha256": digest(receipt_path.read_bytes()), "oracles": oracles,
                 "new_negative_observations": 0})
    save(out / "prospective_gates.json", {
        "oracle_sha256": digest(proofs.read_bytes()),
        "actions": [assess_phases(ActionEvidence("V2-07", row["oracle"]["action_id"],
            Origin.STRUCTURE_AUGMENTED, preconditions=True, ast_identity=True, source_edit=True,
            standard_constraint=True, frozen_before_observation=True, independently_replayed=True,
            legal_control_accepted=True), purpose=Purpose.PROSPECTIVE, impact_scope_verified=True)
            for row in oracles],
        "subtype": "SEED_BOUND_AUGMENTATION",
    })


def unresolved_shapes():
    # Inspect structure beyond the old first-failure codes within exactly the old six-source sample.
    method = load(METHOD / "plan.json")
    previous = load(METHOD / "native_header_probes.json")["per_seed"]
    prior = {x["seed"]: x for x in previous}
    result = []
    for e in method["inputs"]:
        s = Snapshot(e["source"], RUNTIME, runtime_header_sha256=method["runtime_header_sha256"])
        require(digest(s.data) == e["sha256"], "NATIVE_SOURCE_CHANGED")
        q = SimpleNamespace(ast=s.ast, graph=s.aggregates.queries.graph)
        sites = structural_sites(q)
        a = s.ast
        classes = defaultdict(Counter)
        for i in sites["V2-02"]:
            parent = a.above(i)[1]
            classes["V2-02"][a.nodes[parent].kind.name if parent is not None else "NO_PARENT"] += 1
        for i in sites["V2-03"]:
            classes["V2-03"][str(len(tuple(a.nodes[i].get_arguments())))] += 1
        for i in sites["V2-04"]:
            pair = "/".join(a.nodes[a.peel(j)].kind.name for j in a.children[i])
            classes["V2-04"][pair] += 1
        for i in sites["V2-05"]:
            classes["V2-05"][a.nodes[i].type.get_canonical().kind.name] += 1
        for rule in ("V2-02", "V2-03", "V2-04", "V2-05"):
            require(sum(classes[rule].values()) == prior[e["seed_id"]]["rules"][rule]["sites_examined"],
                    "STRUCTURAL_DENOMINATOR_CHANGED")
        result.append({"seed": e["seed_id"], "structure_breakdown": dict(classes),
                       "historical_first_refusals": {k: v["refusals"] for k,v in prior[e["seed_id"]]["rules"].items()}})
    return result


def audit(out):
    selection = load(ARCHIVE / "selection.json")["actions"]
    audits = review_native({"historic_review_ids": [a["id"] for a in selection]})
    by_id = {row["id"]: row for row in audits}
    encoded = []
    gates = []
    for action in selection:
        path = ARCHIVE / "actions" / action["id"]
        seal = load(path / "barrier.json")
        witness = load(path / "Oracle.json", seal["oracle_sha256"])
        feature = encode_archive(action, witness)
        row = by_id[action["id"]]
        phase = assess_phases(ActionEvidence("V2-01", action["id"], Origin.NATIVE,
            preconditions=True, ast_identity=True, source_edit=True, standard_constraint=True,
            frozen_before_observation=True, independently_replayed=True, legal_control_accepted=True,
            diagnostics=Review(row["formal_gate"]["diagnostic_review"])), purpose=Purpose.HISTORICAL_REPLAY)
        gates.append(phase)
        encoded.append(feature)
    # Registered historical actions only. No receipt outcome is read by the selector or supplied to observe().
    learner = LinUCB(1101, {r["action_id"]: r["vector"] for r in encoded},
                     {"schema_version": SCHEMA, "dimension": len(FIELDS)}, "archive-projection-readonly",
                     evidence_kind=SYNTHETIC)
    chosen = learner.choose([SimpleNamespace(**x) for x in encoded])
    save(out / "native_review_and_features.json", {
        "action_count": len(audits), "source_count": len({r["seed_id"] for r in encoded}),
        "records": audits, "archive_gates": gates, "feature_schema": list(FIELDS), "feature_rows": encoded,
        "distinct_vectors": len({tuple(r["vector"]) for r in encoded}), "isolated_choice": chosen.action_id,
        "model_update_count": learner.model.update_count, "production_feedback_consumed": 0,
    })
    save(out / "native_shape_detail.json", {"seeds": 6, "scope": "ORIGINAL_ENGINEERING_SAMPLE",
                                           "per_seed": unresolved_shapes()})


def stress(out):
    ts = runpy.run_path(str(PROJECT.parent / "scripts/52_ts_state.py"))
    rows = pool()
    ablated = [{**r, "features": r["features"][:1] + r["features"][3:]} for r in rows]
    results = []
    grouped = defaultdict(list)
    for scenario in SCENARIOS:
        for seed in SEEDS:
            outcomes = hidden_outcomes(rows, scenario, seed)
            for label in (*POLICIES, "linucb-mr-only"):
                method = "linucb" if label == "linucb-mr-only" else label
                result = run(method, ablated if label == "linucb-mr-only" else rows, outcomes,
                             budget=24, seed=seed, scenario=scenario, ts=ts)
                grouped[scenario, label].append(result["simulated_score"])
                results.append({"scenario": scenario, "seed": seed, "policy": label,
                                "score": result["simulated_score"],
                                "contexts": result["distinct_contexts"], "final_state_sha256": digest(canonical(result["final_state"])),
                                "outcomes_sha256": digest(canonical(outcomes)),
                                "selection_sha256": digest(canonical(result["trace"]))})
    save(out / "simulation_stress.json", {
        "schema": "mr-v2-stress-simulation-v2", "evidence": SYNTHETIC,
        "pool_sha256": digest(canonical(rows)), "scenarios": SCENARIOS, "seeds": SEEDS, "budget": 24,
        "summary": {f"{s}/{p}": {"mean": mean(vals), "runs": vals} for (s, p), vals in grouped.items()},
        "runs": results, "real_rewards": 0, "real_llm_calls": 0,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "admit", "audit", "stress"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    {"freeze": freeze, "admit": admit, "audit": audit, "stress": stress}[args.stage](args.directory.resolve())
