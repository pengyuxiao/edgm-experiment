"""Prepare or execute the approved three-action, six-call C11 pilot."""
import argparse
from pathlib import Path

from audit_mr_v2_native_eligibility import PARTITION, RUNTIME
from validate_mr_v2_method import load, save

from edgm_second.environment import PROJECT, run_process
from edgm_second.mr_v2.integration import FLAGS, canonical, inspect_observation, prepare
from edgm_second.mr_v2.native import require
from edgm_second.source_edit import digest

ARCHIVE = PROJECT / "evidence/mr_v2_finalization"
APPROVAL = "批准这 6 次本地编译"
DRIVERS = ("gcc", "clang")
BUDGET = 6


def check_driver_set(plan):
    require(set(plan["drivers"]) == set(DRIVERS), "PILOT_DRIVER_SET_CHANGED")
    for driver in plan["drivers"].values():
        path = Path(driver["path"])
        require(path.resolve() == path and digest(path.read_bytes()) == driver["sha256"],
                "PILOT_DRIVER_CHANGED")


def evaluate(plan, source, receipt, compiler, driver):
    result = inspect_observation(plan, RUNTIME, source, receipt, compiler, driver)
    observation = result["observation"]
    comparison = result["comparison"]
    valid = comparison["execution_valid"]
    errors = [d for d in observation["diagnostics"] if d["severity"] in {"error", "fatal error"}]
    target = plan["view"]["targets"][0]
    # A recognizable error is sufficient evidence of a diagnostic being emitted.
    # Filtered or unparsed output alone cannot prove absence of a standard diagnostic.
    result["standard_diagnostic"] = (
        "OBSERVED" if valid and errors else "UNKNOWN"
    )
    result["project_dimensions"] = {
        "category": ("MATCH" if any(d["diagnostic_category"] == target["category"] for d in errors)
                     else "DIFFERS" if errors and not comparison.get("unknown_categories") else "UNKNOWN"),
        "location": ("MATCH" if any(edge["location_targets"] for edge in comparison["edges"])
                     else "DIFFERS" if errors and all(d["coordinate_status"] == "EXACT" for d in errors)
                     else "UNKNOWN"),
    } if valid else {"category": "UNKNOWN", "location": "UNKNOWN"}
    return result


def verify_pool(output):
    plan_path = ARCHIVE / "plan.json"
    legal_path = ARCHIVE / "legal_admission.json"
    oracle_path = ARCHIVE / "pre_observation_oracles.json"
    gates = load(ARCHIVE / "prospective_gates.json")
    plan = load(plan_path)
    legal = load(legal_path)
    sealed = load(oracle_path)
    expected_calls = len(sealed["oracles"]) * len(DRIVERS)
    require(expected_calls == BUDGET and len(gates["actions"]) == 3
            and len(plan["cases"]) == len(legal["rows"]) == len(sealed["oracles"])
            and sealed["new_negative_observations"] == 0
            and plan["flags"] == list(FLAGS)
            and legal["plan_sha256"] == digest(plan_path.read_bytes())
            and sealed["admission_sha256"] == digest(legal_path.read_bytes())
            and gates["oracle_sha256"] == digest(oracle_path.read_bytes())
            and plan["partition_sha256"] == digest(PARTITION.read_bytes())
            and plan["runtime_header_sha256"] == digest((RUNTIME / "csmith.h").read_bytes()),
            "PILOT_EVIDENCE_CHAIN_CHANGED")
    check_driver_set(plan)
    rows = []
    for case, previous, record, gate in zip(plan["cases"], legal["rows"], sealed["oracles"],
                                            gates["actions"], strict=True):
        frozen = record["oracle"]
        p0 = Path(case["p0"])
        source = Path(case["source"]).read_bytes()
        require(case == previous["case"] and previous["accepted"]
                and set(previous["observations"]) == set(DRIVERS)
                and case["rule_id"] == "V2-07"
                and case["seed_id"] == record["seed_id"]
                and digest(source) == case["source_sha256"]
                and p0.read_bytes().startswith(source)
                and digest(p0.read_bytes()) == case["p0_sha256"] == frozen["action"]["source_sha256"]
                and str(p0) == frozen["action"]["source"]
                and gate["action_id"] == frozen["action_id"]
                and gate["entry_blockers"] == ["FORMAL_PROTOCOL_NOT_APPROVED"],
                "PILOT_ACTION_OR_LEGAL_CONTROL_CHANGED")
        for compiler in DRIVERS:
            result = previous["observations"][compiler]
            expected = [plan["drivers"][compiler]["path"], *FLAGS, "-I", str(RUNTIME), str(p0)]
            require(result["command"] == expected and result["returncode"] == 0
                    and result["status"] == "ok" and not result["stderr"], "PILOT_LEGAL_CONTROL_INVALID")
        target = output / f'{case["seed_id"]}-P1.c'
        current, data = prepare("V2-07", p0, RUNTIME, frozen["action"]["offset"], target,
                                runtime_header_sha256=plan["runtime_header_sha256"])
        # Only the absolute output filename is relocated for this pilot.
        relocated = canonical(frozen).replace(canonical(frozen["variant"]), canonical(str(target)))
        require(data is not None and canonical(current) == relocated
                and digest(data) == frozen["variant_sha256"], "PILOT_ORACLE_REPLAY_MISMATCH")
        rows.append((current, data))
    require(len({row["action_id"] for row, _ in rows}) == 3, "PILOT_ACTION_DUPLICATE")
    return rows, plan["drivers"], gates["oracle_sha256"]


def run(output, approval, *, replay_only=False):
    require(replay_only or approval == APPROVAL, "EXPLICIT_SIX_CALL_APPROVAL_REQUIRED")
    require(not output.exists(), "PILOT_OUTPUT_ALREADY_EXISTS")
    rows, drivers, seal = verify_pool(output)
    if replay_only:
        print(f"Replayed {len(rows)} frozen actions. No compiler invoked.")
        return
    output.mkdir()
    for oracle, data in rows:
        Path(oracle["variant"]).write_bytes(data)
    save(output / "frozen_pilot.json", {
        "schema": "mr-v2-v207-pilot-v1", "approval": approval, "source_oracle_sha256": seal,
        "origin": "SEED_BOUND_AUGMENTATION", "oracle_rows": [oracle for oracle, _ in rows],
        "driver_set": drivers, "flags": list(FLAGS), "maximum_calls": BUDGET,
        "feedback_eligible": False, "expert_review": "PENDING",
    })
    for oracle, data in rows:
        for compiler in DRIVERS:
            require(digest(Path(oracle["variant"]).read_bytes()) == oracle["variant_sha256"],
                    "PILOT_VARIANT_CHANGED")
            driver = drivers[compiler]
            require(digest(Path(driver["path"]).read_bytes()) == driver["sha256"], "PILOT_DRIVER_CHANGED")
            command = [driver["path"], *FLAGS, "-I", str(RUNTIME), oracle["variant"]]
            receipt = run_process(command, 20)
            stem = f'{Path(oracle["variant"]).stem}-{compiler}'
            save(output / f"{stem}-receipt.json", receipt)
            assessment = evaluate(oracle, data, receipt, compiler, driver)
            save(output / f"{stem}-assessment.json", assessment)
            require(assessment["comparison"]["execution_valid"], "PILOT_INVALID_EXECUTION")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--approval", default="")
    parser.add_argument("--replay-only", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.approval, replay_only=args.replay_only)
