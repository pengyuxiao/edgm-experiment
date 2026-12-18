"""Audit existing data eligibility and exercise rewards on source-bound fixed receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import statistics

from edgm_second.environment import PROJECT
from edgm_second.offline_bandit import OfflineLinUCB, reward_components


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output")
    base = PROJECT / "evidence"
    panel = base / "clang23_real_calibration"
    calibration = json.loads((panel / "calibration.json").read_text())
    local = {r["id"]: r for r in calibration["new_clang23"]}
    published = base / "known_clang_diagnostic_regression"
    historical = json.loads((published / "receipts.json").read_text())
    known = next(r for r in historical["runs"] if r["issue"] == 39272 and r["compiler"] == "clang")
    source = published / "39272/prog.c"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == known["source_sha256"]
    assert historical["versions"]["clang"]["stdout"].startswith("clang version 22.1.0")
    assert known["returncode"] == 1 and "redefinition of 'T'" in known["stderr"]
    assert local[0]["evaluation"]["capture"] == "NO_ERROR_OBSERVED"
    assert local[3]["evaluation"]["capture"] == "NO_ERROR_OBSERVED" and "-w" in local[3]["receipt"]["command"]
    assert local[4]["evaluation"]["warnings"][0]["severity"] == "warning"
    assert local[5]["evaluation"]["location"] == "MISMATCH"
    assert calibration["failed_capture_control"]["evaluation"]["capture"] == "CAPTURE_FAILED"
    assert all(r["evaluation"]["capture"] == "ERROR_OBSERVED" for r in calibration["archived_clang23"])
    # Evidence is replayed once within its own version. The agreeing count of one
    # denotes a single source-bound capture, not independent repeated trials.
    rows = {}
    def add(name, version, reference, status, **kwargs):
        values = dict(parse_ok=True, prior_visits=0, agreeing=1, observations=1)
        values.update(kwargs)
        rows[name] = dict(version=version, evidence=reference, diagnostic_status=status,
                          **reward_components(status, **values))

    add("known_already_seen", "22.1.0", "../known_clang_diagnostic_regression/receipts.json #39272",
        "CONFIRMED_DEFECT", defect_id="LLVM:39272", seen_defects={"LLVM:39272"})
    add("known_duplicate_replay", "22.1.0", "same #39272 archived receipt", "CONFIRMED_DEFECT",
        defect_id="LLVM:39272", seen_defects={"LLVM:39272"}, prior_visits=1)
    for label, issue in (("reported_tag_variant", "253780"), ("reported_atomic_variant", "253790")):
        add(label, "23.1.8", f"https://github.com/llvm/llvm-project/issues/{issue}", "MISMATCH")
    add("normal_legal_P0", "23.1.8", "calibration.json / new_clang23 id 0", "MATCH")
    add("suppressed_diagnostic", "23.1.8", "calibration.json / new_clang23 id 3", "UNKNOWN")
    add("project_location_only", "23.1.8", "calibration.json / new_clang23 id 5", "MISMATCH")
    add("capture_failure", "23.1.8", "calibration.json / failed_capture_control",
        "UNKNOWN", parse_ok=False, agreeing=0)
    pool_path = base / "stage13_independent_evaluation/exploration_pool.json"
    raw = pool_path.read_bytes()
    pool = json.loads(raw)
    contexts = {x["action_id"]: x["vector"] for x in pool["candidates"]}
    signatures = {x["action_id"]: x["signature"] for x in pool["candidates"]}
    first = next(iter(contexts.values()))
    coverage = {"Random": [], "AST-LinUCB": []}
    for seed in pool["random_seeds"]:
        rnd = random.Random(seed)
        model = OfflineLinUCB(len(first), seed=seed)
        for name in coverage:
            remaining = contexts.copy()
            selected = []
            for _ in range(pool["budget"]):
                action = rnd.choice(list(remaining)) if name == "Random" else model.choose(remaining)
                selected.append(action)
                del remaining[action]
            coverage[name].append(dict(seed=seed, action_ids=selected,
                                       distinct_signatures=len({signatures[a] for a in selected})))
    with args.output.open("x") as stream:
        json.dump(dict(reward_evidence=rows, frozen_pool_sha256=hashlib.sha256(raw).hexdigest(),
                       historical_pool_version_policy="archived features only; no diagnostic replay",
                       frozen_actions=len(contexts), ast_dimension=len(first), budget=pool["budget"],
                       behavior_policy_probabilities_available=False,
                       counterfactual_rewards_available=False, policy_value=None,
                       actual_defect_yield=None, model_updates=0,
                       real_llm_action_join_available=False,
                       coverage=coverage, mean_distinct_signatures={
                           name: statistics.mean(x["distinct_signatures"] for x in rows)
                           for name, rows in coverage.items()}), stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
