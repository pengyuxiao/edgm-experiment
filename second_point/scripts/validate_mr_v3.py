"""Replay the historical receipts and run only three isolated fixed MR V3 pairs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from edgm_second.environment import run_process
from edgm_second.mr_v2.integration import FLAGS
from edgm_second.mr_v3.quality import archived_claims, judge, prepare_quality
from edgm_second.source_edit import digest
from mr_v2.test_mr_v3 import FIXTURES, RUNTIME, one_plan

PROJECT = Path(__file__).resolve().parents[1]
BASE = PROJECT / "evidence"


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def load(path):
    return json.loads(path.read_bytes())


def coverage(result):
    category, position = result["category"], result["position_outcome"]
    fields = result["modeled_field_results"]
    if (category in {"MATCH", "MISMATCH"} and position in {"MATCH", "POSITION_CONTRACT_DIFFERENCE"}
            and fields and all(row and set(row.values()) <= {"CORRECT", "INCORRECT"} for row in fields)):
        return "COMPLETE"
    if (category in {"MATCH", "MISMATCH"} or position in {"MATCH", "POSITION_CONTRACT_DIFFERENCE"}
            or result["standard_outcome"] == "MINIMUM_DIAGNOSTIC_OBSERVED"
            or result["quality_expectation_differences"]):
        return "PARTIAL"
    return "ABSTAIN"


def counts(rows, policies):
    return {
        "observations": len(rows),
        "position_models": sum(q["positions"]["diagnostic_expectation"]["kind"] != "UNKNOWN" for q in policies),
        "content_models": sum(bool(q["content"]["facts"]) for q in policies),
        "coverage": Counter(coverage(row["evaluation"]) for row in rows),
        **{key: Counter(row["evaluation"][key] for row in rows)
           for key in ("category", "content", "position_outcome", "standard_outcome", "semantic_outcome")},
    }


def historical():
    older = BASE / "mr_v2_integration"
    foundation_path = BASE / "mr_v2_foundation/fixed_regression.json"
    earlier = load(older / "frozen_plan.json")
    foundation = load(foundation_path)
    # These checks also verify that the previous V2 parser and dimensions replay unchanged.
    previous = runpy.run_path(str(PROJECT / "scripts/check_archived_diagnostic_expectations.py"))["mr_coverage"]()
    locations = load(BASE / "mr_v2_position_attribution/replay.json")
    if digest(encode(locations["models"])) != locations["position_models_sha256"]:
        raise ValueError("HISTORICAL_POSITION_MODEL_CHANGED")
    frozen_old = {(row["rule"], row["compiler"]): row for row in previous["rows"]}
    frozen_position = {(row["rule"], row["compiler"]): row["result"]["position_outcome"]
                       for row in locations["rows"]}
    old_coverage = Counter(coverage({
        "category": row["dimensions"]["category"],
        "position_outcome": frozen_position[row["rule"], row["compiler"]],
        "modeled_field_results": row["modeled_field_results"],
        "standard_outcome": row["standard_diagnostic"],
        "quality_expectation_differences": row["dimensions"]["error_fatal_presence"] == "NOT_OBSERVED",
    }) for row in previous["rows"])
    inputs = {}
    for case in foundation["cases"]:
        inputs[case["oracle"]["action"]["rule_id"]] = case["oracle"], case["P0"].encode(), case["P1"].encode()
    for case in earlier["cases"]:
        plan = case["oracle"]
        rule = plan["action"]["rule_id"]
        stored = Path(plan["action"]["source"])
        path = PROJECT.joinpath(*stored.parts[stored.parts.index("second_point") + 1:])
        inputs[rule] = plan, path.read_bytes(), (older / f"{rule}.c").read_bytes()
    policies = {rule: prepare_quality(*arguments) for rule, arguments in inputs.items()}
    rows = []

    def run(rule, compiler, version, receipt):
        plan, _, p1 = inputs[rule]
        result = judge(plan, policies[rule], p1, receipt, compiler, version, claim_reader=archived_claims)
        before = frozen_old.pop((rule, compiler))
        rows.append({"rule": rule, "compiler": compiler, "version": version, "evaluation": result,
                     "previous_dimensions": before["dimensions"], "previous_scope": before["scope"],
                     "previous_position": frozen_position.pop((rule, compiler))})

    for case in foundation["cases"]:
        for compiler, observation in sorted(case["observations"].items()):
            run(case["oracle"]["action"]["rule_id"], compiler, foundation["drivers"][compiler]["version"],
                observation["variant"])
    for observation in load(older / "observations.json"):
        if observation["role"] == "variant":
            compiler = observation["compiler"]
            run(observation["mr"], compiler, earlier["drivers"][compiler]["version"], observation["process"])
    if frozen_old or frozen_position or len(rows) != 48:
        raise ValueError("HISTORICAL_RECEIPT_SET_CHANGED")
    return {"summary": counts(rows, policies.values()), "rows": rows, "policies": policies,
            "previous": {"position_models": sum(m["diagnostic_expectation"]["kind"] != "UNKNOWN"
                                                for m in locations["models"].values()),
                         "content_models": 10, "position": locations["new_positions"],
                         "coverage_with_v1_positions": old_coverage, "dimensions": previous["dimensions"]}}


def fixed_pairs(work, fixtures=FIXTURES):
    baseline_drivers = load(BASE / "mr_v2_integration/frozen_plan.json")["drivers"]
    drivers = {}
    unavailable = {}
    for compiler, driver in baseline_drivers.items():
        path = Path(driver["path"])
        if not path.is_file() or digest(path.read_bytes()) != driver["sha256"]:
            unavailable[compiler] = "ARCHIVED_DRIVER_IDENTITY_UNAVAILABLE"
        else:
            drivers[compiler] = driver
    cases = {}
    for rid, (source, old, new, _) in fixtures.items():
        p0, p1 = (work / f"{rid}-{role}.c" for role in ("P0", "P1"))
        plan, variant = one_plan(rid, p0, p1, source)
        if variant != source.replace(old, new, 1).encode():
            raise ValueError(f"FIXTURE_EDIT_CHANGED:{rid}")
        p1.write_bytes(variant)
        cases[rid] = {"P0": source, "P1": variant.decode(), "plan": plan,
                      "policy": prepare_quality(plan, source.encode(), variant)}
    freeze = {"cases": cases, "drivers": drivers, "flags": FLAGS}
    barrier = work / "precompile.json"
    sealed = encode(freeze)
    barrier.write_bytes(sealed)
    rows, compile_calls = [], 0
    for rule, case in load(barrier)["cases"].items():
        for compiler, driver in sorted(drivers.items()):
            if barrier.read_bytes() != sealed:
                raise ValueError("PRECOMPILE_PLAN_CHANGED")
            plan = case["plan"]
            p0, p1 = Path(plan["action"]["source"]), Path(plan["variant"])
            if (digest(p0.read_bytes()) != plan["action"]["source_sha256"]
                    or digest(p1.read_bytes()) != plan["variant_sha256"]):
                raise ValueError("PRECOMPILE_SOURCE_CHANGED")
            cmd = [driver["path"], *FLAGS, "-I", str(RUNTIME)]
            control = run_process(cmd + [str(p0)], 20)
            compile_calls += 1
            row = {"rule": rule, "compiler": compiler, "version": driver["version"], "control": control}
            if control["returncode"] != 0 or control["status"] != "ok":
                row["blocked"] = "LEGAL_CONTROL_NOT_ACCEPTED"
            else:
                variant = run_process(cmd + [str(p1)], 20)
                compile_calls += 1
                row.update(variant=variant, evaluation=judge(plan, case["policy"], p1.read_bytes(), variant,
                                                             compiler, driver["version"], claim_reader=archived_claims))
            rows.append(row)
    valid = [r for r in rows if "evaluation" in r]
    return {"precompile_sha256": digest(sealed), "frozen": freeze, "new_compiler_calls": compile_calls,
            "unavailable_drivers": unavailable, "summary": counts(valid, [c["policy"] for c in cases.values()]),
            "rows": rows}


def replay_fixed(saved):
    """Re-evaluate authentic receipts without changing the frozen plans or recompiling."""
    frozen = saved["frozen"]
    if digest(encode(frozen)) != saved["precompile_sha256"]:
        raise ValueError("PRECOMPILE_PLAN_CHANGED")
    rows = []
    for row in saved["rows"]:
        if "variant" not in row:
            rows.append(row)
            continue
        case = frozen["cases"][row["rule"]]
        plan, p1 = case["plan"], case["P1"].encode()
        if row["variant"]["command"][-1] != plan["variant"]:
            raise ValueError("FIXED_RECEIPT_SOURCE_CHANGED")
        rows.append({**row, "evaluation": judge(plan, case["policy"], p1,
                                                row["variant"], row["compiler"], row["version"], claim_reader=archived_claims)})
    return {**saved, "rows": rows,
            "summary": counts([row for row in rows if "evaluation" in row],
                              [case["policy"] for case in frozen["cases"].values()])}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence", type=Path)
    cli.add_argument("--replay-fixed", type=Path)
    args = cli.parse_args()
    with args.evidence.open("xb") as stream, TemporaryDirectory(prefix="mr-v3-fixed-") as path:
        fixed = (replay_fixed(load(args.replay_fixed)["fixed_pairs"]) if args.replay_fixed
                 else fixed_pairs(Path(path)))
        stream.write(encode({"schema": "mr-v3-bounded-validation-v1", "historical": historical(),
                             "fixed_pairs": fixed, "independent_accuracy": None,
                             "confirmed_new_defects": 0}))
