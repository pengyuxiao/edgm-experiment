"""Run only eight preselected standard conformance pairs, in two explicit steps."""
import argparse
from collections import Counter
from pathlib import Path
import json

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_parser import parse
from edgm_second.environment import PROJECT, inspect_environment, load_config, run_process
from edgm_second.mr_v2.decision_context import context_packet
from edgm_second.mr_v2.integration import FLAGS, inspect_observation, prepare, verify
from edgm_second.source_edit import digest

ARCHIVE = PROJECT / "evidence/stage9c"
MODEL = ARCHIVE / "target_profile.json"
CASES = (
    ("V2-01", "MR05", 16), ("V2-02", "MR04", 39), ("V2-03", "MR07", 151),
    ("V2-04", "MR03", 82), ("V2-05", "MR35", 23), ("V2-06", "MR37", 63),
    ("V2-07", "MR31", 18), ("V2-08", "MR22", 19),
)


def save(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def checked(path, sha):
    data = Path(path).read_bytes()
    if digest(data) != sha:
        raise ValueError(f"Frozen input changed: {path}")
    return data


def width_model(data, environment):
    model = json.loads(data)
    identity = model["identity"]
    observed = {"flags": list(FLAGS), "runtime": environment["runtime"]["path"],
                "platform": environment["platform"], "files": identity["files"]}
    return {"profile": model["profile"], "bound_identity": identity, "current_identity": observed}


def freeze(directory):
    directory.mkdir()
    env = inspect_environment(load_config())
    if not env["ready"]:
        raise ValueError("Existing calibrated environment is unavailable")
    runtime = Path(env["runtime"]["path"])
    model_data = MODEL.read_bytes()
    target = width_model(model_data, env)
    drivers = {key: {"path": entry["path"], "version": entry["expected_version"],
                     "sha256": digest(Path(entry["path"]).read_bytes()),
                     "version_receipt": entry["version_check"]}
               for key, entry in env["compilers"].items()}
    archive_bytes = (ARCHIVE / "frozen_plan.json").read_bytes()
    archived = {row["mr"]: row["control"] for row in json.loads(archive_bytes)["cases"]}
    cases = []
    for rule, previous, offset in CASES:
        control = Path(archived[previous]["path"])
        checked(control, archived[previous]["sha256"])
        variant = directory / f"{rule}.c"
        oracle, data = prepare(rule, control, runtime, offset, variant, target=target)
        if data is None:
            raise ValueError((rule, oracle))
        with variant.open("xb") as stream:
            stream.write(data)
        cases.append({"oracle": oracle, "context": context_packet(oracle)})
    save(directory / "frozen_plan.json", {"scope": "BOUNDED_C11_CONFORMANCE_ONLY", "cases": cases,
         "flags": list(FLAGS), "runtime": str(runtime), "runtime_sha256": digest((runtime/"csmith.h").read_bytes()),
         "target_profile_sha256": digest(model_data), "archive_plan_sha256": digest(archive_bytes),
         "platform": env["platform"], "libclang": env["libclang"], "drivers": drivers})


def observe(directory):
    plan_path = directory / "frozen_plan.json"
    frozen = plan_path.read_bytes()
    plan = json.loads(frozen)
    runtime = Path(plan["runtime"])
    checked(runtime / "csmith.h", plan["runtime_sha256"])
    archive_bytes = checked(ARCHIVE / "frozen_plan.json", plan["archive_plan_sha256"])
    archived = {row["mr"]: row["control"] for row in json.loads(archive_bytes)["cases"]}
    if plan["flags"] != list(FLAGS):
        raise ValueError("Changed validation compiler flags")
    target = width_model(checked(MODEL, plan["target_profile_sha256"]),
                         {"runtime": {"path": str(runtime)}, "platform": plan["platform"]})
    for d in plan["drivers"].values():
        checked(d["path"], d["sha256"])
    for case, (rule, previous, offset) in zip(plan["cases"], CASES, strict=True):
        oracle = case["oracle"]
        action = oracle["action"]
        original = archived[previous]
        if ((action["rule_id"], action["offset"], action["source"], action["source_sha256"])
                != (rule, offset, original["path"], original["sha256"])
                or oracle["variant"] != str(directory / f"{rule}.c")):
            raise ValueError("Changed validation scope")
        data = checked(oracle["variant"], oracle["variant_sha256"])
        if not verify(oracle, runtime, data, target=target):
            raise ValueError("Changed Oracle or output")
    save(directory / "pre_execution.json", {"frozen_plan_sha256": digest(frozen), "all_cases_replayed": True,
                                            "case_count": len(CASES), "reward_eligible": False})
    receipts = []
    for case in plan["cases"]:
        oracle = case["oracle"]
        src = oracle["action"]["source"]
        p0 = checked(src, oracle["action"]["source_sha256"])
        p1 = checked(oracle["variant"], oracle["variant_sha256"])
        for compiler, driver in plan["drivers"].items():
            control = run_process([driver["path"], *FLAGS, "-I", runtime, src], 20)
            observed = parse(control, compiler, driver["version"], "legal control", {src: p0},
                             rule_set="stage7a-c11-v1")
            verdict = compare({"category": None, "targets": []}, observed)
            if control["returncode"] != 0 or verdict["status"] != "NORMAL":
                save(directory / "failed_control.json", {"process": control, "comparison": verdict})
                raise ValueError("LEGAL_CONTROL_DID_NOT_PASS")
            receipts.append({"mr": oracle["action"]["rule_id"], "role": "control",
                             "compiler": compiler, "process": control, "comparison": verdict})
            process = run_process([driver["path"], *FLAGS, "-I", runtime, oracle["variant"]], 20)
            result = inspect_observation(oracle, runtime, p1, process, compiler, driver, target=target)
            receipts.append({"mr": oracle["action"]["rule_id"], "role": "variant", "compiler": compiler,
                             "process": process, **result})
    checked(plan_path, digest(frozen))
    save(directory / "observations.json", receipts)
    save(directory / "summary.json", {"conformance_compiler_calls": len(receipts),
         "strict": Counter(r["role"] + ":" + r["comparison"]["status"] for r in receipts),
         "content": Counter(c["status"] for r in receipts for c in r.get("content", [])),
         "formal_execution_eligible": 0, "new_confirmed_defects": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["freeze", "observe"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    {"freeze": freeze, "observe": observe}[args.stage](args.directory.resolve())
