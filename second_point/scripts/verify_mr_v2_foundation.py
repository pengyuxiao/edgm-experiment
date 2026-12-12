"""Compile only the 16 fixed MR V2 foundation pairs in a fresh local directory."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.environment import run_process
from edgm_second.mr_v2.integration import FLAGS, evaluate_observation, verify
from edgm_second.mr_v2.rule_cli import EVIDENCE, RUNTIME, load_json
from edgm_second.source_edit import digest
from mr_v2.foundation_fixtures import CASES, fixture_plans, source_for


def save(path, document):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def run(output, directory):
    if output.exists():
        raise ValueError("RESULT_FILE_ALREADY_EXISTS")
    drivers = load_json(EVIDENCE / "frozen_plan.json")["drivers"]
    for driver in drivers.values():
        if digest(Path(driver["path"]).read_bytes()) != driver["sha256"]:
            raise ValueError("FROZEN_DRIVER_CHANGED")
    cases = []
    for number, case in CASES.items():
        source = directory / f"V2-{number:02}-P0.c"
        variant = directory / f"V2-{number:02}-P1.c"
        original = source_for(number)
        source.write_bytes(original.encode())
        prepared = [(plan, data) for plan, data in fixture_plans(number, source, variant)
                    if data is not None]
        plan, transformed = prepared[0] if len(prepared) == 1 else (None, None)
        if (not plan or transformed.decode() != original.replace(case.original, case.replacement, 1)
                or plan["view"]["category"] != case.category or not verify(plan, RUNTIME, transformed)):
            raise ValueError(f"FIXTURE_PLAN_UNPROVED:V2-{number:02}")
        variant.write_bytes(transformed)
        cases.append({"oracle": plan, "P0": original, "P1": transformed.decode()})
    # Freeze every planned P1 and oracle in one record before starting either driver.
    barrier = directory / "precompile.json"
    save(barrier, {"cases": cases, "flags": list(FLAGS), "drivers": drivers})
    frozen_sha = digest(barrier.read_bytes())
    rows = []
    for case in load_json(barrier)["cases"]:
        plan = case["oracle"]
        rows.append({**case, "observations": {}})
        for compiler, driver in sorted(drivers.items()):
            command = [driver["path"], *FLAGS, "-I", str(RUNTIME)]
            p0, p1 = plan["action"]["source"], plan["variant"]
            if (digest(Path(p0).read_bytes()) != plan["action"]["source_sha256"]
                    or digest(Path(p1).read_bytes()) != plan["variant_sha256"]):
                raise ValueError("FROZEN_SOURCE_BYTES_CHANGED")
            legal = run_process(command + [p0], 20)
            if legal["returncode"] != 0 or legal["status"] != "ok" or legal["stderr"]:
                raise ValueError(f'{plan["action"]["rule_id"]}:{compiler}:LEGAL_CONTROL_FAILED')
            receipt = run_process(command + [p1], 20)
            result = evaluate_observation(plan, RUNTIME, case["P1"].encode(), receipt, compiler, driver)
            rows[-1]["observations"][compiler] = {"legal": legal, "variant": receipt, "evaluation": result}
    if digest(barrier.read_bytes()) != frozen_sha:
        raise ValueError("PRECOMPILE_BARRIER_CHANGED")
    counts = Counter(o["evaluation"]["status"] for row in rows for o in row["observations"].values())
    save(output, {"schema": "mr-v2-foundation-fixed-v1", "flags": list(FLAGS), "drivers": drivers,
                  "precompile_sha256": frozen_sha, "total_compiler_calls": 2 * sum(
                      len(row["observations"]) for row in rows),
                  "negative_evaluation_statuses": counts, "cases": rows,
                  "confirmed_defects": 0, "production_feedback_events": 0})
    print(dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="mr-v2-foundation-") as work:
        run(args.output.resolve(), Path(work))
