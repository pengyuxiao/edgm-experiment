"""Build a versioned location policy and replay the sealed 48 MR V2 P1 receipts."""
from collections import Counter
import json
from pathlib import Path

from edgm_second.mr_v2.integration import parse_receipt
from edgm_second.mr_v2.position_evaluation import SCHEMA, evaluate_attribution, prepare_position_oracle
from edgm_second.source_edit import digest

PROJECT = Path(__file__).resolve().parents[1]
BASE = PROJECT / "evidence"


def encode(document):
    return (json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def load(path):
    return json.loads(path.read_bytes())


def replay():
    foundation_path = BASE / "mr_v2_foundation/fixed_regression.json"
    integration = BASE / "mr_v2_integration"
    plan_path = integration / "frozen_plan.json"
    prior_path = BASE / "mr_v2_independent_evaluation/results.json"
    foundation = load(foundation_path)
    older = load(plan_path)
    sealed = {"flags": foundation["flags"], "drivers": foundation["drivers"],
              "cases": [{k: v for k, v in row.items() if k != "observations"} for row in foundation["cases"]]}
    if (digest(encode(sealed)) != foundation["precompile_sha256"]
            or digest(plan_path.read_bytes()) != load(integration / "pre_execution.json")["frozen_plan_sha256"]):
        raise ValueError("PRECOMPILE_SEAL_CHANGED")

    cases = {}
    for case in foundation["cases"]:
        plan = case["oracle"]
        rule = plan["action"]["rule_id"]
        cases[rule] = plan, case["P0"].encode(), case["P1"].encode()
    for case in older["cases"]:
        plan = case["oracle"]
        rule = plan["action"]["rule_id"]
        stored = Path(plan["action"]["source"])
        original = PROJECT.joinpath(*stored.parts[stored.parts.index("second_point") + 1:])
        cases[rule] = plan, original.read_bytes(), (integration / f"{rule}.c").read_bytes()

    # Position models are fully materialized without consulting diagnostics.
    models = {rid: prepare_position_oracle(*case) for rid, case in sorted(cases.items())}
    model_sha = digest(encode(models))
    prior = load(prior_path)["project_regression"]
    for name, checksum in prior["source_artifact_hashes"].items():
        if digest((PROJECT.parent / name).read_bytes()) != checksum:
            raise ValueError("HISTORICAL_SOURCE_IDENTITY_CHANGED")
    previous = {(r["rule"], r["compiler"]): r for r in prior["rows"]}
    rows = []

    def compare(rule, compiler, process, version):
        plan, _, p1 = cases[rule]
        if process["command"][-1] != plan["variant"]:
            raise ValueError("RECEIPT_SOURCE_IDENTITY_CHANGED")
        observation, content = parse_receipt(plan, p1, process, compiler, version)
        result = evaluate_attribution(models[rule], p1, observation, content)
        baseline = previous.pop((rule, compiler))
        rows.append({"rule": rule, "compiler": compiler, "version": version,
                     "historical_exact_position": baseline["dimensions"]["exact_position"],
                     "historical_overall": baseline["overall"], "result": result})

    for case in foundation["cases"]:
        rule = case["oracle"]["action"]["rule_id"]
        for compiler, obs in sorted(case["observations"].items()):
            compare(rule, compiler, obs["variant"], foundation["drivers"][compiler]["version"])
    observations_path = integration / "observations.json"
    for obs in load(observations_path):
        if obs["role"] == "variant":
            compiler = obs["compiler"]
            compare(obs["mr"], compiler, obs["process"], older["drivers"][compiler]["version"])
    if previous or len(rows) != 48:
        raise ValueError("FROZEN_OBSERVATION_SET_CHANGED")
    return {"schema": SCHEMA, "scope": "Retrospective replay; no independent accuracy claim.",
            "new_compiler_calls": 0, "position_models_sha256": model_sha, "models": models, "rows": rows,
            "historical_exact_positions": Counter(r["historical_exact_position"] for r in rows),
            "new_positions": Counter(r["result"]["position_outcome"] for r in rows),
            "standard_results": Counter(r["result"]["standard_outcome"] for r in rows),
            "findings": Counter(finding for r in rows for finding in r["result"]["findings"]),
            "source_artifacts_sha256": {str(p.relative_to(PROJECT)): digest(p.read_bytes()) for p in
                                        (foundation_path, plan_path, observations_path, prior_path)}}


if __name__ == "__main__":
    print(encode(replay()).decode(), end="")
