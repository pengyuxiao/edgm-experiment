"""Replay only the frozen diagnostic calibration panel."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

from edgm_second.clang23_calibration import evaluate_receipt
from edgm_second.environment import EDGM, inspect_environment, load_config, run_process


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output")
    raw_plan = args.plan.read_bytes()
    plan = json.loads(raw_plan)
    if plan["schema"] != "fixed-clang23-calibration-v1":
        raise ValueError("invalid calibration manifest")
    source_pack = (EDGM / plan["archive"]).read_bytes()
    published_path = EDGM / plan["archived_23_1_8_receipt"]
    published = published_path.read_bytes()
    if sha(source_pack) != plan["archive_sha256"] or sha(published) != plan["archived_23_1_8_sha256"]:
        raise ValueError("evidence hash drift")
    archive = json.loads(gzip.decompress(source_pack))
    historical = json.loads(published)
    config = load_config()
    env = inspect_environment(config)
    driver = env["compilers"]["clang"]
    if (not env["ready"] or config["expected_versions"] != {"gcc": "15.1.0", "clang": "23.1.8"}
            or driver["expected_build"] != historical["compilers"]["23"]["commit"]):
        raise ValueError("formal compiler identity mismatch")
    local, archived = [], []
    with tempfile.TemporaryDirectory(prefix="edgm-fixed-clang23-") as temp:
        for case in plan["cases"]:
            source = archive["frozen"]["cases"][case["case"]][case["arm"]].encode()
            if sha(source) != case["source_sha256"]:
                raise ValueError("source drift")
            path = Path(temp) / f'{case["id"]}-{case["case"]}-{case["arm"]}.c'
            path.write_bytes(source)
            receipt = run_process([driver["path"], *case["flags"], str(path)], config["timeout_seconds"])
            result = evaluate_receipt(receipt, "clang", "23.1.8", str(path), source, case["expected"])
            local.append(dict(id=case["id"], receipt=receipt, evaluation=result))
        known_source = Path(temp) / "missing-driver.c"
        source = archive["frozen"]["cases"]["V2-03-standalone"]["P0"].encode()
        failed = run_process([str(Path(temp) / "absent-executable"), str(known_source)], 1)
        failure = evaluate_receipt(failed, "clang", "23.1.8", str(known_source), source, {})
    for name, expectation in plan["published_expectations"].items():
        source = (published_path.parent / "sources" / name).read_bytes()
        if sha(source) != historical["sources"][name]["sha256"]:
            raise ValueError("published source drift")
        receipt = historical["compilers"]["23"]["results"][name]
        observed_path = str(Path(historical["cwd"]) / name)
        parsed = evaluate_receipt({**receipt, "status": "nonzero"}, "clang", "23.1.8",
                                  observed_path, source, expectation, cwd=historical["cwd"])
        archived.append(dict(file=name, version="23.1.8", evaluation=parsed))
    gcc = next(r for r in archive["receipts"] if r["case"] == "V2-23-standalone" and r["compiler"] == "gcc")
    # The historical GCC receipt exercises duplicate grouping only.
    source = archive["frozen"]["cases"]["V2-23-standalone"]["P1"].encode()
    gc = evaluate_receipt(gcc["P1"], "gcc", "15.1.0", gcc["P1"]["command"][-1], source, {})
    result = dict(plan_sha256=sha(raw_plan), environment=env, new_clang23=local,
                  archived_clang23=archived, archived_gcc_duplicate_control=gc,
                  failed_capture_control={"receipt": failed, "evaluation": failure})
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
