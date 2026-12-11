"""Run the standalone, deterministic simulation; no compiler or model API."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import argparse
import json
import runpy

from edgm_second.environment import PROJECT
from edgm_second.mr_v2.integration import canonical
from edgm_second.mr_v2.simulation import POLICIES, SCHEMA, hidden_outcomes, pool, run
from edgm_second.source_edit import digest

SEEDS = (1101, 1102, 1103, 1104, 1105)
BUDGET = 24
SCENARIOS = ("context_linked", "context_neutral")


def experiment():
    ts_path = PROJECT.parent / "scripts/52_ts_state.py"
    ts = runpy.run_path(str(ts_path))
    rows = pool()
    groups = defaultdict(list)
    results = []
    for mode in SCENARIOS:
        for seed in SEEDS:
            hidden = hidden_outcomes(rows, mode, seed)
            for policy in POLICIES:
                result = run(policy, rows, hidden, budget=BUDGET, seed=seed, scenario=mode, ts=ts)
                result["outcome_table_sha256"] = digest(canonical(hidden))
                results.append(result)
                groups[f"{mode}/{policy}"].append(result)
    return {"schema": SCHEMA, "pool_sha256": digest(canonical(rows)), "pool": rows, "seeds": SEEDS,
            "budget": BUDGET, "historical_ts_source_sha256": digest(ts_path.read_bytes()), "runs": results,
            "summary": {key: {"mean_simulated_score": mean(x["simulated_score"] for x in group),
                              "mean_distinct_contexts": mean(x["distinct_contexts"] for x in group),
                              "scores": [x["simulated_score"] for x in group]}
                        for key, group in groups.items()},
            "real_compiler_calls": 0, "real_llm_calls": 0, "production_rewards": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(experiment(), stream, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")
